"""Process-local S reports built from source discovery and validated pair reports."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
import json
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException

from .context.indirect_impact import summary as indirect_summary
from .change_analysis.direct_conclusion import direct_report
from .context.version_history import version_warnings
from .s_scope import scope_warnings
from .schemas.contracts import TargetRetrieval
from .schemas.report_validation import validate_payload, validate_report


def source_binding(document, digest, source=None):
    return {
        **document.identity(),
        'source_identity': f'sha256:{digest}',
        'version_id': f'sha256:{digest}',
        'content_sha256': digest,
        'source_url': source if source and source.startswith('https://') else None,
    }


def instruction_id(instruction):
    return 's:' + '+'.join(instruction['source_refs'])


def target_retrieval(report, artifact):
    artifact = artifact or {}
    attempted = bool(artifact.get('retrieval_attempted'))
    retrieval: TargetRetrieval = {
        'comparison_id': report['comparison_id'],
        'state': artifact['state'] if attempted else 'NOT_RUN',
        'retrieval_attempted': attempted,
        'index_scope': artifact.get('index_scope'),
        'issues': artifact.get('issues', []),
        'items': [{
            **{key: item[key] for key in ('amendment_id', 'general_context', 'verified', 'issues')},
            'evidence': [{key: evidence[key] for key in ('document_id', 'source_refs', 'quote')}
                         for evidence in item['evidence']],
            **{key: item[key] for key in ('corpus_source_bindings', 'omitted_documents') if key in item},
        } for item in artifact.get('items', [])] if attempted else [],
    }
    if 'relevance_status' in artifact:
        retrieval['relevance_status'] = artifact['relevance_status']
    validate_payload(TargetRetrieval, retrieval)
    # Evidence was already validated against the input in the pair runner.
    # Check that the context projection still points to those exact items.
    amendments = {result['amendment']['amendment_id']: result['amendment']['context']
                  for result in report['results']}
    for item in retrieval['items']:
        context = amendments.get(item['amendment_id'])
        if context is None or item['evidence'] != context['evidence']:
            raise ValueError('Retrieval evidence is not bound to the pair report')
    return retrieval


@dataclass
class Analysis:
    amendment_document: dict
    lookup_catalog: dict
    lookup: dict
    effects: list
    scope: dict = None
    versions: dict = None
    analysis_id: str = field(default_factory=lambda: uuid4().hex)
    touched: float = field(default_factory=monotonic)
    lock: Lock = field(default_factory=Lock)
    comparisons: dict = field(default_factory=dict)
    latest_attempts: dict = field(default_factory=dict)
    indirect_conclusion: dict | None = None
    direct_conclusion: dict | None = None
    review_decisions: dict = field(default_factory=dict)

    def set_review_decision(self, claim_id, comparison_id, status):
        for comparison in self.comparisons.values():
            summary = comparison.get('direct_conclusion') or {}
            if (comparison['report']['comparison_id'] == comparison_id
                    and any(claim['claim_id'] == claim_id for claim in summary.get('statements', []))):
                if status == 'PENDING':
                    self.review_decisions.pop(claim_id, None)
                else:
                    self.review_decisions[claim_id] = status
                return
        raise HTTPException(409, detail={'code': 'REVIEW_CLAIM_CHANGED',
                                        'message': 'Nhận định đã đổi. Hãy tải lại báo cáo.'})

    def indirect_items(self):
        """Nhận định gián tiếp của mọi đích, theo đúng phạm vi đã rà soát trong báo cáo."""
        items = []
        for key, comparison in self.comparisons.items():
            run = comparison.get('indirect_review')
            if run and run.get('state', run.get('status', 'NOT_RUN')) != 'NOT_RUN':
                items.extend({'target_id': key, **item} for item in run['items'])
        return items

    def target(self, target_id):
        for target in self.lookup['targets']:
            if target['document_number'] == target_id:
                return target
        raise HTTPException(404, detail={'code': 'ANALYSIS_TARGET_NOT_FOUND',
                                         'message': 'Đích không thuộc lượt phân tích này.'})

    def report(self):
        targets, unresolved, errors = [], [], []
        useful = bool(self.effects or self.lookup['targets'] or self.lookup['unresolved'])
        for entry in self.lookup['unresolved']:
            unresolved.append({
                'instruction_id': instruction_id(entry['instruction']),
                'target_id': None, 'amendment_id': None, 'operation': None,
                'instruction': entry['instruction'], 'reason': entry['reason'],
                'detail': entry['detail_reason'], 'mentioned_numbers': entry['mentioned_numbers'],
                'review_status': 'NEEDS_REVIEW',
            })
        analyzed = 0
        for found in self.lookup['targets']:
            key = found['document_number']
            attempt = self.latest_attempts.get(key)
            target = {**found, 'target_id': key, 'lookup_status': found['status'],
                      'report': None, 'source_bindings': {}, 'version_id': None,
                      'selection': None, 'retrieval': None, 'indirect_review': None, 'latest_attempt': attempt,
                      'error': attempt['error'] if attempt else None}
            if target['error']:
                errors.append({'target_id': key, **target['error']})
            completed = self.comparisons.get(key)
            instructions = {instruction_id(src): src for src in found['instructions']}
            results_by_instruction = {}
            warnings = {}
            target['instruction_results'] = {}
            if completed:
                target.update({name: value for name, value in completed.items() if name != 'indirect_review'})
                if completed['indirect_review'] is not None:
                    target['indirect_review'] = {key: value for key, value in completed['indirect_review'].items()
                                                 if key not in {'items', 'references'}}
                report = target['report']
                target['status'] = report['status']
                analyzed += any(result['text_diff'] is not None for result in report['results'])
                warnings = {issue['amendment_id']: issue for issue in report['warnings']
                            if issue['amendment_id']}
                for result in report['results']:
                    item = result['amendment']
                    identity = instruction_id(item['instruction'])
                    if item['applicability'] != 'OTHER_DOCUMENT' and identity in instructions:
                        results_by_instruction.setdefault(identity, []).append(result)
                target['instruction_results'] = {
                    identity: [result['amendment']['amendment_id'] for result in results]
                    for identity, results in results_by_instruction.items()
                }
            for identity, instruction in instructions.items():
                matched = results_by_instruction.get(identity, [])
                if not matched:
                    reason = ('COMPARISON_ERROR' if target['error'] else
                              'DIRECT_ANALYSIS_UNAVAILABLE' if completed else
                              'V1_ISSUER_UNVERIFIED' if found.get('cited_issuer_status') == 'UNVERIFIED' else
                              'MISSING_V1' if found['status'] == 'NEEDS_V1' else 'V1_SELECTION_REQUIRED')
                    unresolved.append({
                        'instruction_id': identity, 'target_id': key, 'amendment_id': None,
                        'operation': None, 'instruction': instruction, 'reason': reason,
                        'detail': target['error']['message'] if target['error'] else found['selection_reason'],
                        'review_status': 'NEEDS_REVIEW',
                    })
                for result in matched:
                    if result['text_diff'] is None:
                        item = result['amendment']
                        warning = warnings.get(item['amendment_id'], {})
                        unresolved.append({
                            'instruction_id': identity, 'target_id': key,
                            'amendment_id': item['amendment_id'], 'operation': item['operation'],
                            'instruction': instruction,
                            'reason': warning.get('code', 'DIRECT_ANALYSIS_UNAVAILABLE'),
                            'detail': item['review_reason'],
                            'review_status': 'NEEDS_REVIEW',
                            'target_locator': item['target_locator'],
                        })
            targets.append(target)
        retrievals = [target['retrieval'] or {} for target in targets]
        retrieval_status = 'NOT_RUN'
        if any(retrieval.get('retrieval_attempted') for retrieval in retrievals):
            retrieval_status = ('COMPLETE' if all(retrieval.get('state') == 'READY'
                                                  for retrieval in retrievals) else 'PARTIAL')
        indirect_runs = [comparison['indirect_review'] for comparison in self.comparisons.values()
                         if comparison['indirect_review']]
        def review_state(run):
            return run.get('state', run.get('status', 'NOT_RUN'))

        checked = [run for run in indirect_runs if review_state(run) != 'NOT_RUN']
        indirect_status = 'NOT_RUN'
        if checked:
            indirect_status = ('COMPLETE' if len(checked) == len(targets)
                               and all(review_state(run) == 'COMPLETE' for run in checked)
                               and not unresolved else 'PARTIAL')
        indirect_warnings = list(dict.fromkeys(
            warning for run in indirect_runs
            for warning in [*run.get('warnings', ()),
                            *(('INDIRECT_ANALYSIS_LIMIT', message) for message in run.get('issues', ()))]
        ))
        impacts = self.indirect_items()
        references = []
        for key, comparison in self.comparisons.items():
            run = comparison['indirect_review']
            if run and review_state(run) != 'NOT_RUN':
                references.extend({'target_id': key, **item} for item in run.get('references', ()))
        return {
            'analysis_id': self.analysis_id,
            'amendment_document': self.amendment_document,
            'lookup_catalog': self.lookup_catalog,
            'corpus_snapshot_id': self.lookup_catalog['snapshot_id'],
            'coverage': {
                'source_kind': 'LOCAL_V1_CATALOG',
                'catalog_candidates': self.lookup_catalog['candidate_count'],
                'target_count': len(targets), 'targets_with_diff': analyzed,
                'direct_analysis': ('NOT_RUN' if not self.comparisons and not errors else
                                    'FAILED' if not analyzed else
                                    'PARTIAL' if unresolved or errors or any(
                                        t['status'] != 'SUCCESS' for t in targets) else 'COMPLETE'),
                'retrieval': retrieval_status, 'indirect_analysis': indirect_status,
                'indirect_snapshot_ids': sorted({run['snapshot_id'] for run in checked if 'snapshot_id' in run}),
                'indirect_scope': ('VERIFIED_GRAPH_EDGES' if any('snapshot_id' in run for run in checked)
                                   else None),
            },
            'scope_check': self.scope,
            'version_check': self.versions,
            'targets': targets, 'unresolved_amendments': unresolved,
            'effect_info': self.effects,
            'indirect_impacts': impacts if checked else None,
            'indirect_references': references,
            'indirect_summary': indirect_summary(impacts) if impacts else None,
            'indirect_conclusion': self.indirect_conclusion,
            'direct_conclusion': direct_report(targets, self.direct_conclusion, unresolved),
            'review_decisions': dict(self.review_decisions),
            'status': 'PARTIAL' if useful else 'FAILED',
            'warnings': [{'code': code, 'message': message} for code, message in [
                *scope_warnings(self.scope),
                *version_warnings(self.versions),
                *([('INDIRECT_ANALYSIS_NOT_RUN', 'Chưa phân tích tác động gián tiếp.')]
                  if indirect_status == 'NOT_RUN' else []),
                *indirect_warnings,
                *[(code, 'Chưa nhận diện được chỉ dẫn thuộc mẫu hỗ trợ.') for code in self.lookup['issues']],
            ]],
            'errors': errors,
        }

    def save_comparison(self, target_id, report, bindings, selection, context, indirect=None):
        validate_report(report)
        identities = [report['base_document'], report['amendment_document'],
                      *report['reference_documents']]
        if ({doc['document_id'] for doc in identities} != bindings.keys()
                or bindings['s']['version_id'] != self.amendment_document['version_id']
                or any(any(bindings[doc['document_id']][key] != value for key, value in doc.items())
                       for doc in identities)):
            raise ValueError('Comparison sources do not match the S report')
        previous = self.comparisons.get(target_id, {}).get('direct_conclusion') or {}
        for claim in previous.get('statements', []):
            self.review_decisions.pop(claim['claim_id'], None)
        self.comparisons[target_id] = {
            'report': report, 'source_bindings': bindings,
            'selection': selection, 'version_id': bindings['v1']['version_id'],
            'retrieval': target_retrieval(report, context),
            'indirect_review': indirect,
        }


def snapshot_id(entries):
    ordered = sorted((entry.id, entry.summary()) for entry in entries)
    payload = json.dumps(ordered, ensure_ascii=False, sort_keys=True).encode()
    return 'catalog-sha256:' + sha256(payload).hexdigest()


def catalog_snapshot(entries):
    return {'snapshot_id': snapshot_id(entries), 'candidate_count': len(entries)}


class AnalysisStore:
    """Keep recent reports, with one update per report at a time."""

    def __init__(self, limit=8, ttl=1800):
        self.limit, self.ttl = limit, ttl
        self.entries = {}
        self.guard = Lock()

    def add(self, analysis):
        with self.guard:
            if len(self.entries) >= self.limit:
                oldest = sorted(self.entries.values(), key=lambda value: value.touched)
                for entry in oldest:
                    if not entry.lock.locked():
                        del self.entries[entry.analysis_id]
                        break
                else:
                    raise HTTPException(503, detail={'code': 'ANALYSIS_CAPACITY',
                                                     'message': 'Máy chủ đang bận. Hãy thử lại.'})
            self.entries[analysis.analysis_id] = analysis
            return analysis.report()

    @contextmanager
    def access(self, analysis_id):
        with self.guard:
            entry = self.entries.get(analysis_id)
            if entry is None or (monotonic() - entry.touched > self.ttl and not entry.lock.locked()):
                self.entries.pop(analysis_id, None)
                raise HTTPException(404, detail={'code': 'ANALYSIS_EXPIRED',
                                                 'message': 'Lượt phân tích đã hết hạn. Hãy tìm đích từ S lại.'})
            if not entry.lock.acquire(blocking=False):
                raise HTTPException(409, detail={'code': 'ANALYSIS_BUSY',
                                                 'message': 'Lượt phân tích đang xử lý một đích.'})
            entry.touched = monotonic()
        try:
            yield entry
        finally:
            entry.touched = monotonic()
            entry.lock.release()
