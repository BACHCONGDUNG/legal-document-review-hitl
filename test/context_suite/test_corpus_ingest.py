import json
from pathlib import Path
import tempfile
import unittest
from time import monotonic

import httpx
from docx import Document

from backend.app.config import LightRAGConfig
from backend.app.context.chunk_builder import build_chunks
from backend.app.context.corpus_ingest import (
    CorpusEvidenceRegistry, discover_docx, load_or_create_manifest,
    parse_corpus_file, run_corpus_ingest, save_manifest, snapshot_id, source_map_entry,
)
from backend.app.context.lightrag_client import LightRAGClient
from test.context_suite.support import ContractServer, sample


class CorpusIngestTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "docs"
        self.root.mkdir()
        self.docx = self.root / "sample.docx"
        document = Document()
        document.add_paragraph("Điều 1. Phạm vi")
        document.add_paragraph("Văn bản điều chỉnh hoạt động thử nghiệm.")
        document.save(self.docx)

    def test_discovery_snapshot_and_source_mapped_parser_chunks(self):
        files = discover_docx(self.root)
        self.assertEqual([item[0] for item in files], ["sample.docx"])
        before = snapshot_id(files)
        parsed = parse_corpus_file(self.root, *files[0], "corpus_123", 1000)
        self.assertTrue(parsed.chunks)
        self.assertEqual(parsed.chunks[0].document_id, parsed.chunks[-1].document_id)
        self.assertTrue(all(chunk.source_ref.startswith("block:") for chunk in parsed.chunks))
        self.assertEqual(len(source_map_entry(parsed)), len(parsed.chunks))

        extra = self.root / "nested"
        extra.mkdir()
        Document().save(extra / "second.docx")
        self.assertNotEqual(before, snapshot_id(discover_docx(self.root)))

    def test_manifest_is_snapshot_and_workspace_scoped_and_atomic(self):
        files = discover_docx(self.root)
        path = Path(self.temporary.name) / "manifest.json"
        config = {"workspace": "test_workspace"}
        manifest = load_or_create_manifest(path, files, config, 10)
        save_manifest(path, manifest)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["snapshot_id"], snapshot_id(files))
        with self.assertRaisesRegex(ValueError, "MANIFEST_SCOPE_MISMATCH"):
            load_or_create_manifest(path, files, {"workspace": "other_workspace"}, 10)

    def test_evidence_registry_strips_exact_header_and_rechecks_docx_version(self):
        files = discover_docx(self.root)
        relative, path, digest = files[0]
        parsed = parse_corpus_file(self.root, relative, path, digest,
                                   "corpus_1234567890abcdef12345678", 1000)
        manifest = {
            "snapshot_id": "1234567890abcdef1234567890abcdef",
            "files": {relative: {"document_id": parsed.document_id, "version": digest,
                                "indexed_chunks": len(parsed.chunks),
                                "source_map": source_map_entry(parsed)}}}
        registry = CorpusEvidenceRegistry(self.root, manifest)
        chunk = parsed.chunks[0]
        evidence = registry.evidence({"file_path": chunk.file_source, "content": chunk.indexed_text})
        self.assertEqual(evidence["document_id"], parsed.document_id)
        self.assertEqual(evidence["quote"], chunk.text)

    def test_light_rag_batches_resume_without_duplicate_post(self):
        documents, versions, _, _ = sample()
        chunks = build_chunks("corpus_test", documents, versions, max_chunks=100)
        config = LightRAGConfig("http://contract-double:9621", "demo", max_chunks=2,
                                poll_interval=.001)
        server = ContractServer()
        ledger_dir = Path(self.temporary.name) / "ledger"
        first = LightRAGClient(config, "corpus_test", ledger_dir,
                               deadline=monotonic() + 5,
                               transport=httpx.MockTransport(server))
        first.index_batch(chunks[:2])
        first.index_batch(chunks[2:])
        self.assertTrue(first.ready)
        self.assertEqual(server.calls.count(("POST", "/documents/texts")), 2)
        first.close()

        resumed = LightRAGClient(config, "corpus_test", ledger_dir,
                                 deadline=monotonic() + 5,
                                 transport=httpx.MockTransport(server), resume=True)
        self.assertTrue(resumed.ready)
        resumed.index_batch(chunks[:2])
        self.assertEqual(server.calls.count(("POST", "/documents/texts")), 2)
        self.assertTrue(resumed.query("find source")["chunks"])
        resumed.close()

    def test_corpus_run_indexes_two_files_resumes_and_traces_distinct_batches(self):
        second = self.root / "nested"
        second.mkdir()
        document = Document()
        document.add_paragraph("Điều 2. Nghĩa vụ")
        document.add_paragraph("Bên tham gia phải lưu hồ sơ.")
        document.save(second / "second.docx")
        files = discover_docx(self.root)
        snapshot = snapshot_id(files)
        config = LightRAGConfig("http://contract-double:9621", "demo", max_chunks=2,
                                max_chunk_chars=1000, poll_interval=.001)
        server = ContractServer()
        manifest = Path(self.temporary.name) / "persistent" / "manifest.json"
        report = Path(self.temporary.name) / "persistent" / "run.json"

        first = run_corpus_ingest(self.root, manifest, report, config, batch_size=1,
                                  deadline_seconds=30, query="tìm nghĩa vụ",
                                  transport=httpx.MockTransport(server))
        self.assertEqual(first["indexed_files"], 2)
        self.assertEqual(first["retrieval"]["distinct_documents"], 2)
        self.assertEqual(first["retrieval"]["distinct_batches"], 2)
        posts = server.calls.count(("POST", "/documents/texts"))

        second_report = run_corpus_ingest(self.root, manifest,
                                          manifest.with_name("second-run.json"), config,
                                          batch_size=1, deadline_seconds=30,
                                          transport=httpx.MockTransport(server))
        self.assertEqual(second_report["indexed_files"], 2)
        self.assertEqual(server.calls.count(("POST", "/documents/texts")), posts)
        self.assertEqual(second_report["state"], "READY")


if __name__ == "__main__":
    unittest.main()
