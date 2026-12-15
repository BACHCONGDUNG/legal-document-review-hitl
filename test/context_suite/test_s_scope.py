"""Scope is decided per target, and never claimed without catalog evidence."""
from pathlib import Path
import unittest

from backend.app.document_processing.target_lookup import Candidate
from backend.app.s_scope import check_scope, scope_warnings


def entry(number, field_label="Đăng ký giao dịch bảo đảm"):
    return Candidate(number, Path(f"/corpus/{number}.docx"), "sha", "Nghị định mẫu",
                     "01/01/2020", "https://vbpl.vn/x", "", issuing_body="Chính phủ",
                     field_label=field_label)


def target(number, ref="block:4", quote="Sửa đổi một số điều"):
    return {"document_number": number,
            "instructions": [{"document_id": "s", "source_refs": [ref], "quote": quote}]}


def lookup(targets=(), unresolved=()):
    return {"targets": list(targets),
            "unresolved": [{"mentioned_numbers": list(numbers),
                            "instruction": {"document_id": "s", "source_refs": ["block:9"],
                                            "quote": "Sửa đổi các nghị định có liên quan"}}
                           for numbers in unresolved]}


class ScopeTests(unittest.TestCase):
    def test_a_target_in_the_catalog_is_in_scope_with_its_field(self):
        result = check_scope(None, lookup([target("99/2022/NĐ-CP")]), [entry("99/2022/NĐ-CP")])
        self.assertEqual(result["status"], "IN_SCOPE")
        row = result["targets"][0]
        self.assertEqual(row["status"], "IN_SCOPE")
        self.assertIn("Đăng ký giao dịch bảo đảm", row["reason"])
        self.assertEqual(row["instruction_refs"], ["block:4"])
        self.assertEqual(scope_warnings(result), [])

    def test_an_unclassified_field_is_not_quoted_as_a_field(self):
        result = check_scope(None, lookup([target("99/2022/NĐ-CP")]),
                             [entry("99/2022/NĐ-CP", field_label="Chưa phân loại")])
        self.assertNotIn("Chưa phân loại", result["targets"][0]["reason"])

    def test_a_mixed_s_keeps_the_civil_target_and_names_the_other(self):
        result = check_scope(None,
                             lookup([target("99/2022/NĐ-CP"), target("100/2019/NĐ-CP", "block:7")]),
                             [entry("99/2022/NĐ-CP")])
        self.assertEqual(result["status"], "IN_SCOPE")
        self.assertEqual(result["targets_in_scope"], 1)
        self.assertEqual(result["targets_needing_review"], 1)
        self.assertIn("1/2 đích", result["reason"])
        self.assertIn("100/2019/NĐ-CP", result["reason"])
        other = result["targets"][1]
        self.assertEqual(other["status"], "NEEDS_REVIEW")
        self.assertEqual(other["instruction_refs"], ["block:7"])
        self.assertIsNone(other["catalog"])
        self.assertEqual([code for code, _ in scope_warnings(result)], ["S_SCOPE_PARTIAL"])

    def test_no_target_in_the_catalog_stays_under_review(self):
        result = check_scope("90/2026/NĐ-CP", lookup([target("100/2019/NĐ-CP")]), [])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertIn("100/2019/NĐ-CP", result["reason"])
        self.assertEqual([code for code, _ in scope_warnings(result)], ["S_SCOPE_NEEDS_REVIEW"])

    def test_s_itself_in_the_catalog_is_weaker_evidence_but_counts(self):
        result = check_scope("18/2026/NĐ-CP", lookup([target("100/2019/NĐ-CP")]),
                             [entry("18/2026/NĐ-CP")])
        self.assertEqual(result["status"], "IN_SCOPE")
        self.assertTrue(result["amendment_in_catalog"])
        self.assertIn("chưa đích nào", result["reason"])
        self.assertEqual([code for code, _ in scope_warnings(result)], ["S_SCOPE_PARTIAL"])

    def test_an_instruction_without_a_target_is_listed_with_its_source(self):
        result = check_scope(None, lookup(unresolved=[["12/2020/NĐ-CP"]]), [])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertEqual(result["unresolved"][0]["instruction_refs"], ["block:9"])
        self.assertIn("12/2020/NĐ-CP", result["reason"])

    def test_without_any_number_the_reason_says_so(self):
        result = check_scope(None, lookup(), [])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertIn("Chưa đọc được số hiệu", result["reason"])

    def test_the_check_never_claims_a_document_is_outside_civil_law(self):
        result = check_scope(None, lookup([target("100/2019/NĐ-CP")]), [])
        self.assertNotEqual(result["status"], "OUT_OF_SCOPE")
        self.assertNotIn("OUT_OF_SCOPE", [row["status"] for row in result["targets"]])
        self.assertIn("không bị kết luận", " ".join(result["limits"]))


if __name__ == "__main__":
    unittest.main()
