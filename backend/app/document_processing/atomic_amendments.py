"""Bounded source-bound planning for mixed clause commands and additions.

No inferred labels or source edits: unsupported grammar falls back to review.
"""
import re

LABEL = r'\d+[a-zđ]?'
LIST = rf'{LABEL}(?:\s*(?:,|và)\s*{LABEL})*'
# The corpus also writes "Điều 12 a." for Điều 12a.
ARTICLE_HEADING = re.compile(r'^[ \t]*Điều[ \t]+(\d+[ \t]*[a-zđ]*)[ \t]*[.:]', re.I | re.M)


def article_heading_label(heading):
    return ''.join(heading.group(1).split()).casefold()
ACTION = re.compile(r'\b(sửa đổi|bổ sung|bãi bỏ)\s+',re.I)

def plan(text, quote):
    """Return atomic (operation, locator, anchor, payload) plans or None."""
    insert=re.fullmatch(rf'Bổ sung Điều\s+({LABEL})\s+vào sau Điều\s+({LABEL})\s*:',text,re.I)
    if insert:
        new, anchor = (label.casefold() for label in insert.groups())
        if not quote:
            return None
        headings = list(ARTICLE_HEADING.finditer(quote[0]))
        if (len(headings) != 1 or headings[0].start() != 0
                or article_heading_label(headings[0]) != new):
            return None
        return [('ADD', (new, None, None), (anchor, None, None), quote[0])]
    added = re.fullmatch(rf'Bổ sung(?:\s+các)?\s+Điều\s+({LIST})\s+như sau\s*:', text, re.I)
    if added:
        return _new_articles(re.findall(LABEL, added.group(1), re.I), quote)
    # A shared article may follow several operations; bind each point to its
    # explicitly named clause, then verify every replacement against its label.
    match = re.fullmatch(rf'(.+?)\s+Điều\s+({LABEL})\s*(?:như sau\s*:|\.)?', text, re.I)
    if not match:
        return None
    head, article = match.groups()
    actions = list(ACTION.finditer(head))
    if not actions or actions[0].start() != 0:
        return None
    point_label = r'(?:\d+\.\d+|[a-zđ]\d*)'
    operations = {'sửa đổi': 'AMEND', 'bổ sung': 'ADD', 'bãi bỏ': 'REPEAL'}
    specs = []
    pending = []
    for index, action in enumerate(actions):
        end = actions[index + 1].start() if index + 1 < len(actions) else len(head)
        tail = head[action.end():end].strip().rstrip(',').strip()
        tail = re.sub(r'\s+và$', '', tail, flags=re.I).strip()
        operation = operations[action.group(1).casefold()]
        clause_list = re.fullmatch(rf'(?:các\s+)?khoản\s+({LABEL}(?:\s*(?:,|và)\s*(?:khoản\s+)?{LABEL})*)', tail, re.I)
        points = re.fullmatch(rf'(?:các\s+)?điểm\s+({point_label}(?:\s*(?:,|và)\s*(?:điểm\s+)?{point_label})*)(?:\s+khoản\s+({LABEL}))?', tail, re.I)
        clause_range = re.fullmatch(r'từ\s+khoản\s+(\d+)\s+đến\s+(?:khoản\s+)?(\d+)', tail, re.I)
        if clause_range and not pending:
            first, last = map(int, clause_range.groups())
            if not 1 <= first <= last or last - first > 100:
                return None
            specs.extend((operation, (article.casefold(), str(label), None)) for label in range(first, last + 1))
        elif points:
            labels = re.findall(point_label, re.sub(r'\b(?:điểm|và)\b', '', points[1], flags=re.I), re.I)
            pending.extend((operation, label.casefold()) for label in labels)
            if points[2]:
                clause = points[2].casefold()
                if any('.' in label and label.split('.')[0] != clause for _, label in pending):
                    return None
                specs.extend((op, (article.casefold(), clause, label)) for op, label in pending)
                pending.clear()
        elif clause_list and not pending:
            labels = re.findall(LABEL, clause_list[1], re.I)
            specs.extend((operation, (article.casefold(), label.casefold(), None)) for label in labels)
        else:
            return None
    if pending or not specs or len({key for _, key in specs}) != len(specs):
        return None
    if len(specs) == 1:
        op, key = specs[0]
        # Ordinary single-point instructions and single AMEND clauses use the existing linker.
        # Extended point labels need atomic handling; single ADD/REPEAL clauses do too.
        if not (key[2] and len(key[2]) > 1) and (op == 'AMEND' or key[2] is not None):
            return None
    # Never split overlapping parent/child operations in one instruction.
    if any(left[1] == right[1] and (left[2] is None or right[2] is None)
           for i, (_, left) in enumerate(specs) for _, right in specs[i+1:]):
        return None
    needed = {key[2] or key[1]: key for op, key in specs if op != 'REPEAL'}
    if len(needed) != sum(op != 'REPEAL' for op, _ in specs):
        return None
    payloads = {}
    if needed:
        if not quote or ARTICLE_HEADING.search(quote[0]):
            return None
        value = quote[0]
        headings = list(re.finditer(rf'(?m)^({LABEL}(?:\.\d+)?|[a-zđ]\d*)[.)]\s+', value, re.I))
        starts = [heading for heading in headings if heading[1].casefold() in needed]
        if not starts or starts[0].start() != 0:
            return None
        labels = [heading[1].casefold() for heading in starts]
        if len(labels) != len(set(labels)):
            return None
        # Unlisted top-level labels are ambiguous; nested labels are allowed
        # only within the corresponding explicitly named clause.
        for heading in headings:
            label = heading[1].casefold()
            if label in needed:
                continue
            parents = [start for start in starts if start.start() < heading.start()]
            if not parents:
                return None
            parent = needed[parents[-1][1].casefold()]
            if parent[2] is not None or not (label.startswith(parent[1] + '.') or re.fullmatch(r'[a-zđ]\d*', label)):
                return None
        # A complete quote can cover a subset of an explicit list. Keep
        # missing replacements as their own unresolved operations.
        for index, start in enumerate(starts):
            end = starts[index+1].start() if index+1 < len(starts) else len(value)
            payloads[start[1].casefold()] = value[start.start():end].rstrip()
    elif quote:
        return None
    return [(op, key, (key[0], key[1] if key[2] else None, None) if op == 'ADD' else None,
             payloads.get(key[2] or key[1])) for op, key in specs]


