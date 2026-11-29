"""Build semantic changes from validated local text and source evidence."""
from copy import deepcopy
import re

from ..document_processing.amendment_linker import PHRASE
from .semantic_rules import classify_pair, normalize
from .text_diff import validate_text_diff


<<<<<<< Updated upstream
_DEADLINE = re.compile(r'trong thời hạn (?P<value>[1-9]\d*) ngày')
_WORKING_DAY_DEADLINE = re.compile(r'trong (?:thời hạn )?(?P<value>[1-9]\d*) ngày\b')


def deadline_values(old, new, *, working_days=False):
    pattern = _WORKING_DAY_DEADLINE if working_days else _DEADLINE
    a, b = list(pattern.finditer(old)), list(pattern.finditer(new))
    if len(a) != 1 or len(b) != 1:
        return None
    x, y = a[0], b[0]
    if old[:x.start('value')] + '<N>' + old[x.end('value'):] != new[:y.start('value')] + '<N>' + new[y.end('value'):]:
        return None
    if x['value'] == y['value']:
        return None
    unit = 'ngày làm việc' if working_days else 'ngày'
    return f"{x['value']} {unit}", f"{y['value']} {unit}"


def _working_day_rule_applies(item):
    locator = item['target_locator'].strip()
    rule = f'Thời hạn tại {locator} được tính theo ngày làm việc.'.casefold()
    return any(
        evidence['document_id'] == item['target_document']
        and unicodedata.normalize('NFC', evidence['quote']).strip().casefold() == rule
        for evidence in item['context']['evidence']
    )
=======
def _evidence_for(text, document_id, evidence):
    return [ref for ref in evidence
            if text and ref["document_id"] == document_id and ref["source_refs"] and text in ref["quote"]]


def _working_day_sources(item):
    rule = normalize(f"Thời hạn tại {item['target_locator'].strip()} được tính theo ngày làm việc.")
    return [ref for ref in item["context"]["evidence"]
            if ref["document_id"] == item["target_document"] and normalize(ref["quote"]) == rule]


def _units(text):
    # Clause markers such as "1." stay with the first sentence.
    if any(mark in text for mark in ('“', '”', '"')):
        return [text.strip()]
    return [part for part in re.split(r"(?<!\d)(?<=[.!?])\s+|\n+", text.strip()) if part]


def _joined(reasons):
    return " ".join(dict.fromkeys(filter(None, reasons)))
>>>>>>> Stashed changes


def detect_semantic_changes(item, text_diff, *, context_complete=False):
    """Keep partial facts without treating retrieved evidence as context approval."""
    validate_text_diff(item, text_diff)
    aid = item["amendment_id"]
    before, after = item["before_text"], item["after_text"]
    evidence = item["evidence"] + item["context"]["evidence"]
    instruction = item["instruction"]
    old_refs = _evidence_for(before, item["target_document"], evidence)
    new_refs = _evidence_for(after, "s", evidence + [instruction]) if item["after_basis"] == "QUOTED" else []
    phrase = PHRASE.fullmatch(instruction["quote"].strip()) if item["after_basis"] == "DERIVED" else None
    derived = (
        phrase and instruction["document_id"] == "s" and instruction["source_refs"] and before
        and before.count(phrase["old"]) == 1 and before.replace(phrase["old"], phrase["new"], 1) == after
    )
    reasons = [item["review_reason"]] if item["needs_review"] else []
    if not context_complete:
        reasons.append("Chưa xác nhận đủ ngữ cảnh và hiệu lực để đánh giá toàn bộ tác động.")
    missing = [ref["target_locator"] for ref in item["context"]["references"] if ref["status"] != "AVAILABLE"]
    if missing:
        reasons.append(f"Cần bổ sung nguồn dẫn chiếu: {', '.join(missing)}.")
    grounded = bool(item["applicability"] == "APPLIES" and item["operation"] == "AMEND"
                    and item["target_unit_ids"] and old_refs and (new_refs or derived))
    if not grounded:
        reasons.append("Chưa xác minh được đích và nguồn cho nội dung trước–sau.")
    if grounded and before == after:
        reason = _joined(reasons)
        return {"amendment_id": aid, "changes": [], "needs_review": bool(reason), "review_reason": reason}

    working_days = _working_day_sources(item) if grounded and context_complete and not missing else []
    refs = deepcopy(old_refs + new_refs + working_days)
    if instruction not in refs:
        refs.append(deepcopy(instruction))
    old_units, new_units = (_units(text) if text else [] for text in (before, after))
    if not grounded or len(old_units) != len(new_units):
        pairs = [(before, after)]
    else:
        pairs = [(a, b) for a, b in zip(old_units, new_units) if a != b]

    changes = []
    for i, (old, new) in enumerate(pairs, 1):
        match = classify_pair(old, new, working_day_evidence=bool(working_days)) if grounded else None
        change_reasons = list(reasons)
        old_quote = old if old_refs else None
        new_quote = new if new_refs else None
        aspects = []
        if match is None:
            meaningful = None
            details = "Chưa xác định được thay đổi nghĩa theo các quy tắc đã hỗ trợ."
            change_reasons.append(details)
        elif match.wording:
            meaningful = False
            details = "Đổi cách diễn đạt thời hạn tương đương trong đoạn đã đối chiếu."
        else:
