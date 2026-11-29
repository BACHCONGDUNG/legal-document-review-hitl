"""Source-local pilot rules from the HCI annotation guide."""
from dataclasses import dataclass
from datetime import date
import re
import unicodedata


@dataclass(frozen=True)
class Aspect:
    group: str
    before: str | None
    after: str | None
    explanation: str


@dataclass(frozen=True)
class RuleMatch:
    aspects: tuple[Aspect, ...] = ()
    wording: bool = False
    severity: str | None = None
    review: str = ""


_WORDING = re.compile(r"\b(?:chậm nhất vào ngày|không muộn hơn ngày)(?=\s+\d)", re.I)
_DEADLINE = re.compile(
    r"\b(?:trong thời hạn (?P<relative>[1-9]\d*) ngày(?: làm việc)?\b|"
    r"ngày (?P<monthly>[1-9]|[12]\d|3[01]) của tháng tiếp theo\b)"
)
_SHORT_DEADLINE = re.compile(r"\btrong (?:thời hạn )?(?P<days>[1-9]\d*) ngày\b")
_THRESHOLD = re.compile(r"\bquá (?P<minutes>[1-9]\d*) phút\b")
_REPORT_ACTORS = re.compile(r"^(?:\d+\.\s+)?(?P<actor>đơn vị [\w ]+?) phải báo cáo\b")
_PORTAL = re.compile(r"\bqua cổng điện tử (?P<name>[\w-]+)\b")
_REFERENCE = re.compile(r"\b(?:theo|quy định tại|dẫn chiếu đến) (?P<table>bảng [\w-]+)\b")
_EFFECT = re.compile(r"\bcó hiệu lực từ ngày (?P<date>\d{2}/\d{2}/\d{4})\b")
_DEFINITION = re.compile(r"\bbao gồm (?P<items>[^.!?;]+)")
_EXCEPTION = re.compile(
    r"(?:, trừ trường hợp |[.;] không áp dụng việc chuyển hạn nếu )(?P<condition>[^.;!?]+)[.!?]?"
)
_CORE_DUTY = re.compile(r"(?P<actor>(?:\d+\.\s+)?đơn vị [\w ]+?) phải báo cáo mọi sự cố[.]?")
_REMOVED_DUTY = re.compile(
    r"(?P<actor>(?:\d+\.\s+)?đơn vị [\w ]+?) không phải báo cáo bất kỳ sự cố nào[.]?"
)
_ANY_DUTY = re.compile(r"(?P<actor>(?:\d+\.\s+)?đơn vị [\w ]+?) (?P<mode>không phải|phải) báo cáo (?P<scope>[^.;!?]+)[.]?")


def normalize(text):
    return unicodedata.normalize("NFC", text).strip().casefold()


def _one(pattern, text):
    matches = tuple(pattern.finditer(text))
    return matches[0] if len(matches) == 1 else None


def _mask(text, match, field):
    return text[:match.start(field)] + "\0" + text[match.end(field):]


def _replacement(pattern, field, old, new):
    a, b = _one(pattern, old), _one(pattern, new)
    if a and b and a[field] != b[field] and _mask(old, a, field) == _mask(new, b, field):
        # The match strings carry the unchanged unit/qualifier as well.
        return a, b
    return None


