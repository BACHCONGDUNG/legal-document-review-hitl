"""Pilot rules from annotation guide EX-01–08, EX-12 and handoff controls."""
import unittest
from copy import deepcopy
from functools import partial

from backend.app.change_analysis.scorer import score_changes
from backend.app.change_analysis.semantic_diff import detect_semantic_changes
from backend.app.change_analysis.text_diff import compute_text_diff
from backend.app.context.context_builder import ContextBuild
from backend.app.context.semantic_bridge import run_semantic_stage
from backend.app.schemas.contracts import SemanticDiffResult, ScoringResult
from backend.app.schemas.report_validation import validate_payload
from test.handoff_suite.test_fixture_consistency import load


def make_item(before, after):
    item = deepcopy(load("document_to_text_diff")["input"])
    item.update(before_text=before, after_text=after, needs_review=False, review_reason="")
    item["context"].update(evidence=[], references=[])
    item["evidence"] = [
        {"document_id": "v1", "source_refs": ["block:1"], "quote": before},
        {"document_id": "s", "source_refs": ["block:2"], "quote": after},
    ]
    return item


def analyze(item, *, complete=True):
    result = detect_semantic_changes(item, compute_text_diff(item), context_complete=complete)
    validate_payload(SemanticDiffResult, result)
    for score in score_changes(result):
        validate_payload(ScoringResult, score)
    return result


