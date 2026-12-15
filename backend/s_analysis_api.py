"""Multipart endpoints for the shared demo S workflow."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Annotated
from uuid import uuid4

from fastapi import File, Form, HTTPException, Response, UploadFile

from .app.context.related_provisions import analyze_related_provisions
from .app.document_processing.effect_extractor import extract_effect_info
from .app.document_processing.target_lookup import discover_targets, file_digest
from .app.pipeline import PipelineInputError, run_comparison
from .app.s_analysis import Analysis, AnalysisStore, catalog_snapshot, source_binding
from .main import DEADLINE_SECONDS, MAX_REFERENCE_FILES, _comparison_lock, _save_upload


def add_analysis_routes(app, catalog, inspect_upload, compare_with_context, read_context, decorate_lookup=None,
                        *, require_graph=None, snapshot_root=None):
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
            return store.add(Analysis(binding, catalog_snapshot(entries.values()), lookup,
                                      extract_effect_info(parsed)))

        return inspect_upload(doc_s, 's', 'AMENDMENT', inspect)

    @app.get('/api/demo/analyses/{analysis_id}')
    def get_analysis(analysis_id: str, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        with store.access(analysis_id) as analysis:
            return analysis.report()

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
        try:
            with store.access(analysis_id) as analysis:
                target = analysis.target(target_id)
                attempt = {'candidate_id': candidate_id, 'validation_catalog': None, 'error': None}
                try:
                    report, bindings, selection, context = compare_target(
                        analysis, target, doc_v1, doc_s, references, candidate_id,
                        catalog, compare_with_context, read_context, attempt)
                    if report['errors']:
                        problem = report['errors'][0]
                        attempt['error'] = {'code': problem['code'], 'message': problem['message']}
                    elif report['status'] == 'FAILED' and target_id in analysis.comparisons:
                        attempt['error'] = {
                            'code': 'REPLACEMENT_COMPARISON_FAILED',
                            'message': 'Lần đối chiếu mới chưa có kết quả dùng được. Báo cáo trước vẫn được giữ.',
                        }
                    else:
                        indirect = None
                        if require_graph and any(result['text_diff'] is not None for result in report['results']):
                            try:
                                graph = require_graph()
                            except HTTPException as exc:
                                indirect = {'state': 'NOT_RUN', 'issues': [exc.detail['message']], 'items': []}
                            else:
                                instructions = {tuple(item['source_refs']): item for item in target['instructions']}
                                indirect = analyze_related_provisions(
                                    graph, snapshot_root, target_id, report, bindings, instructions)
                        analysis.save_comparison(target_id, report, bindings, selection, context, indirect)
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
                   catalog, compare_with_context, read_context, attempt):
    if len(references) > MAX_REFERENCE_FILES:
        raise PipelineInputError('TOO_MANY_REFERENCES', 'Quá số file tham chiếu cho phép.')
    if not _comparison_lock.acquire(blocking=False):
        raise PipelineInputError('COMPARISON_BUSY', 'Máy chủ đang đối chiếu. Hãy thử lại.')
    try:
        deadline = monotonic() + DEADLINE_SECONDS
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
            }

            def analyze(parsed, comparison_id, inner_deadline):
                return compare_with_context(parsed, comparison_id, inner_deadline,
                                            source_catalog=entries.values, expected_base_number=expected)

            report = run_comparison(documents, str(uuid4()), deadline=deadline, analysis_runner=analyze)
            bindings = {doc.document_id: source_binding(doc, digests[doc.document_id],
                        candidate['source'] if candidate and doc.document_id == 'v1' else None)
                        for doc in documents}
            # Take the context snapshot while the comparison lock still protects the run.
            return report, bindings, selection, read_context(report['comparison_id'])
    finally:
        _comparison_lock.release()
