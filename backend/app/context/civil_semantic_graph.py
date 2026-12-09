"""Extract source-bound phrases and link reviewed civil-law provision patterns."""

from collections import defaultdict
from datetime import date, datetime
from functools import cache
import re

# Patterns capture only phrases present in the source. Absent values stay unknown.
ACTORS = (
    r"cơ quan đăng ký|văn phòng đăng ký đất đai|trung tâm đăng ký(?: giao dịch, tài sản)?|"
    r"chấp hành viên|người yêu cầu(?: đăng ký)?|bên nhận (?:bảo đảm|thế chấp|cầm cố)|"
    r"bên (?:bảo đảm|thế chấp|cầm cố)|chủ đầu tư|người thứ ba|người phải thi hành án|"
    r"tổ chức, cá nhân|cá nhân, pháp nhân|chủ sở hữu|người sử dụng đất|"
    r"ủy ban nhân dân(?: cấp (?:tỉnh|huyện|xã))?|hội đồng nhân dân|tòa án(?: nhân dân)?|"
    r"cơ quan thi hành án dân sự|người được thi hành án|người có quyền lợi, nghĩa vụ liên quan"
)
OBJECTS = (
    r"quyền sử dụng đất|tài sản gắn liền với đất(?: hình thành trong tương lai)?|"
    r"hợp đồng (?:bảo đảm|thế chấp)|biện pháp bảo đảm|tài sản (?:bảo đảm|thế chấp|ký quỹ)|"
    r"hồ sơ(?: đăng ký)?|phiếu yêu cầu(?: đăng ký)?|quyền tài sản|"
    r"nghĩa vụ được bảo đảm|tàu bay|tàu biển|động sản|bất động sản"
)
PATTERNS = {
    "actor": rf"(?:{ACTORS})\b",
    "object": rf"(?:{OBJECTS})\b",
    "activity": (
        r"(?:đăng ký (?:thay đổi|thế chấp|biện pháp bảo đảm)|xóa đăng ký|hủy đăng ký|"
        r"nộp hồ sơ|xử lý tài sản bảo đảm|gửi vào tài khoản phong tỏa|"
        r"cập nhật nội dung đăng ký|giao tài sản|cung cấp thông tin|nắm giữ tài sản bảo đảm)\b"
    ),
    "modality": r"(?:không được|phải|được quyền|có quyền|có nghĩa vụ|có trách nhiệm)\b",
    "right_or_duty": (
        r"(?:không được|phải|được quyền|có quyền|có nghĩa vụ|có trách nhiệm)\s+"
        r"(?:(?!\s+trừ\b|,\s*(?:nếu|trừ)\b)[^;.!?\n])+"
    ),
    "condition": r"(?:trong trường hợp|trường hợp|nếu)\s+(?:(?!\s+thì\b|,\s*trừ\b)[^;.!?\n])+",
    "exception": r"(?:trừ trường hợp|ngoại trừ|trừ khi)[^;.!?\n]+",
    "territory": r"(?:trên phạm vi cả nước|trên địa bàn [^,;.!?\n]+|trên lãnh thổ Việt Nam)",
    "temporal_scope": (
        r"(?:kể từ (?:ngày|thời điểm)|từ thời điểm|trong thời hạn|có hiệu lực từ ngày)"
        r"[^,;.!?\n]+"
    ),
}
PATTERNS = {name: re.compile(r"\b" + pattern, re.IGNORECASE) for name, pattern in PATTERNS.items()}
# Roles require a proposition about the event and its consequence in the same source span.
_THIRD_PARTY_EFFECT = r"hiệu lực đối kháng với người thứ ba"
_REGISTRATION_AT_AUTHORITY = (
    r"\bthời điểm đăng ký tại cơ quan có thẩm quyền"
    r"(?: theo quy định của pháp luật(?: liên quan)?)? là thời điểm "
    rf"biện pháp bảo đảm phát sinh {_THIRD_PARTY_EFFECT}\b"
)
_REGISTRATION_MOMENT_END = r"thời điểm đăng ký(?: biện pháp bảo đảm| thế chấp)?(?=\s*(?:[.;]|$))"
ROLE_PATTERNS = {
    "sets_registration_time": re.compile(
        r"\bthời điểm có hiệu lực của (?:việc )?đăng ký(?: thế chấp| biện pháp bảo đảm)? "
        r"đối với quyền sử dụng đất(?:, tài sản gắn liền với đất| và tài sản gắn liền với đất)? "
        r"là thời điểm (?:cơ quan đăng ký|văn phòng đăng ký đất đai) "
        r"(?:ghi(?:, | hoặc ))?(?:ghi|cập nhật) nội dung đăng ký vào (?:Sổ địa chính|Cơ sở dữ liệu)\b",
        re.I,
    ),
    "sets_change_registration_time": re.compile(
        r"\btrường hợp bổ sung tài sản thế chấp là quyền sử dụng đất\b[^.;]{0,160}?"
        r"\bthì thời điểm có hiệu lực của (?:việc )?đăng ký được xác định là thời điểm "
        r"(?:cơ quan đăng ký|văn phòng đăng ký đất đai) ghi nội dung đăng ký thay đổi vào Sổ địa chính\b",
        re.I,
    ),
    "sets_legacy_registration_time": re.compile(
        r"\btrường hợp tài sản bảo đảm là quyền sử dụng đất\b[^.;]{0,150}?"
        r"\bthì thời điểm đăng ký giao dịch bảo đảm là thời điểm cơ quan đăng ký nhận hồ sơ đăng ký hợp lệ\b",
        re.I,
    ),
    "uses_registration_time": re.compile(
        rf"{_REGISTRATION_AT_AUTHORITY}|"
        rf"\bthế chấp (?:tài sản|quyền sử dụng đất) phát sinh {_THIRD_PARTY_EFFECT} "
        rf"kể từ {_REGISTRATION_MOMENT_END}|"
        rf"\btrường hợp được đăng ký thì biện pháp bảo đảm phát sinh {_THIRD_PARTY_EFFECT}"
        rf" kể từ {_REGISTRATION_MOMENT_END}",
        re.I,
    ),
    "uses_escrow_time": re.compile(
        r"\bhiệu lực đối kháng[^.;]{0,95}?tài sản ký quỹ được gửi vào tài khoản phong tỏa\b", re.I),
    "uses_possession_time": re.compile(
        rf"\b{_THIRD_PARTY_EFFECT}[^.;]{{0,100}}?(?:kể từ|từ) thời điểm [^,.;]{{0,80}}?"
        r"\b(?:nắm giữ|chiếm giữ) tài sản\b",
        re.I,
    ),
    "uses_uncertain_registration_time": re.compile(
        rf"\bbiện pháp bảo đảm phát sinh {_THIRD_PARTY_EFFECT} từ khi đăng ký biện pháp bảo đảm "
        r"hoặc bên nhận bảo đảm nắm giữ hoặc chiếm giữ tài sản bảo đảm\b|"
        rf"\b(?:cầm cố bất động sản có|bảo lưu quyền sở hữu phát sinh) {_THIRD_PARTY_EFFECT}"
        r" kể từ thời điểm đăng ký\b",
        re.I,
    ),
    "uses_legacy_registration_time": re.compile(
        r"\bgiao dịch bảo đảm(?: đó)? có giá trị pháp lý đối với người thứ ba,?"
        r" kể từ thời điểm đăng ký\b", re.I),
    "contract_effective": re.compile(
        rf"\bbiện pháp bảo đảm chỉ phát sinh {_THIRD_PARTY_EFFECT} "
        r"trong trường hợp hợp đồng bảo đảm đã có hiệu lực pháp luật\b", re.I),
}
_AUTHORITY_PATTERN = re.compile(_REGISTRATION_AT_AUTHORITY, re.I)
_ROLE_NEGATION = re.compile(r"\b(?:không|chưa)(?:\s+(?:phải(?:\s+là)?|được))?\s+$", re.I)
_INLINE_QUOTE = re.compile(r'“[^”]*(?:”|$)|"[^"]*(?:"|$)')
_MODERN_TARGET_ROLES = (
    "uses_registration_time", "uses_escrow_time", "uses_possession_time",
    "uses_uncertain_registration_time",
)
_TARGET_ROLES_BY_SOURCE = {
    "sets_registration_time": _MODERN_TARGET_ROLES,
    "sets_change_registration_time": _MODERN_TARGET_ROLES,
    "sets_legacy_registration_time": ("uses_legacy_registration_time",),
}
RULE_ID = "LAND_SECURITY_REGISTRATION_TIME"
NEGATED_PREFIX = re.compile(r"\bkhông\s+$", re.I)