def link_plans(plans, *, instruction, applicability, document, identity_reason, units, quote, make_issue, next_id):
    items=[];warnings=[]
    for operation,key,anchor,payload in plans:
        aid=next_id(len(items));locator=' / '.join(x for x in [f'Điều {key[0]}',f'khoản {key[1]}' if key[1] else None, f'điểm {key[2]}' if key[2] else None] if x)
        item=dict(amendment_id=aid,operation=operation,instruction=instruction,target_document=document,
            target_locator=locator,target_unit_ids=[],applicability='UNRESOLVED',before_text=None,after_text=None,
            after_basis='UNRESOLVED',evidence=[instruction],effect_info=[],
            context=dict(general_context='',evidence=[],references=[]),needs_review=True,
            review_reason='Chưa xác minh đầy đủ ngữ cảnh và hiệu lực pháp lý.')
        reason=identity_reason
        if applicability!='APPLIES':item['applicability']=applicability
        else:
            targets=units.get(key,[])
            if operation != 'REPEAL' and payload is None:
                reason = ('ATOMIC_PAYLOAD_MISSING', 'Chưa có nội dung thay thế trích dẫn khớp địa chỉ thao tác này.')
            elif operation=='ADD':
                anchors=units.get(anchor,[])
                if targets:reason=('ADD_TARGET_EXISTS','Đơn vị bổ sung đã tồn tại trong V1; cần kiểm tra phiên bản.')
                elif len(anchors)!=1:reason=('ADD_ANCHOR_NOT_UNIQUE','Chưa xác định duy nhất cấp cha hoặc vị trí chèn trong V1.')
                else:
                    parent=anchors[0]
                    if anchor[0]!=key[0]:item['target_locator']+=f' (sau Điều {anchor[0]})'
                    item.update(applicability='APPLIES',after_text=payload,after_basis='QUOTED')
                    item['evidence'].append(dict(document_id='v1',source_refs=parent['source_refs'],quote=parent['content']))
            elif len(targets)!=1:reason=('TARGET_NOT_UNIQUE','Không tìm thấy duy nhất đơn vị đích trong V1.')
            else:
                target=targets[0];item.update(applicability='APPLIES',target_unit_ids=[target['unit_id']],before_text=target['content'])
                item.update(after_text=payload,after_basis='ABSENT' if operation=='REPEAL' else 'QUOTED')
                item['evidence'].append(dict(document_id='v1',source_refs=target['source_refs'],quote=target['content']))
            if item['after_basis']=='QUOTED':item['evidence'].append(dict(document_id='s',source_refs=quote[1],quote=payload))
        if reason:item['review_reason']=reason[1]
        else:reason=('CONTEXT_NOT_CONFIRMED',item['review_reason'])
        warnings.append(make_issue(*reason,aid));items.append(item)
    return items,warnings


def _new_articles(labels, quote):
    """Plan "Bổ sung Điều 10a như sau:" and its list form as new articles.

    Each new article must carry a letter suffix, so it sits right after the article
    with the same number in V1. The quoted payload must hold exactly these article
    headings, in this order and starting at its first line; anything else stays
    for review.
    """
    if not quote:
        return None
    labels = [label.casefold() for label in labels]
    anchors = [re.fullmatch(r'(\d+)[a-zđ]', label) for label in labels]
    if len(set(labels)) != len(labels) or not all(anchors):
        return None
    value = quote[0]
    headings = list(ARTICLE_HEADING.finditer(value))
    if (not headings or headings[0].start() != 0
            or [article_heading_label(heading) for heading in headings] != labels):
        return None
    plans = []
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(value)
        plans.append(('ADD', (labels[index], None, None), (anchors[index].group(1), None, None),
                      value[heading.start():end].rstrip()))
    return plans
