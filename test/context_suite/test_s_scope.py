"""Scope of S is decided from the civil catalog, and never claimed without evidence."""
import unittest

from backend.app.document_processing.target_lookup import Candidate
from backend.app.s_scope import check_scope
from pathlib import Path


def entry(number, title="Nghị định mẫu"):
    return Candidate(number, Path(f"/corpus/{number}.docx"), "sha", title, "01/01/2020",
                     "https://vbpl.vn/x", "", issuing_body="Chính phủ")


def lookup(targets=(), unresolved=()):
    return {"targets": [{"document_number": number} for number in targets],
            "unresolved": [{"mentioned_numbers": list(numbers)} for numbers in unresolved]}


class ScopeTests(unittest.TestCase):
    def test_a_target_in_the_catalog_puts_s_in_scope(self):
        result = check_scope(None, lookup(targets=["99/2022/NĐ-CP"]), [entry("99/2022/NĐ-CP")])
        self.assertEqual(result["status"], "IN_SCOPE")
        self.assertEqual([row["kind"] for row in result["evidence"]], ["TARGET_IN_CATALOG"])
        self.assertIn("99/2022/NĐ-CP", result["reason"])

    def test_s_itself_in_the_catalog_is_evidence(self):
        result = check_scope("18/2026/NĐ-CP", lookup(targets=["77/2099/NĐ-CP"]),
                             [entry("18/2026/NĐ-CP")])
        self.assertEqual(result["status"], "IN_SCOPE")
        self.assertEqual(result["evidence"][0]["kind"], "S_IN_CATALOG")
        self.assertEqual(result["numbers_outside_catalog"], ["77/2099/NĐ-CP"])

    def test_nothing_in_the_catalog_stays_under_review(self):
        result = check_scope("18/2026/NĐ-CP", lookup(targets=["77/2099/TT-BGTVT"]), [])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertIn("77/2099/TT-BGTVT", result["reason"])
        self.assertEqual(result["evidence"], [])
        self.assertTrue(result["limits"])

    def test_numbers_only_mentioned_are_reported(self):
        result = check_scope(None, lookup(unresolved=[["12/2020/NĐ-CP", "13/2020/NĐ-CP"]]), [])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertEqual(result["unresolved_numbers"], ["12/2020/NĐ-CP", "13/2020/NĐ-CP"])

    def test_without_any_number_the_reason_says_so(self):
        result = check_scope(None, lookup(), [])
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertIn("Chưa đọc được số hiệu", result["reason"])

    def test_the_check_never_claims_a_document_is_outside_civil_law(self):
        result = check_scope(None, lookup(targets=["77/2099/TT-BGTVT"]), [])
        self.assertNotEqual(result["status"], "OUT_OF_SCOPE")
        self.assertIn("không kết luận", " ".join(result["limits"]))


if __name__ == "__main__":
    unittest.main()
