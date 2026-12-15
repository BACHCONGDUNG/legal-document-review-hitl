"""The S report states indirect impact only for edges bound to the V1 in use."""
import unittest

from backend.app.change_analysis.text_diff import compute_text_diff
from backend.app.context import indirect_impact


SET_EVENT = ("Thời điểm có hiệu lực của đăng ký đối với quyền sử dụng đất, tài sản gắn liền "
             "với đất là thời điểm cơ quan đăng ký ghi, cập nhật nội dung đăng ký vào "
             "Sổ địa chính")
BEFORE = (f"a) {SET_EVENT}; đối với tàu bay là thời điểm cơ quan đăng ký ghi vào "
          "Sổ đăng bạ tàu bay Việt Nam;")


def edge():
    return {
        "id": "LAND_SECURITY_REGISTRATION_TIME:v1:b", "type": "SEMANTIC",
        "rule_id": "LAND_SECURITY_REGISTRATION_TIME", "status": "SUPPORTED",
        "scope": {"asset": "quyền sử dụng đất"},
        "source": {"document_id": "dataset:159372", "number": "99/2022/NĐ-CP",
                   "article": "6", "clause": "1", "point": "a", "source_ref": "block:60",
                   "version_sha256": "sha-v1", "quote": BEFORE,
                   "values": {"semantic_role": {"value": SET_EVENT,
                                                "code": "sets_registration_time"}}},
        "target": {"document_id": "dataset:147004", "number": "21/2021/NĐ-CP",
                   "article": "23", "clause": "2", "source_ref": "block:121",
                   "version_sha256": "sha-b", "quote": "thời điểm đăng ký tại cơ quan có thẩm quyền"},
    }


USE_EVENT = ("thời điểm đăng ký tại cơ quan có thẩm quyền theo quy định của pháp luật liên quan "
             "là thời điểm biện pháp bảo đảm phát sinh hiệu lực đối kháng với người thứ ba")
USE_BEFORE = f"2. Trường hợp biện pháp bảo đảm phải đăng ký thì {USE_EVENT}."


def two_way_edge():
    """Hai đầu cạnh đều có vai trò ngữ nghĩa, nên sửa đầu nào cũng xét được."""
    result = edge()
    result["target"].update(quote=USE_BEFORE, values={
        "semantic_role": {"value": USE_EVENT, "code": "uses_registration_time"}})
    return result


def amendment(after, locator="Điều 6 / khoản 1 / điểm a", **extra):
    item = {"amendment_id": "s:amendment_1", "operation": "AMEND", "applicability": "APPLIES",
            "target_locator": locator, "before_text": BEFORE, "after_text": after,
            "instruction": {"document_id": "s", "source_refs": ["block:4"], "quote": "sửa đổi điểm a"},
            **extra}
    return {"amendment": item, "text_diff": compute_text_diff(item)}


def target(results, digest="sha-v1", **extra):
    return {"target_id": "99/2022/NĐ-CP", "source_bindings": {"v1": {"content_sha256": digest}},
            "report": {"results": results, "warnings": [], "errors": []}, **extra}


TOUCHED = BEFORE.replace("ghi, cập nhật nội dung đăng ký vào Sổ địa chính",
                         "cập nhật nội dung đăng ký vào Cơ sở dữ liệu", 1)


