"""Resumable, source-preserving DOCX corpus ingestion helpers."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from ..document_processing.parser.legal_structure_parser import parse_docx
from ..schemas.contracts import ExtractedDocument
from ..schemas.report_validation import validate_payload
from .chunk_builder import SourceChunk, build_chunks, pack_adjacent_chunks
from .lightrag_client import LightRAGClient, RetrievalError

FORMAT = "hci-lightrag-corpus-v1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def discover_docx(root: Path) -> list[tuple[str, Path, str]]:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("CORPUS_ROOT_INVALID")
    files = []
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file() or path.suffix.casefold() != ".docx":
            continue
        relative = path.relative_to(root).as_posix()
        if "\n" in relative or "\r" in relative:
            raise ValueError("CORPUS_PATH_INVALID")
        files.append((relative, path, sha256_file(path)))
    return sorted(files, key=lambda item: (item[0].casefold(), item[0]))


def snapshot_id(files: list[tuple[str, Path, str]]) -> str:
    value = "\n".join(f"{relative}\0{digest}" for relative, _, digest in files)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def stable_document_id(relative: str) -> str:
    return "doc_" + hashlib.sha256(relative.encode("utf-8")).hexdigest()[:24]


@dataclass(frozen=True)
class ParsedCorpusFile:
    relative_path: str
    document_id: str
    version: str
    chunks: list[SourceChunk]
    warnings: list[str]


def parse_corpus_file(root: Path, relative: str, path: Path, digest: str,
                      corpus_id: str, max_chunk_chars: int) -> ParsedCorpusFile:
    document_id = stable_document_id(relative)
    parsed = parse_docx(path, document_id=document_id)
    if sha256_file(path) != digest:
        raise ValueError("CORPUS_CHANGED_DURING_READ")
    blocks = [{"source_ref": item["source_ref"], "text": item["text"]}
              for item in parsed.get("source_blocks", [])]
    if not blocks or not any(block["text"].strip() for block in blocks):
        raise ValueError("NO_READABLE_TEXT")
    document: ExtractedDocument = {
        "document_id": document_id,
        "role": "REFERENCE",
        "filename": Path(relative).name,
        "file_type": "DOCX",
        "blocks": blocks,
    }
    validate_payload(ExtractedDocument, document)
    chunks = build_chunks(corpus_id, [document], {document_id: digest},
                          max_chunks=max(1, len(blocks)), max_chars=max_chunk_chars)
    chunks = pack_adjacent_chunks(chunks, max_chunk_chars)
    return ParsedCorpusFile(relative, document_id, digest, chunks,
                            sorted({str(w.get("code", "PARSER_WARNING"))
                                    for w in parsed.get("warnings", [])}))


def source_map_entry(parsed: ParsedCorpusFile) -> list[dict]:
    return [{"file_source": chunk.file_source, "document_id": chunk.document_id,
             "version": chunk.version, "source_refs": list(chunk.source_refs)}
            for chunk in parsed.chunks]


def new_manifest(files: list[tuple[str, Path, str]], snapshot: str,
                 config: dict, batch_size: int) -> dict:
    return {
        "format": FORMAT,
        "snapshot_id": snapshot,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "updated_at": None,
        "workspace": config["workspace"],
        "upstream_commit": "28ff1b05f2ac3f3e6fa14dd2cd33656579bd0c9c",
        "batch_size": batch_size,
        "state": "PENDING",
        "total_files": len(files),
        "files": {
            relative: {"document_id": stable_document_id(relative), "version": digest,
                       "status": "PENDING", "indexed_chunks": 0, "chunk_count": None,
                       "source_map": [], "warnings": [], "error": None}
            for relative, _, digest in files
        },
    }


def load_or_create_manifest(path: Path, files: list[tuple[str, Path, str]],
                            config: dict, batch_size: int) -> dict:
    snapshot = snapshot_id(files)
    if path.exists():
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise ValueError("MANIFEST_INVALID") from None
        if (not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict)
                or any(not isinstance(entry, dict) for entry in manifest["files"].values())):
            raise ValueError("MANIFEST_INVALID")
        if (manifest.get("format") != FORMAT or manifest.get("snapshot_id") != snapshot
                or manifest.get("workspace") != config["workspace"]
                or manifest.get("batch_size") != batch_size
                or set(manifest.get("files", {})) != {relative for relative, _, _ in files}):
            raise ValueError("MANIFEST_SCOPE_MISMATCH")
        return manifest
    path.parent.mkdir(parents=True, exist_ok=True)
    return new_manifest(files, snapshot, config, batch_size)


def save_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class CorpusEvidenceRegistry:
    """Resolve retrieval paths lazily and verify returned text against DOCX blocks."""
    def __init__(self, root: Path, manifest: dict, tracks: list[dict] | None = None):
        self.root = root.resolve(strict=True)
        self.snapshot_id = manifest["snapshot_id"]
        self.sources = {}
        self.files = manifest["files"]
        self.batch_for_source = {}
        for track in tracks or []:
            for source in track.get("sources", []):
                self.batch_for_source[source] = track.get("track_id")
        for relative, entry in self.files.items():
            indexed = entry.get("indexed_chunks", 0)
            for index, source in enumerate(entry.get("source_map", [])):
                if index >= indexed:
                    continue
                key = source.get("file_source")
                if not isinstance(key, str) or key in self.sources:
                    raise ValueError("SOURCE_MAP_INVALID")
                self.sources[key] = (relative, entry, source)

    def evidence(self, retrieved: dict) -> dict:
        source = retrieved.get("file_path") if isinstance(retrieved, dict) else None
        content = retrieved.get("content") if isinstance(retrieved, dict) else None
        if not isinstance(source, str) or source not in self.sources or not isinstance(content, str):
            raise ValueError("RETRIEVAL_SOURCE_REJECTED")
        relative, entry, metadata = self.sources[source]
        try:
            path = (self.root / Path(*relative.split("/"))).resolve(strict=True)
        except OSError:
            raise ValueError("SOURCE_REOPEN_FAILED") from None
        if self.root not in path.parents:
            raise ValueError("SOURCE_PATH_ESCAPE")
        try:
            digest = sha256_file(path)
        except OSError:
            raise ValueError("SOURCE_REOPEN_FAILED") from None
        if digest != entry["version"]:
            raise ValueError("SOURCE_VERSION_MISMATCH")
        try:
            parsed = parse_docx(path, document_id=entry["document_id"])
        except Exception:
            raise ValueError("SOURCE_REOPEN_FAILED") from None
        blocks = {block["source_ref"]: block["text"] for block in parsed["source_blocks"]}
        identity = {"comparison": "corpus_" + self.snapshot_id[:24],
                    "document_id": entry["document_id"], "role": "REFERENCE",
                    "version": entry["version"]}
        if len(metadata["source_refs"]) == 1:
            identity["source_ref"] = metadata["source_refs"][0]
        else:
            identity["source_refs"] = tuple(metadata["source_refs"])
        header = "HCI_SOURCE " + json.dumps(identity, ensure_ascii=False) + "\n"
        quote = content.removeprefix(header).strip()
        # LightRAG may return part of a packed chunk. Accept it only when literal
        # text can be located in one of the source blocks represented by it.
        for ref in metadata["source_refs"]:
            block = blocks.get(ref)
            if block and quote in block:
                return {"document_id": entry["document_id"], "source_refs": [ref],
                        "quote": quote, "relative_path": relative,
                        "version": entry["version"],
                        "batch_id": self.batch_for_source.get(source)}
        combined = "\n".join(blocks.get(ref, "") for ref in metadata["source_refs"])
        if quote and quote in combined:
            return {"document_id": entry["document_id"],
                    "source_refs": list(metadata["source_refs"]), "quote": quote,
                    "relative_path": relative, "version": entry["version"],
                    "batch_id": self.batch_for_source.get(source)}
        raise ValueError("RETRIEVAL_QUOTE_NOT_LITERAL_SOURCE")


def run_corpus_ingest(root: Path, manifest_path: Path, report_path: Path,
                      config, *, batch_size: int = 100, deadline_seconds: int = 1800,
                      query: str | None = None, transport=None) -> dict:
    """Index a pinned DOCX snapshot in bounded batches against a persistent server.

    The server is intentionally left running so its workspace and completed
    batches survive process restarts. Use a dedicated Compose project/workspace.
    """
    if not 1 <= batch_size <= config.max_chunks:
        raise ValueError("BATCH_SIZE_OUT_OF_RANGE")
    if not 30 <= deadline_seconds <= 86400:
        raise ValueError("DEADLINE_OUT_OF_RANGE")
    root = root.resolve(strict=True)
    files = discover_docx(root)
    if not files:
        raise ValueError("NO_DOCX_FILES")
    if manifest_path.resolve() == report_path.resolve():
        raise ValueError("REPORT_MANIFEST_COLLISION")
    snapshot = snapshot_id(files)
    corpus_id = "corpus_" + snapshot[:24]
    safe_config = {"workspace": config.workspace}
    manifest = load_or_create_manifest(manifest_path, files, safe_config, batch_size)
    manifest["state"] = "INDEXING"
    save_manifest(manifest_path, manifest)

    endpoint = config.base_url
    from urllib.parse import urlsplit
    parsed_url = urlsplit(endpoint)
    port = parsed_url.port or (443 if parsed_url.scheme == "https" else 80)
    normalized = f"{parsed_url.scheme}://{parsed_url.hostname.lower()}:{port}{parsed_url.path.rstrip('/')}"
    ledger_file = manifest_path.parent / "client-ledger" / (hashlib.sha256(normalized.encode()).hexdigest() + ".json")
    has_ledger = ledger_file.exists()
    client = LightRAGClient(config, corpus_id, ledger_file.parent,
                            deadline=time.monotonic() + deadline_seconds,
                            resume=has_ledger, transport=transport)
    report = {"format": "hci-lightrag-corpus-run-v1", "snapshot_id": snapshot,
              "code_commit": _git_head(root),
              "workspace": config.workspace, "upstream_commit": "28ff1b05f2ac3f3e6fa14dd2cd33656579bd0c9c",
              "provider_label": os.getenv("HCI_LIGHTRAG_PROVIDER_LABEL"),
              "model_label": os.getenv("HCI_LIGHTRAG_MODEL_LABEL"),
              "source_review_status": "CORPUS_NOT_INDEPENDENTLY_LEGAL_REVIEWED",
              "legal_correctness_evaluated": False,
              "total_files": len(files), "retrieval": None, "fatal_error": None}
    try:
        expected_indexed = {
            source["file_source"]
            for entry in manifest["files"].values()
            for index, source in enumerate(entry.get("source_map", []))
            if index < entry.get("indexed_chunks", 0)
        }
        if not expected_indexed <= client.registry_sources:
            raise RetrievalError("RESUME_LEDGER_MANIFEST_MISMATCH")

        for relative, path, digest in files:
            entry = manifest["files"][relative]
            if entry.get("status") == "INDEXED" and entry.get("version") == digest:
                continue
            if entry.get("status") == "FAILED" and entry.get("version") == digest:
                continue  # terminal failure needs a reviewed new workspace/snapshot
            entry.update(status="PARSING", error=None)
            save_manifest(manifest_path, manifest)
            try:
                parsed = parse_corpus_file(root, relative, path, digest, corpus_id,
                                           config.max_chunk_chars)
            except Exception as exc:
                code = str(exc) if str(exc) in {"NO_READABLE_TEXT", "CORPUS_CHANGED_DURING_READ"} else "DOCUMENT_PARSE_OR_CHUNK_FAILED"
                entry.update(status="FAILED", error=code, warnings=[])
                save_manifest(manifest_path, manifest)
                continue

            sources = source_map_entry(parsed)
            if entry.get("source_map") and entry["source_map"] != sources:
                entry.update(status="FAILED", error="SOURCE_MAP_CHANGED_WITHIN_SNAPSHOT")
                save_manifest(manifest_path, manifest)
                continue
            entry.update(status="INDEXING", source_map=sources, chunk_count=len(parsed.chunks),
                         warnings=parsed.warnings, error=None)
            save_manifest(manifest_path, manifest)
            if entry.get("indexed_chunks", 0) > len(parsed.chunks):
                entry.update(status="FAILED", error="MANIFEST_CHUNK_COUNT_MISMATCH")
                save_manifest(manifest_path, manifest)
                continue

            stopped = False
            for start in range(entry.get("indexed_chunks", 0), len(parsed.chunks), batch_size):
                end = min(start + batch_size, len(parsed.chunks))
                try:
                    client.index_batch(parsed.chunks[start:end])
                except RetrievalError as exc:
                    terminal = exc.code in {"INDEX_FAILED", "INDEX_PROVIDER_ACCESS_DENIED"}
                    entry.update(status="FAILED" if terminal else "INTERRUPTED", error=exc.code)
                    save_manifest(manifest_path, manifest)
                    if not terminal:
                        report["fatal_error"] = exc.code
                        stopped = True
                        break
                    stopped = True
                    break
                entry["indexed_chunks"] = end
                save_manifest(manifest_path, manifest)
            if stopped:
                if report["fatal_error"]:
                    break
                continue
            entry.update(status="INDEXED", error=None)
            save_manifest(manifest_path, manifest)

        statuses = [entry["status"] for entry in manifest["files"].values()]
        counts = {status: statuses.count(status) for status in sorted(set(statuses))}
        report["indexed_files"] = counts.get("INDEXED", 0)
        report["file_status_counts"] = counts
        report["indexed_segments"] = sum(entry.get("indexed_chunks", 0)
                                          for entry in manifest["files"].values())
        report["indexed_source_blocks"] = sum(
            len(source.get("source_refs", []))
            for entry in manifest["files"].values()
            for index, source in enumerate(entry.get("source_map", []))
            if index < entry.get("indexed_chunks", 0)
        )
        report["ingestion_batches"] = [
            {"track_id": track.get("track_id"), "source_count": len(track.get("sources", [])),
             "status": track.get("phase")}
            for track in client.tracks
        ]
        if report["fatal_error"]:
            manifest["state"] = "INTERRUPTED"
        elif counts.get("PENDING", 0) or counts.get("INTERRUPTED", 0) or counts.get("PARSING", 0) or counts.get("INDEXING", 0):
            manifest["state"] = "PARTIAL"
        elif report["indexed_files"] == len(files):
            manifest["state"] = "READY"
        else:
            manifest["state"] = "PARTIAL"
        report["state"] = manifest["state"]
        save_manifest(manifest_path, manifest)

        if query and client.ready and not report["fatal_error"]:
            retrieval = {"query": query, "verified": False, "evidence": [], "issue": None}
            try:
                raw = client.query(query)
                registry = CorpusEvidenceRegistry(root, manifest, client.tracks)
                retrieval["evidence"] = [registry.evidence(chunk) for chunk in raw["chunks"]]
                retrieval["verified"] = bool(retrieval["evidence"])
                retrieval["distinct_documents"] = len({e["document_id"] for e in retrieval["evidence"]})
                retrieval["distinct_batches"] = len({e["batch_id"] for e in retrieval["evidence"] if e["batch_id"]})
                if not retrieval["verified"]:
                    retrieval["issue"] = "RETRIEVAL_EMPTY_UNCONFIRMED"
            except (RetrievalError, ValueError, OSError) as exc:
                retrieval["issue"] = (exc.code if isinstance(exc, RetrievalError) else
                                       str(exc) if isinstance(exc, ValueError) else "SOURCE_REOPEN_FAILED")
            report["retrieval"] = retrieval
    finally:
        # Closing HTTP leaves the owned-by-operator Compose workspace and data intact.
        client.close()

    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return report


def _git_head(path: Path) -> str | None:
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path,
                                capture_output=True, timeout=3, check=True, text=True)
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return value if re.fullmatch(r"[0-9a-f]{40}", value) else None