class SemanticScoringTests(unittest.TestCase):
    def test_wording_quote_and_score_with_other_review_warning(self):
        item = make_item("Đơn vị nộp báo cáo chậm nhất vào ngày 12.",
                         "Đơn vị nộp báo cáo không muộn hơn ngày 12.")
        item.update(needs_review=True, review_reason="Cần kiểm tra hiệu lực.")
        result = analyze(item, complete=False)
        change, = result["changes"]
        score, = score_changes(result)
        self.assertIs(change["is_meaningful_change"], False)
        self.assertEqual(change["aspects"], [])
        self.assertEqual((score["category"], score["significance"]), ("WORDING_ONLY", "LOW"))
        self.assertTrue(score["needs_review"])

    def test_two_aspects_of_one_obligation(self):
        before = "Đơn vị vận hành phải báo cáo khi sự cố kéo dài quá 30 phút."
        after = "Đơn vị vận hành và đơn vị cung cấp dịch vụ phải báo cáo khi sự cố kéo dài quá 15 phút."
        result = analyze(make_item(before, after))
        change, = result["changes"]
        self.assertEqual([a["field_group"] for a in change["aspects"]], ["SUBJECT_OBJECT", "TIME_QUANTITY"])
        score, = score_changes(result)
        self.assertEqual((score["category"], score["significance"]), ("SUBJECT_OBJECT", "HIGH"))
        for aspect in change["aspects"]:
            self.assertIn(aspect["old_quote"], before)
            self.assertIn(aspect["new_quote"], after)

    def test_independent_obligations_stay_separate(self):
        result = analyze(make_item(
            "Đơn vị nộp báo cáo trong thời hạn 30 ngày. Cơ quan tiếp nhận phải trả lời trong thời hạn 15 ngày.",
            "Đơn vị nộp báo cáo trong thời hạn 15 ngày. Cơ quan tiếp nhận phải trả lời trong thời hạn 10 ngày.",
        ))
        self.assertEqual(len(result["changes"]), 2)
        self.assertEqual(len({c["change_id"] for c in result["changes"]}), 2)
        self.assertEqual([s["significance"] for s in score_changes(result)], ["HIGH", "HIGH"])

    def test_bridge_passes_the_enriched_item_and_same_text_diff(self):
        item = make_item("Đơn vị nộp báo cáo trong thời hạn 30 ngày.",
                         "Đơn vị nộp báo cáo trong thời hạn 15 ngày.")
        context, text, result = run_semantic_stage(
            item, context_prepare=lambda value: ContextBuild(value, [], None),
            context_work=lambda value, diff: ContextBuild(value, [], None),
            text_diff=compute_text_diff,
            semantic_diff=partial(detect_semantic_changes, context_complete=True),
        )
        self.assertEqual(context.amendment["amendment_id"], text["amendment_id"])
        self.assertEqual(result["amendment_id"], text["amendment_id"])
        self.assertEqual(score_changes(result)[0]["significance"], "HIGH")

    def test_incomplete_context_cannot_confirm_severity(self):
        result = analyze(make_item("Đơn vị nộp báo cáo trong thời hạn 30 ngày.",
                                   "Đơn vị nộp báo cáo trong thời hạn 15 ngày."), complete=False)
        score, = score_changes(result)
        self.assertEqual(score["category"], "TIME_QUANTITY")
        self.assertIsNone(score["significance"])
        self.assertIsNone(score["is_critical"])
        self.assertTrue(score["needs_review"])

    def test_calendar_deadline_and_other_rule_categories(self):
        cases = [
            ("Đơn vị nộp báo cáo vào ngày 12 của tháng tiếp theo.",
             "Đơn vị nộp báo cáo vào ngày 10 của tháng tiếp theo.", "TIME_QUANTITY", "HIGH"),
            ("Đơn vị được chuyển hạn nếu ngày cuối là ngày nghỉ.",
             "Đơn vị được chuyển hạn nếu ngày cuối là ngày nghỉ, trừ trường hợp hệ thống tiếp nhận trực tuyến vẫn hoạt động.",
             "CONDITIONS_EXCEPTIONS", "HIGH"),
            ("Hoạt động kiểm tra bao gồm thu thập thông tin, đánh giá và khuyến nghị.",
             "Hoạt động kiểm tra bao gồm thu thập thông tin và đánh giá.", "DEFINITIONS_REFERENCES", None),
            ("Quy định này có hiệu lực từ ngày 01/01/2030.",
             "Quy định này có hiệu lực từ ngày 01/07/2030.", "SCOPE_EFFECT_TRANSITION", None),
        ]
        for before, after, group, level in cases:
            with self.subTest(group=group):
                result = analyze(make_item(before, after))
                score, = score_changes(result)
                self.assertEqual((score["category"], score["significance"]), (group, level))

    def test_rubric_requires_confirmation_of_equivalence_and_core_duty(self):
        procedure = analyze(make_item("Đơn vị nộp báo cáo qua cổng điện tử A.",
                                      "Đơn vị nộp báo cáo qua cổng điện tử B."))
        duty = analyze(make_item("Đơn vị vận hành phải báo cáo mọi sự cố.",
                                 "Đơn vị vận hành không phải báo cáo bất kỳ sự cố nào."))
        for result, keyword, expected in (
            (procedure, "equivalent_procedure_ids", "MEDIUM"),
            (duty, "core_duty_removal_ids", "CRITICAL"),
        ):
            with self.subTest(level=expected):
                self.assertIsNone(score_changes(result)[0]["significance"])
                approved = {keyword: {result["changes"][0]["change_id"]}}
                score, = score_changes(result, **approved)
                self.assertEqual(score["significance"], expected)
                self.assertEqual(score["is_critical"], expected == "CRITICAL")
        partial = analyze(make_item("Đơn vị vận hành phải báo cáo mọi sự cố.",
                                    "Đơn vị vận hành không phải báo cáo mọi sự cố."))
        self.assertIsNone(score_changes(partial, core_duty_removal_ids={
            partial["changes"][0]["change_id"]})[0]["significance"])

    def test_known_reference_change_with_table_missing(self):
        result = analyze(make_item("Mức thu được xác định theo bảng A.",
                                   "Mức thu được xác định theo bảng B."), complete=False)
        change, = result["changes"]
        self.assertIs(change["is_meaningful_change"], True)
        self.assertEqual(change["aspects"][0]["new_value"], "bảng B")
        score, = score_changes(result)
        self.assertEqual(score["category"], "DEFINITIONS_REFERENCES")
        self.assertIsNone(score["significance"])
        self.assertTrue(score["needs_review"])

    def test_grounded_derived_phrase_never_quotes_reconstructed_sentence(self):
        item = make_item("Mức thu được xác định theo bảng A.", "Mức thu được xác định theo bảng B.")
        item["evidence"].pop()
        item["after_basis"] = "DERIVED"
        item["instruction"]["quote"] = 'Thay cụm từ “bảng A” bằng cụm từ “bảng B” tại Điều 2.'
        result = analyze(item, complete=False)
        change, = result["changes"]
        self.assertIs(change["is_meaningful_change"], True)
        self.assertIsNone(change["new_quote"])
        self.assertEqual(change["aspects"][0]["new_quote"], "bảng B")
        item["instruction"]["quote"] = 'Thay cụm từ “bảng A” bằng cụm từ “bảng C” tại Điều 2.'
        self.assertIsNone(analyze(item)["changes"][0]["is_meaningful_change"])

    def test_unverified_data_and_invalid_diff(self):
        item = make_item("Cơ quan trả lời trong thời hạn 30 ngày.", "Cơ quan trả lời trong thời hạn 15 ngày.")
        diff = compute_text_diff(item)
        diff["amendment_id"] = "wrong"
        with self.assertRaises(ValueError):
            detect_semantic_changes(item, diff, context_complete=True)
        item["evidence"].pop()
        self.assertIsNone(analyze(item)["changes"][0]["is_meaningful_change"])

    def test_verified_working_day_rule_is_retained(self):
        item = make_item("Đơn vị phải báo cáo trong 30 ngày.", "Đơn vị phải báo cáo trong 15 ngày.")
        rule = {"document_id": "v1", "source_refs": ["block:3"],
                "quote": "Thời hạn tại Điều 2 được tính theo ngày làm việc."}
        item["target_locator"] = "Điều 2"
        item["context"]["evidence"] = [rule]
        result = analyze(item)
        aspect, = result["changes"][0]["aspects"]
        self.assertEqual(aspect["new_value"], "15 ngày làm việc")
        self.assertIn(rule, aspect["evidence"])
        self.assertIsNone(score_changes(result)[0]["significance"])
        rule["quote"] = "Thời hạn tại Điều 3 được tính theo ngày làm việc."
        self.assertIsNone(analyze(item)["changes"][0]["is_meaningful_change"])