class LocatorTests(unittest.TestCase):
    def test_reads_the_levels_the_instruction_states(self):
        self.assertEqual(indirect_impact.parse_locator("Điều 6 / khoản 1 / điểm a"),
                         {"article": "6", "clause": "1", "point": "a", "unreadable": []})

    def test_keeps_unstated_levels_empty(self):
        self.assertEqual(indirect_impact.parse_locator("Điều 23"),
                         {"article": "23", "clause": None, "point": None, "unreadable": []})

    def test_source_detail_after_the_separator_is_not_a_unit(self):
        self.assertEqual(
            indirect_impact.parse_locator("Điều 6 / khoản 1 / điểm a · block:60 · ký tự 12:30"),
            {"article": "6", "clause": "1", "point": "a", "unreadable": []})

    def test_a_part_the_rule_cannot_read_is_reported(self):
        self.assertEqual(indirect_impact.parse_locator("Điều 6 / khoản 1 / các điểm b và c"),
                         {"article": "6", "clause": "1", "point": None,
                          "unreadable": ["các điểm b và c"]})

    def test_an_unreadable_locator_states_no_unit(self):
        for locator in (None, ""):
            self.assertEqual(indirect_impact.parse_locator(locator),
                             {"article": None, "clause": None, "point": None, "unreadable": []})
        self.assertEqual(indirect_impact.parse_locator("Phạm vi văn bản")["article"], None)


