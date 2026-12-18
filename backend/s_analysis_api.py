"""Multipart endpoints for the shared demo S workflow."""
from functools import cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from .app.direct_report_docx import build_direct_report_docx

from .app.change_analysis.indirect_conclusion import conclude_indirect_impacts
from .app.change_analysis.direct_conclusion import conclude_target, conclude_s
from .app.context.related_provisions import analyze_related_provisions, dependent_articles
from .app.change_analysis.indirect_explanation import (
    ImpactAssessment, IndirectExplanationRun, provision_locator, rule_source_windows,
)
from .app.context import indirect_impact
from .app.document_processing.effect_extractor import extract_effect_info
from .app.document_processing.target_lookup import (
    base_document_numbers, discover_targets, file_digest)
from .app.pipeline import PipelineInputError, run_comparison
from .app.s_analysis import Analysis, AnalysisStore, catalog_snapshot, instruction_id, source_binding
from .app.context.version_history import check_versions, describe_v1, version_warnings
from .app.s_scope import check_scope, civil_metadata
from .main import DEADLINE_SECONDS, MAX_REFERENCE_FILES, _comparison_lock, _save_upload

ROOT = Path(__file__).resolve().parents[1]


class ReviewDecision(BaseModel):
    claim_id: str = Field(min_length=1, max_length=512)
    comparison_id: str = Field(min_length=1, max_length=128)
    status: Literal['PENDING', 'AGREE', 'REJECT']