# These labels describe explicit wording. The relation rule verifies the roles separately.
SEMANTIC_RULES = {
    "DUTY": ("Quy định nghĩa vụ", r"\b(?:phải|có nghĩa vụ|có trách nhiệm)\b"),
    "RIGHT": ("Quy định quyền", r"\b(?:có quyền|được quyền)\b"),
    "PROHIBITION": ("Quy định cấm", r"\b(?:không được|nghiêm cấm|bị cấm)\b"),
    "CONDITION": ("Điều kiện áp dụng", PATTERNS["condition"].pattern),
    "EXCEPTION": ("Ngoại lệ", PATTERNS["exception"].pattern),
    "DEFINITION": ("Giải thích khái niệm", r"\b(?:được hiểu là|được định nghĩa là|được gọi là)\b"),
    "PROCEDURE": ("Đề cập trình tự, thủ tục", r"\b(?:trình tự|thủ tục)\b"),
    "TEMPORAL_SCOPE": ("Mốc hoặc thời hạn áp dụng", PATTERNS["temporal_scope"].pattern),
    "TERRITORIAL_SCOPE": ("Phạm vi địa bàn", PATTERNS["territory"].pattern),
}
ROLE_LABELS = {
    "sets_registration_time": "Xác định mốc đăng ký",
    "sets_change_registration_time": "Xác định mốc đăng ký thay đổi tài sản thế chấp",
    "sets_legacy_registration_time": "Xác định mốc đăng ký giao dịch bảo đảm theo bản chụp cũ",
    "uses_registration_time": "Sử dụng mốc đăng ký",
    "uses_escrow_time": "Sử dụng mốc gửi tài sản ký quỹ",
    "uses_possession_time": "Sử dụng mốc nắm giữ hoặc chiếm giữ tài sản",
    "uses_uncertain_registration_time": "Có mốc đăng ký, cần làm rõ phạm vi",
    "uses_legacy_registration_time": "Sử dụng mốc đăng ký giao dịch bảo đảm theo bản chụp cũ",
    "contract_effective": "Điều kiện hiệu lực hợp đồng bảo đảm",
}


