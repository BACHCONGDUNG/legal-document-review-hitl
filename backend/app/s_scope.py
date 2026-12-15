"""Decide the civil-law scope of S for each target it amends, with catalog evidence.

The corpus of this demo is civil law only. Scope is read per target, not per
document: an S whose title covers several fields may still amend one civil-law
document, and that target has to be analysed while the others are named with a
reason. The check never claims a document is outside the field, because the
catalog is not complete; what it cannot confirm stays "cần rà soát".
"""

SCOPE_LIMITS = (
    "Căn cứ phạm vi chỉ dựa trên danh mục kho dân sự đang dùng; danh mục chưa đủ "
    "nên một đích không có trong danh mục cũng không bị kết luận là ngoài luật dân sự.",
)


def _catalog_view(number, entry):
    return {
        "document_number": number,
        "catalog_id": getattr(entry, "id", None),
        "title": getattr(entry, "title", "") or "",
        "field_label": getattr(entry, "field_label", "") or "",
        "sector": getattr(entry, "sector", "") or "",
        "issuing_body": getattr(entry, "issuing_body", "") or "",
        "date": getattr(entry, "date", "") or "",
    }


def _instruction_refs(instructions):
    return [ref for instruction in instructions or [] for ref in instruction.get("source_refs", [])]


def _target_scope(number, matches, instructions):
    """Metadata first, then the target the instructions actually name."""
    row = {"document_number": number, "instruction_refs": _instruction_refs(instructions),
           "instruction_quote": (instructions or [{}])[0].get("quote", "")}
    if matches:
        entry = matches[0]
        field = entry.field_label or ""
        named = f" Lĩnh vực theo danh mục: {field}." if field and field != "Chưa phân loại" else ""
        return {**row, "status": "IN_SCOPE",
                "reason": f"{number} có trong danh mục kho dân sự.{named}",
                "catalog": _catalog_view(number, entry)}
    return {**row, "status": "NEEDS_REVIEW",
            "reason": (f"{number} chưa có trong danh mục kho dân sự, nên chưa xác nhận đích này "
                       "thuộc phạm vi dân sự. Có thể nộp bản V1 của đích để đối chiếu."),
            "catalog": None}


def check_scope(amendment_number, lookup, entries):
    """Return the scope decision of the S report, target by target."""
    by_number = {}
    for entry in entries:
        by_number.setdefault(entry.number, []).append(entry)

    targets = [_target_scope(target["document_number"],
                             by_number.get(target["document_number"]),
                             target.get("instructions"))
               for target in lookup["targets"]]
    unresolved = [{
        "mentioned_numbers": item.get("mentioned_numbers", []),
        "instruction_refs": _instruction_refs([item["instruction"]]),
        "instruction_quote": item["instruction"].get("quote", ""),
        "status": "NEEDS_REVIEW",
        "reason": "Chưa xác định được văn bản đích của chỉ dẫn nên chưa xét được phạm vi.",
    } for item in lookup["unresolved"]]

    in_scope = [row for row in targets if row["status"] == "IN_SCOPE"]
    pending = [row for row in targets if row["status"] != "IN_SCOPE"]
    amendment_in_catalog = bool(amendment_number and by_number.get(amendment_number))

    if in_scope:
        status = "IN_SCOPE"
        reason = (f"{len(in_scope)}/{len(targets)} đích có căn cứ trong kho dân sự: "
                  + ", ".join(row["document_number"] for row in in_scope) + ".")
        if pending:
            reason += (" Các đích còn lại cần rà soát: "
                       + ", ".join(row["document_number"] for row in pending) + ".")
    elif amendment_in_catalog:
        status = "IN_SCOPE"
        reason = (f"Chính S ({amendment_number}) có trong danh mục kho dân sự, "
                  "nhưng chưa đích nào của S có trong danh mục.")
    else:
        status = "NEEDS_REVIEW"
        named = sorted({row["document_number"] for row in pending}
                       | {number for row in unresolved for number in row["mentioned_numbers"]})
        reason = (f"Các văn bản S nhắc tới ({', '.join(named)}) đều chưa có trong danh mục "
                  "kho dân sự, nên chưa xác nhận được S thuộc phạm vi luật dân sự."
                  if named else
                  "Chưa đọc được số hiệu văn bản nào từ S để đối chiếu với danh mục kho dân sự.")
    return {
        "status": status, "reason": reason,
        "amendment_number": amendment_number,
        "amendment_in_catalog": amendment_in_catalog,
        "targets": targets, "unresolved": unresolved,
        "targets_in_scope": len(in_scope), "targets_needing_review": len(pending),
        "limits": list(SCOPE_LIMITS),
    }


def scope_warnings(scope):
    if not scope:
        return []
    if scope["status"] != "IN_SCOPE":
        return [("S_SCOPE_NEEDS_REVIEW", scope["reason"])]
    if scope["targets_needing_review"] or scope["unresolved"]:
        return [("S_SCOPE_PARTIAL", scope["reason"])]
    return []