class AnalyseTests(unittest.TestCase):
    def test_without_rule_data_the_report_stays_not_run(self):
        impacts, status, warnings = indirect_impact.analyse([target([amendment(TOUCHED)])], [])
        self.assertIsNone(impacts)
        self.assertEqual(status, "NOT_RUN")
        self.assertEqual([code for code, _ in warnings], ["INDIRECT_ANALYSIS_NOT_RUN"])

    def test_an_edge_on_another_snapshot_is_not_used(self):
        impacts, status, warnings = indirect_impact.analyse(
            [target([amendment(TOUCHED)], digest="sha-other")], [edge()])
        self.assertIsNone(impacts)
        self.assertEqual(status, "NOT_RUN")
        self.assertIn("INDIRECT_NO_EDGE_FOR_TARGET", [code for code, _ in warnings])

    def test_a_change_inside_the_grounded_wording_reaches_the_report(self):
        impacts, status, warnings = indirect_impact.analyse(
            [target([amendment(TOUCHED)])], [edge()])
        self.assertEqual(status, "PARTIAL")
        self.assertEqual([code for code, _ in warnings], ["INDIRECT_ANALYSIS_SCOPE_LIMITED"])
        self.assertEqual(len(impacts), 1)
        impact = impacts[0]
        self.assertEqual(impact["status"], "POTENTIALLY_AFFECTED")
        self.assertEqual(impact["target_id"], "99/2022/NĐ-CP")
        self.assertEqual(impact["amendment_id"], "s:amendment_1")
        self.assertEqual(impact["target_locator"], "Điều 6 / khoản 1 / điểm a")
        self.assertEqual(impact["related_provision"]["number"], "21/2021/NĐ-CP")
        self.assertEqual(impact["amended_provision"]["number"], "99/2022/NĐ-CP")
        self.assertTrue(impact["limits"])
        self.assertNotIn("change", impact)
        self.assertEqual(indirect_impact.summary(impacts)["by_status"],
                         {"POTENTIALLY_AFFECTED": 1})

    def test_an_instruction_on_another_point_shows_no_impact(self):
        impacts, status, _ = indirect_impact.analyse(
            [target([amendment(TOUCHED, locator="Điều 6 / khoản 1 / điểm b")])], [edge()])
        self.assertEqual(status, "PARTIAL")
        self.assertEqual(impacts[0]["status"], "NO_IMPACT_SHOWN")

    def test_a_stated_whole_clause_still_reaches_the_point(self):
        impacts, _, _ = indirect_impact.analyse(
            [target([amendment(TOUCHED, locator="Điều 6 / khoản 1")])], [edge()])
        self.assertEqual(impacts[0]["status"], "POTENTIALLY_AFFECTED")

    def test_a_review_code_from_the_pair_report_keeps_the_scope_unresolved(self):
        entry = target([amendment(TOUCHED)])
        entry["report"]["warnings"] = [{"amendment_id": "s:amendment_1",
                                        "code": "UNSUPPORTED_COMPOUND_INSTRUCTION",
                                        "stage": "linker", "message": "chỉ dẫn ghép"}]
        impacts, _, _ = indirect_impact.analyse([entry], [edge()])
        self.assertEqual(impacts[0]["status"], "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_COMPOUND_INSTRUCTION", impacts[0]["reason"])

    def test_an_instruction_for_another_document_is_left_out(self):
        item = amendment(TOUCHED)
        item["amendment"]["applicability"] = "OTHER_DOCUMENT"
        impacts, _, _ = indirect_impact.analyse([target([item])], [edge()])
        self.assertEqual(impacts, [])

    def test_a_target_without_a_comparison_is_left_out(self):
        entry = target([amendment(TOUCHED)])
        entry["report"] = None
        impacts, status, _ = indirect_impact.analyse([entry], [edge()])
        self.assertIsNone(impacts)
        self.assertEqual(status, "NOT_RUN")

    def test_an_unread_point_keeps_the_scope_open(self):
        """Nêu điểm nhưng chưa đọc được khác hẳn với nêu rõ sửa cả khoản."""
        impacts, _, _ = indirect_impact.analyse(
            [target([amendment(TOUCHED, locator="Điều 6 / khoản 1 / các điểm b và c")])], [edge()])
        self.assertEqual(impacts[0]["status"], "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_LOCATOR", impacts[0]["reason"])

    def test_the_same_hash_under_another_number_is_kept_for_review(self):
        entry = target([amendment(TOUCHED)])
        entry["target_id"] = "98/2022/NĐ-CP"
        impacts, status, _ = indirect_impact.analyse([entry], [edge()])
        self.assertEqual(status, "PARTIAL")
        self.assertEqual([impact["status"] for impact in impacts], ["NEEDS_REVIEW"])
        self.assertIn("98/2022/NĐ-CP", impacts[0]["reason"])
        self.assertIsNone(impacts[0]["amendment_id"])
        self.assertIsNone(impacts[0]["related_provision"])

    def test_an_edge_without_a_number_still_runs(self):
        entry = edge()
        entry["source"].pop("number")
        impacts, _, _ = indirect_impact.analyse([target([amendment(TOUCHED)])], [entry])
        self.assertEqual(impacts[0]["status"], "POTENTIALLY_AFFECTED")

    def test_an_s_amending_the_other_endpoint_points_back(self):
        """Cạnh vô hướng: S sửa 21/2021 thì quy định liên quan là 99/2022."""
        after = USE_BEFORE.replace(" theo quy định của pháp luật liên quan", "", 1)
        item = {"amendment": {"amendment_id": "s:amendment_1", "operation": "AMEND",
                              "applicability": "APPLIES", "target_locator": "Điều 23 / khoản 2",
                              "before_text": USE_BEFORE, "after_text": after,
                              "instruction": {"document_id": "s", "source_refs": ["block:4"],
                                              "quote": "sửa đổi khoản 2 Điều 23"}}}
        item["text_diff"] = compute_text_diff(item["amendment"])
        entry = target([item], digest="sha-b")
        entry["target_id"] = "21/2021/NĐ-CP"
        impacts, status, _ = indirect_impact.analyse([entry], [two_way_edge()])
        self.assertEqual(status, "PARTIAL")
        self.assertEqual(impacts[0]["status"], "POTENTIALLY_AFFECTED")
        self.assertEqual(impacts[0]["amended_provision"]["number"], "21/2021/NĐ-CP")
        self.assertEqual(impacts[0]["related_provision"]["number"], "99/2022/NĐ-CP")

    def test_an_instruction_without_a_text_diff_stays_under_review(self):
        item = amendment(TOUCHED)
        item["text_diff"] = None
        item["amendment"]["after_text"] = None
        impacts, _, _ = indirect_impact.analyse([target([item])], [edge()])
        self.assertEqual(impacts[0]["status"], "NEEDS_REVIEW")


if __name__ == "__main__":
    unittest.main()