def classify_provision(text, offset=0):
    labels = []
    for code, (label, pattern) in SEMANTIC_RULES.items():
        for match in re.finditer(pattern, text, re.I):
            if code in {"DUTY", "RIGHT", "DEFINITION"} and NEGATED_PREFIX.search(text, 0, match.start()):
                continue
            if code == "CONDITION" and re.search(r"\btrừ\s+$", text[:match.start()], re.I):
                continue
            labels.append(dict(code=code, label=label, **_span(match, offset)))
            break
    return labels


def _span(match, offset=0):
    if not match:
        return {"value": None, "status": "NOT_FOUND"}
    return {"value": match.group(), "start": offset + match.start(), "end": offset + match.end(),
            "status": "FOUND"}


def extract_block(text, offset=0):
    attrs = {}
    for name, pattern in PATTERNS.items():
        match = pattern.search(text)
        if name in {"modality", "right_or_duty"}:
            while match and NEGATED_PREFIX.search(text, 0, match.start()):
                match = pattern.search(text, match.start() + 1)
        attrs[name] = _span(match, offset)
    exception = attrs["exception"]
    condition = attrs["condition"]
    if exception["value"] and condition.get("start", -1) >= exception["start"]:
        attrs["condition"] = _span(None)
    return attrs


def _find_registration_role(text):
    quoted = [(span.start(), span.end()) for span in _INLINE_QUOTE.finditer(text)]
    for role, pattern in ROLE_PATTERNS.items():
        for match in pattern.finditer(text):
            if _ROLE_NEGATION.search(text, 0, match.start()):
                continue
            if any(match.start() < end and start < match.end() for start, end in quoted):
                continue
            return role, match
    return None