<<<<<<< Updated upstream
            values = deadline_values(old, new, working_days=_working_day_rule_applies(item))
            if values:
                meaningful = True
                details = f'Thay thời hạn {values[0]} thành {values[1]}; phần còn lại giữ nguyên.'
                aspects = [{'aspect_id': item['amendment_id'] + ':aspect_1', 'field_group': 'TIME_QUANTITY',
                            'old_value': values[0], 'new_value': values[1], 'interpretation': details,
                            'evidence': refs, 'old_quote': old_quote, 'new_quote': new_quote,
                            'needs_review': False, 'review_reason': ''}]
    if meaningful is None:
        reasons.append('Chưa xác định thay đổi nghĩa bằng quy tắc đã hỗ trợ; không coi là không đổi nghĩa.')
    reason = ' '.join(dict.fromkeys(reasons))
    change = {'change_id': item['amendment_id'] + ':change_1', 'is_meaningful_change': meaningful,
              'diff_details': details, 'aspects': aspects, 'evidence': refs,
              'old_quote': old_quote, 'new_quote': new_quote,
              'needs_review': bool(reason), 'review_reason': reason}
    return {'amendment_id': item['amendment_id'], 'changes': [change],
            'needs_review': bool(reason), 'review_reason': reason}
=======
            meaningful = True
            details = " ".join(a.explanation for a in match.aspects)
            if derived:
                details += " Nội dung sau được dựng từ V1 và chỉ dẫn thay cụm từ trong S."
            change_reasons.append(match.review)
            for j, a in enumerate(match.aspects, 1):
                # A reconstructed sentence is never emitted as a quotation.
                replacement_quote = (phrase["new"] if derived and a.after
                                     and normalize(a.after) == normalize(phrase["new"]) else None)
                aspects.append({
                    "aspect_id": f"{aid}:aspect_{j}" if i == 1 else f"{aid}:change_{i}:aspect_{j}",
                    "field_group": a.group, "old_value": a.before, "new_value": a.after,
                    "interpretation": a.explanation, "evidence": refs, "old_quote": old_quote,
                    "new_quote": new_quote or replacement_quote, "needs_review": bool(match.review),
                    "review_reason": match.review,
                })
        reason = _joined(change_reasons)
        changes.append({"change_id": f"{aid}:change_{i}", "is_meaningful_change": meaningful,
                        "diff_details": details, "aspects": aspects, "evidence": refs, "old_quote": old_quote,
                        "new_quote": new_quote, "needs_review": bool(reason), "review_reason": reason})
    reason = _joined(c["review_reason"] for c in changes)
    return {"amendment_id": aid, "changes": changes, "needs_review": bool(reason), "review_reason": reason}
>>>>>>> Stashed changes