def add_analysis_routes(app, catalog, inspect_upload, compare_with_context, read_context, decorate_lookup=None,
                        *, require_graph=None, snapshot_root=None, version_history=None,
                        impact_evaluator=None,
                        impact_model=None, impact_transport=None, direct_model=None):
    store = AnalysisStore()

    @app.post('/api/demo/analyses')
    def start_analysis(response: Response, doc_s: Annotated[UploadFile, File()]):
        response.headers['Cache-Control'] = 'no-store'

        def inspect(parsed):
            entries = catalog()
            lookup = discover_targets(parsed, entries.values())
            if decorate_lookup is not None:
                lookup = decorate_lookup(lookup, entries)
            binding = source_binding(parsed.document, file_digest(parsed.document.path))
            numbers = base_document_numbers(parsed.tree['source_blocks'])[1]
            own_number = numbers[0] if len(numbers) == 1 else None
            scope = check_scope(own_number, lookup, entries.values(), civil_metadata(ROOT))
            effects = extract_effect_info(parsed)
            versions = check_versions(version_history() if version_history else None, lookup,
                                      lookup['amendment_document']['document_date'], own_number,
                                      binding['content_sha256'], effects)
            return store.add(Analysis(binding, catalog_snapshot(entries.values()), lookup,
                                      effects, scope, versions))

        return inspect_upload(doc_s, 's', 'AMENDMENT', inspect)

    @app.get('/api/demo/analyses/{analysis_id}')
    def get_analysis(analysis_id: str, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        with store.access(analysis_id) as analysis:
            return analysis.report()

    @app.patch('/api/demo/analyses/{analysis_id}/review-decisions')
    def update_review_decision(analysis_id: str, decision: ReviewDecision, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        with store.access(analysis_id) as analysis:
            analysis.set_review_decision(decision.claim_id, decision.comparison_id, decision.status)
            return {'review_decisions': dict(analysis.review_decisions)}

    @app.get('/api/demo/analyses/{analysis_id}/report.docx')
    def download_direct_report(analysis_id: str):
        with store.access(analysis_id) as analysis:
            report = analysis.report()
        return Response(build_direct_report_docx(report),
                        media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        headers={'Content-Disposition': f'attachment; filename="bao-cao-s-{analysis_id}.docx"',
                                 'Cache-Control': 'no-store'})

    @app.post('/api/demo/analyses/{analysis_id}/targets/{target_id:path}')
    def compare_analysis_target(
        analysis_id: str, target_id: str, response: Response,
        doc_v1: Annotated[UploadFile, File()],
        doc_s: Annotated[UploadFile, File()],
        candidate_id: Annotated[str | None, Form()] = None,
        reference_files: Annotated[list[UploadFile] | None, File()] = None,
    ):
        response.headers['Cache-Control'] = 'no-store'
        references = reference_files or []
        deadline = monotonic() + DEADLINE_SECONDS
        try:
            with store.access(analysis_id) as analysis:
                target = analysis.target(target_id)
                attempt = {'candidate_id': candidate_id, 'validation_catalog': None, 'error': None}
                try:
                    report, bindings, selection, context, indirect = compare_target(
                        analysis, target, doc_v1, doc_s, references, candidate_id,
                        catalog, compare_with_context, read_context, attempt,
                        require_graph=require_graph, snapshot_root=snapshot_root,
                        version_history=version_history,
                        impact_evaluator=impact_evaluator, impact_model=impact_model,
                        impact_transport=impact_transport, deadline=deadline)
                    if report['errors']:
                        problem = report['errors'][0]
                        attempt['error'] = {'code': problem['code'], 'message': problem['message']}
                    elif report['status'] == 'FAILED' and target_id in analysis.comparisons:
                        attempt['error'] = {
                            'code': 'REPLACEMENT_COMPARISON_FAILED',
                            'message': 'Lần đối chiếu mới chưa có kết quả dùng được. Báo cáo trước vẫn được giữ.',
                        }
                    else:
                        previous = analysis.comparisons.get(target_id, {}).get('indirect_review')
                        analysis.save_comparison(target_id, report, bindings, selection, context, indirect)
                        # All post-comparison summaries share one capped budget within the request deadline.
                        summary_deadline = min(deadline, monotonic() + 20)
                        analysis.comparisons[target_id]['direct_conclusion'] = conclude_target(
                            target_id, report, target['instructions'], direct_model, deadline=summary_deadline)
                        analysis.direct_conclusion = conclude_s(
                            [comparison['direct_conclusion'] for comparison in analysis.comparisons.values()
                             if 'direct_conclusion' in comparison], direct_model, deadline=summary_deadline)
                        if indirect is not None or previous is not None:
                            impacts = analysis.indirect_items()
                            analysis.indirect_conclusion = conclude_indirect_impacts(
                                impacts, impact_model, summary_deadline, transport=impact_transport,
                            ) if impacts else None
                except PipelineInputError as exc:
                    attempt['error'] = {'code': exc.code, 'message': str(exc)}
                except HTTPException as exc:
                    attempt['error'] = exc.detail
                analysis.latest_attempts[target_id] = attempt
                return analysis.report()
        finally:
            for upload in [doc_v1, doc_s, *references]:
                upload.file.close()


def compare_target(analysis, target, base, amendment, references, candidate_id,
                   catalog, compare_with_context, read_context, attempt, *,
                   require_graph=None, snapshot_root=None, version_history=None,
                   impact_evaluator=None,
                   impact_model=None, impact_transport=None, deadline):
    if len(references) > MAX_REFERENCE_FILES:
        raise PipelineInputError('TOO_MANY_REFERENCES', 'Quá số file tham chiếu cho phép.')
    if not _comparison_lock.acquire(blocking=False):
        raise PipelineInputError('COMPARISON_BUSY', 'Máy chủ đang đối chiếu. Hãy thử lại.')
    try:
        with TemporaryDirectory(prefix='hci_s_target_') as temporary:
            directory = Path(temporary)
            sources = [base, amendment, *references]
            roles = [('v1', 'BASE'), ('s', 'AMENDMENT')]
            roles.extend((f'ref_{i}', 'REFERENCE') for i in range(1, len(references) + 1))
            total = [0]
            documents = [_save_upload(upload, directory, i, doc_id, role, total, deadline)
                         for i, (upload, (doc_id, role)) in enumerate(zip(sources, roles))]
            digests = {doc.document_id: file_digest(doc.path) for doc in documents}
            if digests['s'] != analysis.amendment_document['content_sha256']:
                raise PipelineInputError('ANALYSIS_SOURCE_MISMATCH', 'File S đã thay đổi. Hãy tìm đích lại.')
            if digests['s'] == digests['v1']:
                raise PipelineInputError('V1_IS_AMENDMENT', 'File V1 trùng nội dung với file S. Hãy nộp văn bản đích.')
            expected = target['document_number']
            candidate = next((value for value in target['candidates'] if value['id'] == candidate_id), None)
            entries = catalog()
            attempt['validation_catalog'] = catalog_snapshot(entries.values())
            if candidate_id:
                current = entries.get(candidate_id)
                try:
                    matches_source = current is not None and current.matches_file()
                except OSError:
                    matches_source = False
                if (not candidate or not matches_source
                        or any(candidate.get(key) != value for key, value in current.summary().items())
                        or sha256(f"{expected}:{digests['v1']}".encode()).hexdigest() != candidate_id):
                    raise PipelineInputError(
                        'V1_CANDIDATE_CHANGED',
                        'V1 trong kho đã đổi, không còn hoặc không khớp file đã chọn. Hãy thử V1 khác cho đích này.')
            selection = {
                'kind': ('DEMO_AUTO_MATCH' if target['status'] == 'AUTO_MATCH' else 'CATALOG_SELECTED')
                        if candidate else 'UPLOADED',
                'candidate_id': candidate_id,
                'reason': target['selection_reason'] if candidate else 'V1 do người dùng bổ sung.',
                'historical_version_verified': False,
                'review_reason': 'Cần xác nhận V1 đúng phiên bản ngay trước khi áp dụng sửa đổi của S.',
                'validation_catalog': attempt['validation_catalog'],
                'corpus_copy': describe_v1(version_history() if version_history else None,
                                           candidate, digests['v1'], target),
            }

            source_blocks = {}

            @cache
            def priority_articles():
                """Articles of V1 that the corpus already depends on, for budget order."""
                if not require_graph or snapshot_root is None:
                    return frozenset()
                try:
                    graph = require_graph()
                    if graph.corpus_binding is None:
                        return frozenset()
                    return frozenset(dependent_articles(graph, snapshot_root, expected, digests['v1']))
                except (HTTPException, AttributeError, KeyError, TypeError, ValueError):
                    # Only the order of the model budget depends on this.
                    return frozenset()

            def analyze(parsed, comparison_id, inner_deadline):
                if impact_evaluator is not None or require_graph:
                    source_blocks.update({
                        doc.document.document_id: {block['source_ref']: block['text']
                                                   for block in doc.tree['source_blocks']}
                        for doc in parsed if doc.document.document_id in {'s', 'v1'}
                    })
                return compare_with_context(parsed, comparison_id, inner_deadline,
                                            source_catalog=entries.values, expected_base_number=expected,
                                            priority_articles=priority_articles())

            report = run_comparison(documents, str(uuid4()), deadline=deadline, analysis_runner=analyze)
            bindings = {doc.document_id: source_binding(doc, digests[doc.document_id],
                        candidate['source'] if candidate and doc.document_id == 'v1' else None)
                        for doc in documents}
            # Take the context snapshot while the comparison lock still protects the run.
            context = read_context(report['comparison_id'])
            indirect = None
            if impact_evaluator is not None and not report['errors'] and report['status'] != 'FAILED':
                indirect = explain_impacts(impact_evaluator, impact_model, impact_transport, expected,
                                           report, bindings, source_blocks, deadline)
            elif require_graph and not report['errors'] and any(row['text_diff'] is not None
                                                                  for row in report['results']):
                try:
                    graph = require_graph()
                except HTTPException as exc:
                    indirect = {'state': 'NOT_RUN', 'issues': [exc.detail['message']], 'items': []}
                else:
                    lookup = {tuple(item['source_refs']): item for item in target['instructions']}
                    if graph.corpus_binding is None and graph.rule_edges:
                        # Explicitly supplied rule graphs can use the explanation contract.
                        indirect = explain_rule_impacts(graph.rule_edges, impact_model, impact_transport,
                                                        expected, report, bindings, source_blocks, deadline)
                    else:
                        indirect = analyze_related_provisions(graph, snapshot_root, expected, report, bindings, lookup)
                        if indirect['items'] or indirect.get('references'):
                            explain_verified_impacts(indirect, graph.rule_edges, impact_model, impact_transport,
                                                     report, bindings, source_blocks, deadline)
            return report, bindings, selection, context, indirect
    finally:
        _comparison_lock.release()


def explain_impacts(evaluator, model, transport, target_id, report, bindings, source_blocks, deadline):
    try:
        assessments = evaluator(target_id, report, bindings, source_blocks)
        if assessments is None:
            return None
        rows = {row['amendment']['amendment_id']: row for row in report['results']
                if row['text_diff'] is not None and row['amendment']['applicability'] == 'APPLIES'}
        run = IndirectExplanationRun(model, deadline, transport=transport)
        items, rejected = [], False
        for impact in assessments:
            row = rows.get(impact.text_diff['amendment_id'])
            if (row is None or row['text_diff'] != impact.text_diff
                    or instruction_id(row['amendment']['instruction']) != impact.instruction_id):
                rejected = True
                continue
            items.append(run.explain(impact, row['amendment'], source_blocks, bindings))
        warnings = [('INDIRECT_ASSESSMENT_MISMATCH', 'Một quyết định không khớp với chỉ dẫn và Text Diff.')] if rejected else []
        return {'items': items, 'status': 'PARTIAL', 'warnings': warnings}
    except (AttributeError, KeyError, OSError, TimeoutError, TypeError, ValueError):
        return {'items': [], 'status': 'PARTIAL',
                'warnings': [('INDIRECT_ASSESSMENT_UNAVAILABLE', 'Chưa đọc được kết quả xét tác động.')]}


def explain_rule_impacts(edges, model, transport, target_id, report, bindings, source_blocks, deadline):
    if edges is None:
        return None
    impacts, status, warnings = indirect_impact.analyse(
        [{'target_id': target_id, 'report': report, 'source_bindings': bindings}], edges)
    if impacts is None:
        return {'items': [], 'status': status, 'warnings': warnings}
    result = {'items': impacts, 'status': status, 'warnings': warnings}
    explain_verified_impacts(result, edges, model, transport, report, bindings, source_blocks, deadline)
    return result


def rule_conclusion(impact):
    """Kết luận của quy tắc cho một nhận định, tách khỏi trạng thái rà soát của người dùng.

    Luồng rà soát đồ thị giữ `status` ở NEEDS_REVIEW vì kết luận cuối thuộc về người
    rà soát, còn kết luận của `verify_change` nằm ở `impact_status`. Các nhận định
    không có quy tắc đánh giá thì không có kết luận để kiểm chứng.
    """
    if impact.get('impact_basis') == 'RULE_VERIFIED':
        return impact['impact_status']
    if impact.get('impact_basis'):
        return 'NEEDS_REVIEW'
    return impact['status']


def explain_verified_impacts(result, edges, model, transport, report, bindings, source_blocks, deadline):
    """Add source-bound explanations without changing matching or review decisions."""
    edge_by_id = {edge.get('id'): edge for edge in edges}
    rows = {row['amendment']['amendment_id']: row for row in report['results']}
    run = IndirectExplanationRun(model, deadline, transport=transport)
    for impact in [*result['items'], *result.get('references', ())]:
        row = rows.get(impact.get('amendment_id'))
        amendment = row['amendment'] if row else None
        related = impact.get('related_provision')
        edge = edge_by_id.get(impact.get('edge_id'), {})
        impact['explanation'] = dict(state='NEEDS_REVIEW', mode=model.mode,
                                     issue='INDIRECT_INSUFFICIENT_EVIDENCE', points=[])
        impact['verification'] = dict(state='NEEDS_REVIEW', status='NEEDS_REVIEW',
                                      issue='INDIRECT_INSUFFICIENT_EVIDENCE')
        impact['evidence'] = []
        if related:
            related['locator'] = provision_locator(related)
        if amendment is not None:
            impact['instruction_id'] = instruction_id(amendment['instruction'])
        try:
            sources = rule_source_windows(impact, amendment, source_blocks, bindings, edge,
                                          row['text_diff'] if row else None)
            impact['evidence'] = [source.model_dump() for source in sources]
            if impact.get('citation_scope') == 'SECTION' and impact.get('impact_basis') == 'NO_RULE_FOR_RELATION':
                # A chapter citation identifies a source to review, not the part B uses.
                continue
            if row and row['text_diff'] is not None and related:
                assessment = ImpactAssessment(
                    instruction_id=impact['instruction_id'], text_diff=row['text_diff'], edge_id=impact['edge_id'],
                    related_provision={key: related[key] for key in ('document_id', 'number', 'locator', 'version_sha256')},
                    status=rule_conclusion(impact), reason=impact['reason'],
                    limits=impact.get('limits', ()), evidence=sources,
                )
                explanation = run.explain(assessment, amendment, source_blocks, bindings)
                impact.update(explanation=explanation['explanation'], evidence=explanation['evidence'],
                              verification=explanation['verification'])
        except (KeyError, TypeError, ValueError):
            # A missing source window does not discard a decision made by the rule.
            continue
