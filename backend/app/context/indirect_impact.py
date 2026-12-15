"""Link the direct Text Diff of each target to the semantic edges of the corpus.

The S report only states what the rule data can support: every edge grounded on a
provision of the V1 snapshot in use is checked against the instructions that touch
that provision. Nothing here is a legal conclusion; it marks provisions of B that a
reviewer has to look at, with the evidence that led there.
"""
import re

from .civil_semantic_graph import verify_change

ANALYSIS_LIMITS = (
    "Chỉ xét các cạnh ngữ nghĩa đã được xác lập trong kho dân sự; "
    "chưa phủ hết các văn bản có liên quan.",
    "Lan truyền dừng ở một chặng S → V → B.",
)

_LEVELS = (("article", r"Điều"), ("clause", r"khoản"), ("point", r"điểm"))


def parse_locator(locator):
    """Read 'Điều 6 / khoản 1 / điểm a' into the levels the instruction states.

    A part the rule cannot read, such as 'các điểm b và c' or 'khoản 1 (sau
    Điều 6)', is not silently dropped: it is listed in ``unreadable`` so the
    caller keeps the scope open instead of treating the instruction as one that
    stops at the clause.
    """
    parsed = {"article": None, "clause": None, "point": None, "unreadable": []}
    # The linker appends source detail after '·' (block và khoảng ký tự); the
    # unit itself is what comes before it.
    for part in (locator or "").split("·")[0].split("/"):
        part = part.strip()
        if not part:
            continue
        for field, label in _LEVELS:
            match = re.fullmatch(label + r"\s+(\S+)", part)
            if match:
                parsed[field] = match.group(1)
                break
        else:
            parsed["unreadable"].append(part)
    return parsed


def _review_codes(report):
    codes = {}
    for issue in report.get("warnings", []) + report.get("errors", []):
        if issue.get("amendment_id") and issue.get("code"):
            codes.setdefault(issue["amendment_id"], []).append(issue["code"])
    return codes


def _change(result, codes, document_id, version_sha256):
    item = result["amendment"]
    locator = parse_locator(item["target_locator"])
    review_codes = list(codes.get(item["amendment_id"], []))
    if locator.pop("unreadable"):
        # Part of the locator was not read, so the scope of the instruction is open.
        review_codes.append("UNSUPPORTED_LOCATOR")
    return {
        "target_id": document_id,
        "target_version_sha256": version_sha256,
        "amendment_id": item["amendment_id"],
        "operation": item["operation"],
        "applicability": item["applicability"],
        "review_codes": review_codes,
        "before_text": item["before_text"],
        "after_text": item["after_text"],
        "text_diff": result["text_diff"],
        "evidence": item["instruction"],
        **locator,
    }


def _bound_edges(edges, binding, number):
    """Split edges touching the V1 snapshot in use into usable and conflicting.

    The edge is undirected, so either endpoint may be the amended provision. A
    snapshot digest alone is not identity: if that endpoint belongs to a document
    with another number, the two facts disagree and the edge is kept for review
    rather than used as a basis for an impact.
    """
    digest = (binding or {}).get("content_sha256")
    if not digest:
        return [], []
    usable, conflicting = [], []
    for edge in edges:
        for side in ("source", "target"):
            endpoint = edge.get(side) or {}
            if endpoint.get("version_sha256") != digest:
                continue
            edge_number = endpoint.get("number")
            if number and edge_number and edge_number != number:
                conflicting.append((edge, endpoint))
            else:
                usable.append((edge, endpoint))
            break
    return usable, conflicting


def analyse(targets, edges):
    """Return (impacts, status, warnings) for the S-level report."""
    impacts, checked_targets = [], 0
    for target in targets:
        report = target.get("report")
        if not report:
            continue
        bound, conflicting = _bound_edges(
            edges, (target.get("source_bindings") or {}).get("v1"), target.get("target_id"))
        if not bound and not conflicting:
            continue
        checked_targets += 1
        for edge, endpoint in conflicting:
            impacts.append({
                "target_id": target["target_id"], "amendment_id": None,
                "target_locator": None, "instruction": None,
                "status": "NEEDS_REVIEW",
                "reason": (f"Bản chụp V1 trùng hash với quy định của {endpoint.get('number')} "
                           f"nhưng số hiệu đích là {target['target_id']}; "
                           "chưa xác minh được danh tính nên không xét cạnh này."),
                "edge_id": edge.get("id"), "rule_id": edge.get("rule_id"),
                "scope": edge.get("scope"), "amended_provision": None,
                "related_provision": None, "limits": list(ANALYSIS_LIMITS),
            })
        codes = _review_codes(report)
        for result in report["results"]:
            item = result["amendment"]
            if item["applicability"] == "OTHER_DOCUMENT":
                continue
            for edge, endpoint in bound:
                change = _change(result, codes, endpoint["document_id"],
                                 target.get("source_bindings", {}).get("v1", {}).get("content_sha256"))
                verified = verify_change(edge, change)
                verified.pop("change", None)
                impacts.append({
                    "target_id": target["target_id"],
                    "amendment_id": item["amendment_id"],
                    "target_locator": item["target_locator"],
                    "instruction": item["instruction"],
                    **verified,
                })
    if not edges:
        return None, "NOT_RUN", [("INDIRECT_ANALYSIS_NOT_RUN",
                                  "Chưa nạp dữ liệu quan hệ ngữ nghĩa nên chưa phân tích tác động gián tiếp.")]
    if not checked_targets:
        # No provision of the V1 snapshot in use carries a rule edge, so nothing was checked.
        return None, "NOT_RUN", [
            ("INDIRECT_ANALYSIS_NOT_RUN", "Chưa phân tích tác động gián tiếp."),
            ("INDIRECT_NO_EDGE_FOR_TARGET", "Chưa có cạnh ngữ nghĩa nào gắn với bản V1 đang dùng."),
        ]
    return impacts, "PARTIAL", [("INDIRECT_ANALYSIS_SCOPE_LIMITED", ANALYSIS_LIMITS[0])]


def summary(impacts):
    counts = {}
    for impact in impacts:
        counts[impact["status"]] = counts.get(impact["status"], 0) + 1
    return {"checked": len(impacts), "by_status": counts, "limits": list(ANALYSIS_LIMITS)}