def extract_attributes(tree, document_id, number=None):
    """Use the parser's source spans and skip headings, quotes, and unsupported blocks."""
    blocks = {block["source_ref"]: block for block in tree["source_blocks"]}

    def walk(node, article=None, clause=None, point=None):
        if node["kind"] == "QUOTATION":
            return
        if node["kind"] == "ARTICLE":
            article = node["label"]
        elif node["kind"] == "CLAUSE":
            clause = node["label"]
        elif node["kind"] == "POINT":
            point = node["label"]
        for i, segment in enumerate(node["segments"]):
            if i == 0 and node["kind"] == "ARTICLE" and node.get("heading"):
                continue
            block = blocks[segment["source_ref"]]
            if block["kind"] != "PARAGRAPH":
                continue
            start, end = segment["start"], segment["end"]
            quote = block["text"][start:end]
            attrs = extract_block(quote, start)
            labels = classify_provision(quote, start)
            if number and (found := _find_registration_role(quote)):
                role, match = found
                span = _span(match, start)
                attrs["semantic_role"] = {**span, "code": role}
                labels.append(dict(code=role, label=ROLE_LABELS[role], **span))
            if labels or any(value["status"] == "FOUND" for value in attrs.values()):
                yield {
                    "id": f"{document_id}:{segment['source_ref']}:{start}:{end}",
                    "document_id": document_id, "article": article, "clause": clause, "point": point,
                    "source_ref": segment["source_ref"], "start": start, "end": end,
                    "quote": quote, "values": attrs, "semantic_labels": labels,
                }
        for child in node["children"]:
            yield from walk(child, article, clause, point)

    for article in tree["articles"]:
        yield from walk(article)


def _status_for_rule(source_role, target_role, source, target, conditions):
    if source_role == "sets_legacy_registration_time":
        return ("NEEDS_REVIEW", "Hai quy định dùng thuật ngữ giao dịch bảo đảm. Cần xác minh "
                "phiên bản và thời gian áp dụng của hai bản chụp trước khi xác nhận.")
    if target_role == "uses_escrow_time":
        return ("REJECTED", "Khoản về ký quỹ dùng mốc gửi tài sản vào tài khoản phong tỏa, "
                "khác mốc đăng ký quyền sử dụng đất.")
    if target_role == "uses_possession_time":
        return ("REJECTED", "Quy định đích dùng mốc nắm giữ hoặc chiếm giữ tài sản.")
    if source_role == "sets_change_registration_time":
        return ("NEEDS_REVIEW", "Nguồn chỉ đặt mốc khi bổ sung tài sản thế chấp. Cần đối chiếu "
                "loại đăng ký, phạm vi và phiên bản áp dụng ở đích.")
    if target_role == "uses_uncertain_registration_time":
        return ("NEEDS_REVIEW", "Quy định đích có thêm sự kiện, loại biện pháp hoặc điều kiện. "
                "Cần làm rõ phạm vi áp dụng đối với quyền sử dụng đất.")
    for endpoint in (source, target):
        exception = endpoint["values"].get("exception") or {}
        trigger = endpoint["values"]["semantic_role"]
        if (exception.get("status") == "FOUND"
                and exception["start"] < trigger["end"] and trigger["start"] < exception["end"]):
            return ("NEEDS_REVIEW", "Mốc xuất hiện trong ngoại lệ. Cần xác định quy định mà ngoại lệ giới hạn.")
    if any(ROLE_PATTERNS[role].search(target["quote"]) for role in ("uses_escrow_time", "uses_possession_time")):
        return ("NEEDS_REVIEW", "Đoạn đích nêu nhiều sự kiện. Cần xác định nhánh dùng mốc đăng ký.")
    if target["point"] is not None:
        return ("NEEDS_REVIEW", "Quy định đích nằm ở cấp Điểm. Cần đối chiếu phạm vi từ Khoản hoặc Điều cha.")
    if _AUTHORITY_PATTERN.fullmatch(target["values"]["semantic_role"]["value"]) and not conditions:
        return ("NEEDS_REVIEW", "Thiếu căn cứ về hiệu lực hợp đồng bảo đảm trong cùng Điều với quy định đích.")
    return ("SUPPORTED", "Nguồn xác định thời điểm ghi nhận đăng ký đối với quyền sử dụng đất. "
            "Đích dùng thời điểm đăng ký để xác định hiệu lực đối kháng trong phần phạm vi giao nhau.")


def _reported_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        try:
            return datetime.strptime(value, "%d/%m/%Y").date()
        except ValueError:
            return None


def _incompatible_periods(source_period, target_period):
    source_start, source_end = source_period
    target_start, target_end = target_period
    return bool((source_end and target_start and source_end < target_start)
                or (target_end and source_start and target_end < source_start))


