"""Classify and score each SemanticChange using the supported pilot rubric."""
from .semantic_rules import classify_pair

PRIORITY = ('CONSEQUENCES_SANCTIONS', 'RIGHTS_DUTIES_ACTIONS', 'SUBJECT_OBJECT',
            'CONDITIONS_EXCEPTIONS', 'PROCEDURE_AUTHORITY', 'TIME_QUANTITY',
            'SCOPE_EFFECT_TRANSITION', 'DEFINITIONS_REFERENCES')


def _verified_rule(change):
    before, after = change["old_quote"], change["new_quote"]
    if not before or not after:
        return None
    evidence = change["evidence"]
    if not any(ref["document_id"] == "v1" and before in ref["quote"] for ref in evidence):
        return None
    if not any(ref["document_id"] == "s" and after in ref["quote"] for ref in evidence):
        return None
    match = classify_pair(before, after)
    if match is None:
        return None
    expected = {(a.group, a.before, a.after) for a in match.aspects}
    actual = {(a["field_group"], a["old_value"], a["new_value"]) for a in change["aspects"]}
    return match if expected == actual else None


def score_changes(semantic, *, equivalent_procedure_ids=(), core_duty_removal_ids=()):
    """Approval inputs are change IDs reviewed within this result by the caller."""
    levels_requiring_review = {
        "MEDIUM": (set(equivalent_procedure_ids), "Cần xác nhận yêu cầu cốt lõi của hai phương thức tương đương."),
        "CRITICAL": (set(core_duty_removal_ids), "Cần reviewer xác nhận nghĩa vụ cốt lõi bị bỏ hoàn toàn."),
    }
    scores = []
    for change in semantic["changes"]:
        groups = {a["field_group"] for a in change["aspects"]}
        category = next((g for g in PRIORITY if g in groups), None)
        level = None
        review = change["review_reason"]
        explanation = ""
        if change["is_meaningful_change"] is False and not groups:
            category, level = "WORDING_ONLY", "LOW"
            explanation = "Hai cách diễn đạt thời hạn tương đương trong đoạn đã đối chiếu."
        elif change["is_meaningful_change"] is True and groups and not change["needs_review"]:
            rule = _verified_rule(change)
            if rule:
                level = rule.severity
                if level in levels_requiring_review:
                    approved, missing = levels_requiring_review[level]
                    if change["change_id"] not in approved:
                        level, review = None, missing
                if level:
                    basis = {
                        "HIGH": "Tiêu chí pilot xác định thay đổi đáng kể.",
                        "MEDIUM": "Người rà soát đã xác nhận yêu cầu cốt lõi tương đương.",
                        "CRITICAL": "Người rà soát đã xác nhận việc bỏ toàn bộ nghĩa vụ cốt lõi.",
                    }[level]
                    explanation = f"{basis} {change['diff_details']}"
        if level is None:
<<<<<<< Updated upstream
            reason = reason or 'Chưa đủ căn cứ chấm mức tác động theo rubric; cần kiểm tra.'
        scores.append({'change_id': change['change_id'], 'category': category, 'significance': level,
                       'is_critical': level == 'CRITICAL' if level else None,
                       'reason': reason if level is None else 'Áp dụng quy tắc pilot đã hỗ trợ, không suy mức từ số chữ thay đổi.',
                       'needs_review': bool(reason), 'review_reason': reason})
=======
            review = review or "Chưa đủ căn cứ chấm mức tác động theo tiêu chí pilot."
            explanation = review
        if category and len(groups) > 1:
            explanation = f"Chọn {category} theo thứ tự ưu tiên của hướng dẫn gán nhãn. {explanation}".strip()
        scores.append({"change_id": change["change_id"], "category": category, "significance": level,
                       "is_critical": level == "CRITICAL" if level else None,
                       "reason": explanation or review, "needs_review": bool(review), "review_reason": review})
>>>>>>> Stashed changes
    return scores
