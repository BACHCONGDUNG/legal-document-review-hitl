"""Conservative source-span extraction for legacy numbered civil documents.

This module does not invent article/clause identifiers or assign semantic roles.
"""
import re
from .civil_semantic_graph import extract_block, classify_provision

NUMBER = re.compile(r"^\s*(\d+)\.\s+\S")
SECTION = re.compile(r"^\s*([IVXLCDM]+)[.\-/]\s+\S")
STOP = re.compile(r"^\s*(?:Nơi nhận\s*:|PHỤ LỤC|TM\.|KT\.|TL\.|TUQ\.|CHỦ TỊCH|BỘ TRƯỞNG|THỦ TƯỚNG|ĐÃ KÝ|\(Đã ký\))", re.I)
KIND = re.compile(r"^(?:CHỈ THỊ|THÔNG TƯ(?: LIÊN TỊCH)?|NGHỊ QUYẾT)(?:\s|$)", re.I)
AMENDMENT = re.compile(r"^\s*(?:\d+\.\s+)?(?:Sửa đổi|Bổ sung|Thay thế|Bãi bỏ)\b", re.I)


def source_lines(tree):
    for block in tree["source_blocks"]:
        if block["kind"] != "PARAGRAPH":
            continue
        offset = 0
        for line in block["text"].splitlines(keepends=True):
            text = line.rstrip("\r\n")
            yield block["source_ref"], offset, offset + len(text), text
            offset += len(line)


def numbered_segments(tree):
    if tree["articles"]:
        return []
    lines = list(source_lines(tree))
    if not any(KIND.match(line.strip()) for _,_,_,line in lines[:35]):
        return []
    # Amendment documents and quoted replacement provisions need dedicated parsing.
    if any(AMENDMENT.match(line) for _,_,_,line in lines):
        return []
    labels = [int(m.group(1)) for _,_,_,line in lines if (m := NUMBER.match(line))]
    if 1 not in labels or 2 not in labels or labels.index(1) > labels.index(2):
        return []
    result = []
    active = False
    section = None
    label = None
    depth = 0
    straight_quote = False
    for ref,start,end,text in lines:
        if STOP.match(text):
            if active: break
            continue
        was_quoted = depth > 0 or straight_quote
        depth = max(0, depth + text.count("“") - text.count("”"))
        if text.count('"') % 2: straight_quote = not straight_quote
        if was_quoted or depth or straight_quote or any(c in text for c in '“”"«»'):
            continue
        match = NUMBER.match(text)
        section_match = SECTION.match(text)
        if section_match:
            section = section_match.group(1)
            label = None
            continue
        if match:
            if not active and match.group(1) != "1": continue
            active = True
            label = match.group(1)
        if active and label and text.strip() and not text.lstrip().lower().startswith("căn cứ"):
            source_label = re.match(r"^\s*(\d+(?:\.\d+)*\.?|[a-zđ]\))\s+", text, re.I)
            result.append(dict(source_ref=ref,start=start,end=end,quote=text,unit_label=label,section_label=section,source_line_label=source_label.group(1) if source_label else None))
    return result


def extract_numbered_attributes(tree, document_id):
    for segment in numbered_segments(tree):
        values = extract_block(segment["quote"], segment["start"])
        labels = classify_provision(segment["quote"], segment["start"])
        if any(v["status"] == "FOUND" for v in values.values()):
            yield dict(id=f"{document_id}:{segment['source_ref']}:{segment['start']}:{segment['end']}", document_id=document_id,article=None,clause=None,point=None, extraction_scope="NUMBERED_BODY", structure_rule="LEGACY_NUMBERED_V1", **segment, values=values,semantic_labels=labels)
