"""Replay the reviewed RV, SR and AT fixtures through the production rules."""

from collections import defaultdict
import csv
from functools import cache
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

from backend.app.context.civil_semantic_graph import classify_provision, extract_block
from backend.app.context.corpus_document_graph import build_corpus_graph
from backend.app.context.document_graph import CATALOG_PATH, CORPUS_DIR
from backend.app.document_processing.parser.legal_structure_parser import parse_docx
from backend.civil_semantic_cli import run, scan
from test.ci.verify_knowledge_graph_review import (
    canonical, direct_case_outcome, evidence_spans, index_by_source, read_json,
    verify_semantic, verify_span,
)
from test.demo_suite.test_web_demo import docx


ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data" / "knowledge-graph-review"


@cache
def corpus_catalog():
    with (ROOT / CATALOG_PATH).open(encoding="utf-8-sig", newline="") as stream:
        return {f"dataset:{row['id']}": row for row in csv.DictReader(stream)}


def snapshot_path(identity, expected_hash):
    path = ROOT / corpus_catalog()[identity]["download_path"]
    if sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise AssertionError(f"{identity}: DOCX differs from the reviewed SHA-256")
    return path


def write_catalog(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build_direct_sample(root, sample):
    # Keep the reviewed wording, order and block numbers in a small offline corpus.
    # Some source DOCX were added on main after this branch diverged.
    by_document = defaultdict(dict)
    for case in sample["cases"]:
        for piece in case["evidence"]:
            block = int(piece["source_ref"].split(":")[1])
            by_document[case["source_id"]][block] = piece["quote"]

    (root / CORPUS_DIR).mkdir(parents=True)
    rows = []
    for identity, document in sample["documents"].items():
        if not identity.startswith("dataset:"):
            continue
        dataset_id = identity.removeprefix("dataset:")
        relative = Path(CORPUS_DIR) / f"{dataset_id}.docx"
        available = document["full_text_status"] == "AVAILABLE"
        if available:
            blocks = by_document[identity]
            paragraphs = [blocks.get(i, "") for i in range(1, max(blocks, default=0) + 1)]
            (root / relative).write_bytes(docx(*(paragraphs or [f"Tài liệu đích {dataset_id}"])))
        rows.append(dict(id=dataset_id, so_ky_hieu=document["number"], title=document["title"],
                         nguon_thu_thap="", ngay_ban_hanh="", ngay_co_hieu_luc="",
                         download_status="success" if available else "failed",
                         download_path=relative.as_posix() if available else ""))
    write_catalog(root / CATALOG_PATH, rows)
    return build_corpus_graph(root)


class KnowledgeGraphSamplesTests(unittest.TestCase):
    def test_16_direct_relation_cases(self):
        sample = read_json(SAMPLES / "document-relation-cases.json")
        cases = sample["cases"]
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        self.assertEqual(len(cases), 16)
        with TemporaryDirectory() as temp:
            graph, report = build_direct_sample(Path(temp), sample)
        nodes = {node["id"]: node for node in graph["nodes"]}
        edges = index_by_source(graph["edges"])
        reviews = index_by_source(report["needs_review"])
        for case in cases:
            with self.subTest(case=case["id"]):
                key = case["source_id"], case["evidence"][0]["source_ref"]
                outcome = direct_case_outcome(edges[key], reviews[key], nodes)
                for group in ("edges", "review"):
                    self.assertEqual(canonical(outcome[group]), canonical(case["expected"][group]), group)
                quotes = {piece["source_ref"]: piece["quote"] for piece in case["evidence"]}
                for record in edges[key] + reviews[key]:
                    for piece in record["evidence"]:
                        self.assertEqual(piece["document_id"], key[0])
                        self.assertEqual(piece["quote"], "\n".join(quotes[ref] for ref in piece["source_refs"]))

    def test_8_semantic_relation_cases(self):
        cases = read_json(SAMPLES / "semantic-relation-cases.json")
        self.assertEqual(len({case["id"] for case in cases}), 8)
        self.assertEqual(len(cases), 8)
        documents = {
            endpoint["document_id"]: endpoint
            for case in cases
            for endpoint in (case["source"], case["target"], *case["context_evidence"])
        }
        with TemporaryDirectory() as temp:
            root = Path(temp)
            corpus = root / "corpus"
            rows = []
            for identity, document in documents.items():
                source = snapshot_path(identity, document["version_sha256"])
                target = corpus / document["path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(source, target)
                rows.append({**corpus_catalog()[identity], "download_path": str(target)})
            catalog = root / "catalog.csv"
            write_catalog(catalog, rows)
            output = root / "output"
            run(corpus, catalog, output)

            @cache
            def read_blocks(path):
                return {block["source_ref"]: block["text"] for block in parse_docx(path)["source_blocks"]}

            result = verify_semantic(corpus.resolve(), cases, read_json(output / "relations.json"), read_blocks)
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(result["observed"][case["id"]], case["expected"])

    def test_10_attribute_cases(self):
        cases = read_json(SAMPLES / "attribute-cases.json")
        self.assertEqual(len({case["id"] for case in cases}), 10)
        self.assertEqual(len(cases), 10)

        @cache
        def read_attributes(identity, expected_hash):
            source = snapshot_path(identity, expected_hash)
            tree = parse_docx(source, document_id=identity)
            node, attrs = scan(source, source.name, [corpus_catalog()[identity]])
            self.assertNotEqual(node["status"], "READ_ERROR", identity)
            return tree, attrs

        for case in cases:
            with self.subTest(case=case["id"], reviewed_result=case["actual"]["result"]):
                tree, attrs = read_attributes(case["document_id"], case["sha256"])
                blocks = {block["source_ref"]: block["text"] for block in tree["source_blocks"]}
                for span in evidence_spans(case):
                    verify_span(case["id"], span, blocks)
                rows = [row for row in attrs if row["source_ref"] == case["source_ref"]
                        and row["start"] < case["end"] and case["start"] < row["end"]]
                reviewed = case["actual"]["rows"]
                scope = case["expected"]["location"]["scope"]
                fallback = {
                    "SOURCE_BODY": ("numbered_provisions", "BEFORE_BODY"),
                    "ATTACHED_BODY": ("attached_provisions", "AFTER_BODY"),
                }.get(scope)
                if fallback and find_spec(f"backend.app.context.{fallback[0]}") is None:
                    self.assertEqual(rows, [], "Do not attribute this clause to the main body")
                    self.assertIn((case["source_ref"], fallback[1]),
                                  {(span["source_ref"], span["region"]) for span in tree["outside"]})
                    expected, = reviewed
                    self.assert_attribute_values(case, extract_block(expected["quote"], expected["start"]), expected)
                    labels = classify_provision(expected["quote"], expected["start"])
                    self.assertEqual([label["code"] for label in labels], expected["semantic_label_codes"])
                    continue

                self.assertEqual(len(rows), len(reviewed))
                if case["expected"]["disposition"] == "EXCLUDE_QUOTED_PAYLOAD":
                    self.assertEqual(rows, [])
                for row, expected in zip(rows, reviewed):
                    for key in ("article", "clause", "point", "source_ref", "start", "end", "quote"):
                        self.assertEqual(row[key], expected[key], key)
                    self.assertEqual(row.get("extraction_scope", "ARTICLES"), expected["scope"])
                    if scope == "ATTACHED_BODY":
                        self.assertEqual(row["component_id"], case["expected"]["location"]["component_id"])
                    self.assert_attribute_values(case, row["values"], expected)
                    self.assertEqual([label["code"] for label in row["semantic_labels"]],
                                     expected["semantic_label_codes"])

    def assert_attribute_values(self, case, values, expected):
        found = {key: value for key, value in values.items() if value["status"] == "FOUND"}
        reviewed = expected["fields_found"].copy()
        # Main adds vocabulary for these two fields. Either branch must preserve the
        # exact reviewed wording and offsets when it emits the field.
        extension = {"AT-01": "activity", "AT-02": "object"}.get(case["id"])
        if extension and extension not in found:
            reviewed.pop(extension)
        self.assertEqual(found, reviewed)
        for field in expected["fields_not_found"]:
            self.assertEqual(values[field], {"status": "NOT_FOUND", "value": None})