def relate(documents):
    """Match explicitly grounded provisions, using the pilot's direction and output format."""
    roles = defaultdict(list)
    document_versions = defaultdict(set)
    documents_by_snapshot = {}
    for document in documents:
        key = document.get("document_id"), document.get("version_sha256")
        document_versions[document["number"]].add(key)
        documents_by_snapshot[key] = document
        for row in document["attributes"]:
            role = row["values"].get("semantic_role")
            if role:
                endpoint = {**row, "number": document["number"],
                            "version_sha256": document["version_sha256"], "path": document["path"],
                            "source_url": document.get("source_url"),
                            "identity_review": document.get("identity_review")}
                roles[role["code"]].append(endpoint)

    def identity_supported(endpoint):
        return (endpoint["document_id"].startswith("dataset:") and endpoint["number"]
                and endpoint["version_sha256"] and not endpoint["identity_review"]
                and len(document_versions[endpoint["number"]]) == 1)

    def article_key(endpoint):
        return endpoint["document_id"], endpoint["version_sha256"], endpoint["article"]

    def ambiguous_article(document):
        return "DUPLICATE_ARTICLE" in document.get("parser_warnings", [])

    @cache
    def reported_period(snapshot):
        document = documents_by_snapshot[snapshot]
        return (_reported_date(document.get("catalog_effective_from")),
                _reported_date(document.get("catalog_effective_to")))

    conditions_by_article = defaultdict(list)
    for condition in roles["contract_effective"]:
        conditions_by_article[article_key(condition)].append(condition)

    @cache
    def targets_by_group(group):
        return [(role, target) for role in group for target in roles[role]]

    decisions = []
    for source_role, target_roles in _TARGET_ROLES_BY_SOURCE.items():
        sources = roles[source_role]
        if not sources or not (targets := targets_by_group(target_roles)):
            continue
        scope = {"asset": "quyền sử dụng đất", "event": "đăng ký biện pháp bảo đảm"}
        if source_role == "sets_legacy_registration_time":
            scope["event"] = "đăng ký giao dịch bảo đảm"
        elif source_role == "sets_change_registration_time":
            scope["event"] = "đăng ký thay đổi do bổ sung tài sản thế chấp"
        for source in sources:
            source_snapshot = article_key(source)[:2]
            source_valid = identity_supported(source)
            source_ambiguous = ambiguous_article(documents_by_snapshot[source_snapshot])
            for target_role, target in targets:
                if source["document_id"] == target["document_id"]:
                    continue
                target_article = article_key(target)
                target_snapshot = target_article[:2]
                target_ambiguous = ambiguous_article(documents_by_snapshot[target_snapshot])
                conditions = [] if target_ambiguous else conditions_by_article.get(target_article, [])
                if not (source_valid and identity_supported(target)):
                    status, reason = "NEEDS_REVIEW", "Chưa xác minh định danh hoặc bản chụp ở hai đầu cạnh."
                elif source_ambiguous or target_ambiguous:
                    status, reason = "NEEDS_REVIEW", "Có nhãn Điều trùng trong bản chụp. Cần kiểm tra lại vị trí quy định."
                elif _incompatible_periods(reported_period(source_snapshot), reported_period(target_snapshot)):
                    status, reason = "NEEDS_REVIEW", "Các khoảng thời gian trong danh mục không giao nhau."
                else:
                    status, reason = _status_for_rule(source_role, target_role, source, target, conditions)
                decisions.append({
                    "id": f"{RULE_ID}:{source['id']}:{target['id']}",
                    "type": "SEMANTIC", "relation": "REGISTRATION_TIME_APPLIES", "rule_id": RULE_ID,
                    "direction": "SOURCE_SETS_EVENT_USED_BY_TARGET", "status": status, "reason": reason,
                    "source_id": source["document_id"], "target_id": target["document_id"],
                    "source": source, "target": target, "scope": scope,
                    "context_evidence": conditions, "impact_status": "NOT_ASSESSED",
                })
    return decisions


def verify_change(edge, change):
    """Check only the supplied amendment instruction against this edge's source."""
    if edge["status"] != "SUPPORTED" or edge["source"]["document_id"] != change["target_id"]:
        return {"status": "NEEDS_REVIEW", "reason": "Chưa xác minh được liên kết với đích sửa."}
    if (change.get("kind") == "RENAME_ONLY" and change["evidence"].get("quote")
            and change.get("article") and edge["source"].get("article")):
        if str(change["article"]) != edge["source"]["article"]:
            return {
                "status": "NO_IMPACT_SHOWN",
                "reason": "Chỉ dẫn đổi tên cơ quan tại Điều khác chưa cho thấy thay đổi mốc đăng ký của cạnh.",
                "change": change, "edge_id": edge.get("id"),
            }
    return {"status": "NEEDS_REVIEW", "reason": "Cần đối chiếu trước/sau trong phạm vi cạnh.",
            "change": change, "edge_id": edge.get("id")}
