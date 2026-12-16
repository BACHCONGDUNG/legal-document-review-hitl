"""Process-local S reports built from source discovery and validated pair reports."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
import json
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException

from .context import indirect_impact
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

    def indirect_items(self):
        return [{'target_id': key, **item}
                for key, result in self.comparisons.items() if result['indirect'] is not None
                for item in result['indirect']['items']]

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
            })
        analyzed = 0
        for found in self.lookup['targets']:
            key = found['document_number']
            attempt = self.latest_attempts.get(key)
            target = {**found, 'target_id': key, 'lookup_status': found['status'],
                      'report': None, 'source_bindings': {}, 'version_id': None,
                      'selection': None, 'retrieval': None, 'latest_attempt': attempt,
                      'error': attempt['error'] if attempt else None}
            if target['error']:
                errors.append({'target_id': key, **target['error']})
            completed = self.comparisons.get(key)
            instructions = {instruction_id(src): src for src in found['instructions']}
            results_by_instruction = {}
            warnings = {}
            target['instruction_results'] = {}
            if completed:
                target.update({name: value for name, value in completed.items() if name != 'indirect'})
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
                        })
            targets.append(target)
        retrievals = [target['retrieval'] or {} for target in targets]
        indirect_runs = [(key, result['indirect']) for key, result in self.comparisons.items()
                         if result['indirect'] is not None]
        reviewed = any(result['status'] == 'PARTIAL' for _, result in indirect_runs)
        impacts = self.indirect_items()
        indirect_warnings = dict.fromkeys(warning for _, result in indirect_runs for warning in result['warnings'])
        retrieval_status = 'NOT_RUN'
        if any(retrieval.get('retrieval_attempted') for retrieval in retrievals):
            retrieval_status = ('COMPLETE' if all(retrieval.get('state') == 'READY'
                                                  for retrieval in retrievals) else 'PARTIAL')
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
                'retrieval': retrieval_status, 'indirect_analysis': 'PARTIAL' if reviewed else 'NOT_RUN',
            },
            'scope_check': self.scope,
            'version_check': self.versions,
            'targets': targets, 'unresolved_amendments': unresolved,
            'effect_info': self.effects,
            'indirect_impacts': impacts if reviewed else None,
            'indirect_summary': indirect_impact.summary(impacts) if impacts else None,
            'indirect_conclusion': self.indirect_conclusion,
            'status': 'PARTIAL' if useful else 'FAILED',
            'warnings': [{'code': code, 'message': message} for code, message in [
                *scope_warnings(self.scope),
                *version_warnings(self.versions),
                *(indirect_warnings or (() if reviewed else
                   [('INDIRECT_ANALYSIS_NOT_RUN', 'Chưa phân tích tác động gián tiếp.')])),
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
        self.comparisons[target_id] = {
            'report': report, 'source_bindings': bindings,
            'selection': selection, 'version_id': bindings['v1']['version_id'],
            'retrieval': target_retrieval(report, context),
            'indirect': indirect,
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
