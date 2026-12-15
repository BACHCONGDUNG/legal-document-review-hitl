"""Say whether an uploaded S belongs to the civil-law corpus, with catalog evidence.

The corpus of this demo is civil law only, so a conclusion about a document from
another field would be outside what the system can support. The check never
claims a document is outside the field: the catalog is not complete, so the
honest outcome when nothing matches is "cần rà soát", not "ngoài phạm vi".
"""

SCOPE_LIMITS = (
    "Căn cứ phạm vi chỉ dựa trên danh mục kho dân sự đang dùng; danh mục chưa đủ "
    "nên không có văn bản nào khớp cũng không kết luận S nằm ngoài luật dân sự.",
)


def _entry_view(kind, number, entry):
    return {
        "kind": kind, "document_number": number,
        "catalog_id": getattr(entry, "id", None),
        "title": getattr(entry, "title", "") or "",
        "issuing_body": getattr(entry, "issuing_body", "") or "",
        "date": getattr(entry, "date", "") or "",
    }


def check_scope(amendment_number, lookup, entries):
    """Return the scope decision for the S report."""
    by_number = {}
    for entry in entries:
        by_number.setdefault(entry.number, []).append(entry)

    evidence, outside = [], []
    if amendment_number and by_number.get(amendment_number):
        evidence.append(_entry_view("S_IN_CATALOG", amendment_number,
                                    by_number[amendment_number][0]))
    for target in lookup["targets"]:
        number = target["document_number"]
        matches = by_number.get(number)
        if matches:
            evidence.append(_entry_view("TARGET_IN_CATALOG", number, matches[0]))
        else:
            outside.append(number)
    mentioned = [number for item in lookup["unresolved"]
                 for number in item.get("mentioned_numbers", [])]

    if evidence:
        names = ", ".join(sorted({row["document_number"] for row in evidence}))
        reason = f"Có văn bản trong kho dân sự để đối chiếu: {names}."
        status = "IN_SCOPE"
    else:
        status = "NEEDS_REVIEW"
        named = sorted(set(outside) | set(mentioned))
        reason = (f"Các văn bản S nhắc tới ({', '.join(named)}) đều chưa có trong danh mục "
                  "kho dân sự, nên chưa xác nhận được S thuộc phạm vi luật dân sự."
                  if named else
                  "Chưa đọc được số hiệu văn bản nào từ S để đối chiếu với danh mục kho dân sự.")
    return {
        "status": status, "reason": reason,
        "amendment_number": amendment_number,
        "evidence": evidence,
        "numbers_outside_catalog": sorted(set(outside)),
        "unresolved_numbers": sorted(set(mentioned)),
        "limits": list(SCOPE_LIMITS),
    }
