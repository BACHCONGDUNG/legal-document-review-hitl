"""Verify reviewed DOCX spans and replay direct or semantic relation samples."""

import argparse
from collections import defaultdict
from functools import cache
from hashlib import sha256
import json
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_document(root, path, digest, read_blocks):
    source = (root / path).resolve()
    if not source.is_relative_to(root) or sha256(source.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Source snapshot mismatch: {path}")
    return read_blocks(source)


def verify_span(case_id, evidence, blocks):
    block = blocks[evidence["source_ref"]]
    start, end = evidence["start"], evidence["end"]
    if not (0 <= start < end <= len(block)) or block[start:end] != evidence["quote"]:
        raise ValueError(f"{case_id}: source span mismatch at {evidence['source_ref']}")


def evidence_spans(record, source_ref=None):
    if isinstance(record, dict):
        source_ref = record.get("source_ref", source_ref)
        quote = record.get("quote", record.get("value"))
        if source_ref and isinstance(quote, str) and {"start", "end"} <= record.keys():
            yield dict(source_ref=source_ref, start=record["start"], end=record["end"], quote=quote)
        for child in record.values():
            yield from evidence_spans(child, source_ref)
    elif isinstance(record, list):
        for child in record:
            yield from evidence_spans(child, source_ref)


def index_by_source(items):
    index = defaultdict(list)
    for item in items:
        source_ref = item["evidence"][0]["source_refs"][0]
        index[item["source_id"], source_ref].append(item)
    return index


def canonical(items):
    return sorted(json.dumps(item, sort_keys=True, ensure_ascii=False) for item in items)


def same_outcome(left, right):
    return all(canonical(left[key]) == canonical(right[key]) for key in ("edges", "review"))


def direct_case_outcome(edges, reviews, nodes):
    return {
        "edges": [
            {**{field: item[field] for field in
                ("relation", "target_id", "scope", "target_resolution", "basis")},
             "target_full_text_status": nodes[item["target_id"]]["full_text_status"],
             "evidence_refs": [ref for piece in item["evidence"] for ref in piece["source_refs"]]}
            for item in edges
        ],
        "review": [
            {"reason": item["reason"], "relation": item.get("relation"),
             "mentioned_numbers": item["mentioned_numbers"],
             "candidate_dataset_ids": item.get("candidate_dataset_ids", [])}
            for item in reviews
        ],
    }


def verify_direct(root, sample, graph_dir, read_blocks):
    graph = read_json(graph_dir / "document-graph.json")
    report = read_json(graph_dir / "build-report.json")
    if graph["catalog_sha256"] != sample["catalog_sha256"]:
        raise ValueError("Graph catalogue hash does not match the sample")
    nodes = {node["id"]: node for node in graph["nodes"]}
    for identity, doc in sample["documents"].items():
        node = nodes[identity]
        if (doc["number"] != node["number"]
                or doc["full_text_status"] != node["full_text_status"]
                or doc["version_sha256"] != (node["version"] or {}).get("snapshot_sha256")):
            raise ValueError(f"Graph node differs from reviewed source: {identity}")
        if doc["path"]:
            verify_document(root, doc["path"], doc["version_sha256"], read_blocks)

    edges = index_by_source(graph["edges"])
    reviews = index_by_source(report["needs_review"])
    gaps = []
    drift = []
    for case in sample["cases"]:
        case_id = case["id"]
        identity = case["source_id"]
        doc = sample["documents"][identity]
        blocks = read_blocks((root / doc["path"]).resolve())
        for span in case["evidence"]:
            verify_span(case_id, span, blocks)
        key = identity, case["evidence"][0]["source_ref"]
        observed = direct_case_outcome(edges[key], reviews[key], nodes)
        for item in edges[key] + reviews[key]:
            for piece in item["evidence"]:
                quote = "\n".join(blocks[ref] for ref in piece["source_refs"])
                if piece["document_id"] != identity or quote != piece["quote"]:
                    raise ValueError(f"{case_id}: graph evidence differs from the DOCX")
        if not same_outcome(observed, case["expected"]):
            gaps.append(case_id)
        if not same_outcome(observed, case["baseline_observed"]):
            drift.append(case_id)
    return dict(cases=len(sample["cases"]), gaps=gaps, changed_from_baseline=drift)


def semantic_provision(endpoint):
    fields = ("document_id", "number", "path", "version_sha256", "article", "clause", "point",
              "source_ref", "start", "end", "quote")
    return tuple(endpoint[field] for field in fields)


def verify_semantic(corpus, cases, relations, read_blocks):
    def verify_endpoint(label, endpoint):
        blocks = verify_document(corpus, endpoint["path"], endpoint["version_sha256"], read_blocks)
        verify_span(label, endpoint, blocks)
        role = endpoint.get("values", {}).get("semantic_role")
        if role:
            verify_span(label, dict(source_ref=endpoint["source_ref"], start=role["start"],
                                    end=role["end"], quote=role["value"]), blocks)

    index = {}
    for outcome, allowed in (("edges", {"SUPPORTED"}), ("other_decisions", {"NEEDS_REVIEW", "REJECTED"})):
        for item in relations[outcome]:
            if (item["status"] not in allowed or item["type"] != "SEMANTIC"
                    or item["rule_id"] != "LAND_SECURITY_REGISTRATION_TIME"
                    or item["direction"] != "SOURCE_SETS_EVENT_USED_BY_TARGET"
                    or item["impact_status"] != "NOT_ASSESSED" or not item["reason"]):
                raise ValueError(f"Unexpected semantic decision: {item['id']}")
            if (item["source_id"] != item["source"]["document_id"]
                    or item["target_id"] != item["target"]["document_id"]
                    or item["source_id"] == item["target_id"]):
                raise ValueError(f"Semantic decision has invalid endpoints: {item['id']}")
            pair = semantic_provision(item["source"]), semantic_provision(item["target"])
            if pair in index:
                raise ValueError(f"Duplicate decision on the same two provisions: {item['id']}")
            index[pair] = item["status"]
            for endpoint in (item["source"], item["target"], *item["context_evidence"]):
                verify_endpoint(item["id"], endpoint)

    observed = {}
    for case in cases:
        for endpoint in (case["source"], case["target"], *case["context_evidence"]):
            verify_endpoint(case["id"], endpoint)
        pair = semantic_provision(case["source"]), semantic_provision(case["target"])
        observed[case["id"]] = index.get(pair, "MISSING")
    return dict(cases=len(cases), verified_decisions=len(index), observed=observed,
                gaps=[case["id"] for case in cases if observed[case["id"]] != case["expected"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path, required=True)
    run = parser.add_mutually_exclusive_group(required=True)
    run.add_argument("--graph-dir", type=Path)
    run.add_argument("--semantic-relations", type=Path, help="relations.json from a full-corpus semantic run")
    parser.add_argument("--corpus", type=Path, default=Path("data/legal-dataset-study/data/lightrag"))
    parser.add_argument("--strict", action="store_true", help="Fail if any relation label differs")
    args = parser.parse_args()

    from backend.app.document_processing.parser.legal_structure_parser import parse_docx

    @cache
    def read_blocks(path):
        return {block["source_ref"]: block["text"] for block in parse_docx(path)["source_blocks"]}

    if args.semantic_relations:
        cases = read_json(args.samples / "semantic-relation-cases.json")
        result = verify_semantic(args.corpus.resolve(), cases, read_json(args.semantic_relations), read_blocks)
        print(json.dumps({"semantic_relations": result}, ensure_ascii=False))
        return int(args.strict and bool(result["gaps"]))

    root = Path.cwd()
    attributes = read_json(args.samples / "attribute-cases.json")
    for case in attributes:
        blocks = verify_document(root, case["path"], case["sha256"], read_blocks)
        for span in evidence_spans(case):
            verify_span(case["id"], span, blocks)
    direct = read_json(args.samples / "document-relation-cases.json")
    outcome = verify_direct(root, direct, args.graph_dir, read_blocks)
    print(json.dumps({"attribute_cases_with_verified_source": len(attributes),
                      "direct_relations": outcome}, ensure_ascii=False))
    return int(args.strict and bool(outcome["gaps"]))


if __name__ == "__main__":
    raise SystemExit(main())