def classify_pair(before, after, *, working_day_evidence=False):
    """Recognize a change only when the rest of the supported construction matches."""
    old, new = normalize(before), normalize(after)
    if old == new or any(mark in old + new for mark in ('“', '”', '"')):
        return None
    literal_before, literal_after = (unicodedata.normalize("NFC", text).strip() for text in (before, after))
    if _WORDING.sub("chậm nhất vào ngày", literal_before) == _WORDING.sub("chậm nhất vào ngày", literal_after):
        return RuleMatch(wording=True)

    for pattern, field, implicit_days in (
        (_DEADLINE, "relative", False),
        (_DEADLINE, "monthly", False),
        (_SHORT_DEADLINE, "days", True),
    ):
        if implicit_days and not working_day_evidence:
            continue
        a, b = _one(pattern, old), _one(pattern, new)
        if not a or not b or not a[field] or not b[field] or a[field] == b[field]:
            continue
        if _mask(old, a, field) != _mask(new, b, field):
            continue
        use_rule = working_day_evidence and field != "monthly"
        old_value, new_value = (
            (f"{a[field]} ngày làm việc", f"{b[field]} ngày làm việc") if use_rule
            else (a.group(), b.group())
        )
        return RuleMatch(
            (Aspect("TIME_QUANTITY", old_value, new_value,
                    f"Thời hạn thực hiện đổi từ {old_value} sang {new_value}."),),
            severity="HIGH" if int(b[field]) < int(a[field]) and not use_rule else None,
        )

    actors = _replacement(_REPORT_ACTORS, "actor", old, new)
    threshold = _replacement(_THRESHOLD, "minutes", old, new)
    if not actors and not threshold:
        a, b = _REPORT_ACTORS.match(old), _REPORT_ACTORS.match(new)
        if a and b and a["actor"] != b["actor"]:
            threshold = _replacement(_THRESHOLD, "minutes", _mask(old, a, "actor"), _mask(new, b, "actor"))
            if threshold:
                actors = a, b
    if actors or threshold:
        aspects = []
        if actors:
            a, b = actors
            aspects.append(Aspect("SUBJECT_OBJECT", a["actor"], b["actor"],
                                  f"Chủ thể phải báo cáo đổi từ {a['actor']} sang {b['actor']}."))
        if threshold:
            a, b = threshold
            aspects.append(Aspect("TIME_QUANTITY", a.group(), b.group(),
                                  f"Ngưỡng kích hoạt nghĩa vụ đổi từ {a.group()} sang {b.group()}."))
        broadened = actors and actors[1]["actor"].startswith(actors[0]["actor"] + " và ")
        lowered = (threshold and _REPORT_ACTORS.match(old) and _REPORT_ACTORS.match(new)
                   and re.search(r"\b(?:khi|nếu)\b", old)
                   and int(threshold[1]["minutes"]) < int(threshold[0]["minutes"]))
        return RuleMatch(tuple(aspects), severity="HIGH" if broadened or lowered else None)

    if "được chuyển hạn" in old and (exception := _EXCEPTION.search(new)):
        if new[:exception.start()].rstrip(".") == old.rstrip("."):
            return RuleMatch((Aspect("CONDITIONS_EXCEPTIONS", None, exception["condition"],
                                     f"Thêm ngoại lệ thu hẹp quyền chuyển hạn khi {exception['condition']}."),),
                             severity="HIGH")

    a, b = _CORE_DUTY.fullmatch(old), _REMOVED_DUTY.fullmatch(new)
    if a and b and a["actor"] == b["actor"]:
        return RuleMatch((Aspect("RIGHTS_DUTIES_ACTIONS", "phải báo cáo mọi sự cố",
                                 "không phải báo cáo bất kỳ sự cố nào",
                                 "Câu thay thế bỏ nghĩa vụ báo cáo toàn bộ sự cố của chủ thể này."),),
                         severity="CRITICAL")
    a, b = _ANY_DUTY.fullmatch(old), _ANY_DUTY.fullmatch(new)
    if a and b and a["actor"] == b["actor"] and a["mode"] != b["mode"]:
        return RuleMatch((Aspect("RIGHTS_DUTIES_ACTIONS", f"{a['mode']} báo cáo {a['scope']}",
                                 f"{b['mode']} báo cáo {b['scope']}",
                                 "Thay đổi nội dung nghĩa vụ báo cáo; cần kiểm tra phạm vi còn áp dụng."),))

    for pattern, field, group, label, level in (
        (_PORTAL, "name", "PROCEDURE_AUTHORITY", "Đổi kênh nộp qua cổng điện tử", "MEDIUM"),
        (_REFERENCE, "table", "DEFINITIONS_REFERENCES", "Đổi bảng được dẫn chiếu", None),
        (_EFFECT, "date", "SCOPE_EFFECT_TRANSITION", "Đổi ngày hiệu lực được nêu", None),
        (_DEFINITION, "items", "DEFINITIONS_REFERENCES", "Đổi nội dung liệt kê trong định nghĩa", None),
    ):
        if pattern is _DEFINITION and not re.search(r"\b(?:được hiểu là|định nghĩa|hoạt động kiểm tra)\b", old):
            continue
        pair = _replacement(pattern, field, old, new)
        if not pair:
            continue
        a, b = pair
        if pattern is _EFFECT:
            try:
                for m in pair:
                    day, month, year = map(int, m[field].split("/"))
                    date(year, month, day)
            except ValueError:
                continue
        # Use the supplied spelling of case-sensitive identifiers from the quotes.
        values = (a[field], b[field])
        if pattern in (_REFERENCE, _PORTAL):
            quotes = (_one(re.compile(pattern.pattern, re.I), before),
                      _one(re.compile(pattern.pattern, re.I), after))
            if all(quotes):
                values = tuple(m[field] for m in quotes)
        review = f"Cần đối chiếu nội dung {values[0]} và {values[1]} để xác định tác động." if pattern is _REFERENCE else ""
        return RuleMatch((Aspect(group, *values, f"{label} từ {values[0]} sang {values[1]}."),),
                         severity=level, review=review)
    return None
