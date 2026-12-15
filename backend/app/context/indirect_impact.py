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
    """Read 'Điều 6 / khoản 1 / điểm a' into the levels the instruction states."""
    parsed = {"article": None, "clause": None, "point": None}
    for part in (locator or "").split("/"):
        part = part.strip()
        for field, label in _LEVELS:
            match = re.fullmatch(label + r"\s+(\S+)", part)
            if match:
                parsed[field] = match.group(1)
    return parsed


def _review_codes(report):
    codes = {}
    for issue in report.get("warnings", []) + report.get("errors", []):
        if issue.get("amendment_id") and issue.get("code"):
            codes.setdefault(issue["amendment_id"], []).append(issue["code"])
    return codes


def _change(result, codes, document_id, version_sha256):
    item = result["amendment"]
    return {
        "target_id": document_id,
        "target_version_sha256": version_sha256,
        "amendment_id": item["amendment_id"],
        "operation": item["operation"],
        "applicability": item["applicability"],
        "review_codes": codes.get(item["amendment_id"], []),
        "before_text": item["before_text"],
        "after_text": item["after_text"],
        "text_diff": result["text_diff"],
        "evidence": item["instruction"],
        **parse_locator(item["target_locator"]),
    }


def _bound_edges(edges, binding):
    """Keep edges whose source provision sits in the exact V1 snapshot in use."""
    digest = (binding or {}).get("content_sha256")
    if not digest:
        return []
    return [edge for edge in edges
            if (edge.get("source") or {}).get("version_sha256") == digest]


def analyse(targets, edges):
    """Return (impacts, status, warnings) for the S-level report."""
    impacts, checked_targets = [], 0
    for target in targets:
        report = target.get("report")
        if not report:
            continue
        bound = _bound_edges(edges, (target.get("source_bindings") or {}).get("v1"))
        if not bound:
            continue
        checked_targets += 1
        codes = _review_codes(report)
        for result in report["results"]:
            item = result["amendment"]
            if item["applicability"] == "OTHER_DOCUMENT":
                continue
            for edge in bound:
                change = _change(result, codes, edge["source"]["document_id"],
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
