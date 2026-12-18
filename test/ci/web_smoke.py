"""Open the demo in headless Chromium and exercise the user workflow."""
import argparse
from contextlib import contextmanager
import json
import re
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
import uvicorn

from backend.shared_demo import create_app
from backend.app.change_analysis.semantic_provider import SemanticModel
from test.context_suite.test_llm_semantic import (
    FEE_AFTER, FEE_BEFORE, FEE_REVIEW, LIVE, NUMBERS, answer, fee_review_answer,
)
from test.demo_suite.test_web_demo import docx

REQUEST_TIMEOUT_MS = 120000


def web_server(graph, runtime, *, semantic_cases=None, port=0, service=None, knowledge_results=None,
               snapshot_root=None):
    app = create_app(settings={}, runtime=runtime, document_graph_path=graph,
                     semantic_graph_cases=semantic_cases, service=service, knowledge_results=knowledge_results,
                     snapshot_root=snapshot_root)
    return serve_app(app, port)


@contextmanager
def serve_app(app, port=0):
    server = uvicorn.Server(uvicorn.Config(app, log_level='warning'))
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', port))
        listener.listen()
        port = listener.getsockname()[1]
        thread = Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.025)
            if not server.started:
                raise RuntimeError('Demo did not start')
            yield f'http://127.0.0.1:{port}/'
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def dot_number(value):
    return f'{value:,}'.replace(',', '.')


def check_fee_conclusion(page):
    number = NUMBERS[0]
    v1 = docx(f'Số: {number}', 'Điều 2. Quy định thử nghiệm', FEE_BEFORE)
    amendment = docx(f'Điều 1. Sửa đổi một số điều của Nghị định số {number}',
                     'Sửa đổi khoản 1 Điều 2 như sau:', f'“{FEE_AFTER}”')

    def upload(name, content):
        return dict(name=name, mimeType='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                    buffer=content)

    assessed_answer = answer(
        'RIGHTS_DUTIES_ACTIONS', FEE_BEFORE, FEE_AFTER,
        explanation='Bản mới bổ sung bên được ủy quyền vào nhóm phải nộp phí.',
        affected_party='bên được ủy quyền', impact_rule='SUBSTANTIAL_CHANGE',
        impact_reason='Bản cũ nêu khách hàng thường xuyên. Bản mới thêm bên được ủy quyền.')
    with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=[]), patch.object(
            SemanticModel, 'request', side_effect=[fee_review_answer(), assessed_answer]):
        # Each fixture response is for a separate comparison. Recovery has its own tests.
        settings = {**LIVE, 'HCI_SEMANTIC_MAX_RETRIES': '0'}
        with serve_app(create_app(settings=settings, runtime=Path(runtime))) as base:
            for assessed in (False, True):
                page.goto(base)
                page.locator('#s-file').set_input_files(upload('s.docx', amendment))
                page.locator('#v1-file').set_input_files(upload('v1.docx', v1))
                page.get_by_role('button', name='Bắt đầu đối chiếu', exact=True).click()
                card = page.locator('#report-items article.result-card')
                conclusion = card.locator('.item-conclusion')
                expect(conclusion.get_by_role('heading', name='Kết luận và mức tác động')).to_be_visible()
                expect(card.locator('.diff-grid .text-content')).to_have_text([FEE_BEFORE, FEE_AFTER])
                expect(conclusion).not_to_contain_text(FEE_BEFORE)
                expect(conclusion).not_to_contain_text(FEE_AFTER)
                if assessed:
                    expect(conclusion).to_contain_text('1/1 vùng thay đổi')
                    expect(conclusion).to_contain_text('Ai chịu tác động · bên được ủy quyền')
                    expect(conclusion).to_contain_text('Mức tác động LLM đề xuất · Cao')
                    expect(conclusion.locator('.score-entry')).to_contain_text('Mức tác động · Chưa xác định')
                else:
                    expect(conclusion).to_contain_text('0/1 vùng thay đổi')
                    expect(conclusion).to_contain_text('Điểm cần rà soát')
                    expect(conclusion).to_contain_text(FEE_REVIEW)
                    expect(conclusion).to_contain_text('Mức tác động · Chưa xác định')
                    expect(conclusion).to_contain_text('Vùng thay đổi 1')
                    expect(conclusion.locator('.conclusion-review')).not_to_contain_text('và bên được ủy quyền')
                    expect(conclusion.locator('.semantic-aspect, .score-entry')).to_have_count(0)
                evidence = card.locator('details.item-evidence')
                evidence.locator('summary').first.click()
                expect(evidence.get_by_text(FEE_BEFORE, exact=True).first).to_be_visible()
                expect(evidence.get_by_text(FEE_AFTER, exact=True).first).to_be_visible()


def check_semantic_statuses(page, base):
    """Verify semantic_data_status labels sync between overview popover and graph status."""
    cases = [
        (
            {
                'nodes': [
                    {'id': 'd1', 'number': '01/2024/QH15', 'full_text_status': 'AVAILABLE'},
                    {'id': 'd2', 'number': '02/2024/QH15', 'full_text_status': 'AVAILABLE'},
                ],
                'edges': [[0, 1, 'SEMANTIC']],
                'semantic_data_status': 'PILOT',
            },
            '1 — dữ liệu pilot',
            True,
        ),
        (
            {
                'nodes': [{'id': 'd1', 'number': '01/2024/QH15', 'full_text_status': 'AVAILABLE'}],
                'edges': [],
                'semantic_data_status': 'REVIEW_REQUIRED',
                'semantic_review': ['Cần rà soát đối chiếu điều khoản'],
            },
            '0 — cần rà soát',
            False,
        ),
        (
            {
                'nodes': [{'id': 'd1', 'number': '01/2024/QH15', 'full_text_status': 'AVAILABLE'}],
                'edges': [],
                'semantic_data_status': 'LOADED',
            },
            '0 — đã nạp',
            False,
        ),
        (
            {
                'nodes': [{'id': 'd1', 'number': '01/2024/QH15', 'full_text_status': 'AVAILABLE'}],
                'edges': [],
                'semantic_data_status': 'CORPUS_RULES',
            },
            '0 — quy tắc trên kho',
            False,
        ),
    ]

    def make_handler(body):
        def handler(route):
            route.fulfill(status=200, content_type='application/json', body=json.dumps(body))
        return handler

    for payload, expected_label, allow_unloaded_text in cases:
        handler = make_handler(payload)
        page.route('**/api/demo/document-graph/overview', handler)
        try:
            page.goto(base)
            page.get_by_role('tab', name='Sơ đồ quan hệ văn bản', exact=True).click()
            graph_region = page.get_by_role('region', name=re.compile(r'^(Sơ đồ|Đồ thị) quan hệ văn bản pháp luật$'))
            info_trigger = graph_region.locator('.graph-info-trigger')
            popover = graph_region.locator('.graph-info-popover')
            info_trigger.hover()
            expect(popover).to_be_hidden()
            info_trigger.click()
            expect(popover).to_be_visible()
            expect(popover).to_contain_text(expected_label)
            if not allow_unloaded_text:
                expect(popover).not_to_contain_text('Chưa nạp')
            expect(graph_region).to_contain_text(expected_label)
        finally:
            page.unroute('**/api/demo/document-graph/overview', handler)


def check(page, base, graph, evidence_dir, *, verify_semantic=False):
    path = page.get_by_role('region', name=re.compile(r'^(Sơ đồ|Đồ thị) quan hệ văn bản pháp luật$'))
    canvas = path.locator('.graph-overview-canvas')
    begin = monotonic()
    page.goto(base)

    # Kiểm tra 2 nút chuyển chế độ và mở tab "Sơ đồ quan hệ văn bản"
    analysis_tab = page.get_by_role('tab', name='Phân tích văn bản sửa đổi', exact=True)
    graph_tab = page.get_by_role('tab', name='Sơ đồ quan hệ văn bản', exact=True)
    expect(analysis_tab).to_have_attribute('aria-selected', 'true')
    expect(graph_tab).to_have_attribute('aria-selected', 'false')
    graph_tab.click()
    expect(graph_tab).to_have_attribute('aria-selected', 'true')
    expect(analysis_tab).to_have_attribute('aria-selected', 'false')

    nodes, edges = len(graph['nodes']), len(graph['edges'])
    amendments = sum(edge['relation'] == 'AMENDS' for edge in graph['edges'])
    edges += int(verify_semantic)
    assert nodes and edges and amendments
    nodes_str = dot_number(nodes)
    edges_str = dot_number(edges)
    info_trigger = path.locator('.graph-info-trigger')
    info_popover = path.locator('.graph-info-popover')

    def assert_overview_counts(visible_edges_str):
        if not info_popover.is_visible():
            info_trigger.click()
        expect(info_popover).to_be_visible(timeout=REQUEST_TIMEOUT_MS)
        node_row = info_popover.locator('tr', has_text='Tổng số văn bản (nút)')
        expect(node_row.locator('td').nth(1)).to_have_text(nodes_str, timeout=REQUEST_TIMEOUT_MS)
        expect(node_row.locator('td').nth(2)).to_have_text(nodes_str, timeout=REQUEST_TIMEOUT_MS)
        edge_row = info_popover.locator('tr', has_text='Tổng số quan hệ (cạnh)')
        expect(edge_row.locator('td').nth(1)).to_have_text(edges_str, timeout=REQUEST_TIMEOUT_MS)
        expect(edge_row.locator('td').nth(2)).to_have_text(visible_edges_str, timeout=REQUEST_TIMEOUT_MS)

    assert_overview_counts(edges_str)

    # Verify an actual painted Canvas, independently of the status text.
    page.wait_for_function("""
        () => {
          const c = document.querySelector('.graph-overview-canvas');
          const pixels = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
          for (let i = 3; i < pixels.length; i += 4) if (pixels[i]) return true;
          return false;
        }
    """)
    painted_ms = round((monotonic() - begin) * 1000)

    # Kiểm tra đóng/mở bảng tổng quan dữ liệu và bộ lọc 3 chế độ cạnh
    info_popover.get_by_role('button', name='Đóng', exact=True).click()
    expect(info_popover).to_be_hidden()
    info_trigger.hover()
    expect(info_popover).to_be_hidden()
    info_trigger.click()
    expect(info_popover).to_be_visible()
    expect(info_popover).to_contain_text('Tổng số văn bản (nút)')

    doc_filter = path.get_by_role('radio', name='Chỉ quan hệ văn bản', exact=True)
    sem_filter = path.get_by_role('radio', name='Chỉ quan hệ ngữ nghĩa', exact=True)
    both_filter = path.get_by_role('radio', name='Tất cả quan hệ', exact=True)
    expect(both_filter).to_have_attribute('aria-checked', 'true')

    doc_filter.click()
    expect(doc_filter).to_have_attribute('aria-checked', 'true')
    direct_edges = edges - int(verify_semantic)
    direct_edges_str = dot_number(direct_edges)
    assert_overview_counts(direct_edges_str)

    sem_filter.click()
    expect(sem_filter).to_have_attribute('aria-checked', 'true')
    both_filter.click()
    expect(both_filter).to_have_attribute('aria-checked', 'true')
    assert_overview_counts(edges_str)
    info_popover.get_by_role('button', name='Đóng', exact=True).click()

    zoom_value = path.locator('.graph-zoom-value')
    fit_zoom = zoom_value.inner_text()
    path.get_by_role('button', name='Phóng to (+)', exact=True).click()
    expect(zoom_value).not_to_have_text(fit_zoom)
    zoomed_in = zoom_value.inner_text()
    expect(canvas).to_be_visible()
    path.get_by_role('button', name='Vừa khung hình', exact=True).click()
    expect(zoom_value).not_to_have_text(zoomed_in)
    expect(zoom_value).to_have_text(re.compile('^[0-9]+%$'))

    path.get_by_label('Tìm theo số hiệu hoặc tên văn bản').fill('08/2014/TT-BTP')
    path.get_by_role('button', name='Tìm văn bản', exact=True).click()
    path.locator('.graph-results').get_by_role(
        'button', name=re.compile(r'^08\/2014\/TT-BTP ·')).click()
    path.get_by_role('button', name='Xem quanh văn bản này').click()
    path.get_by_role('button', name='Quan hệ trực tiếp · 05/2011/TT-BTP', exact=True).press('Enter')
    expect(path.locator('.graph-evidence')).to_contain_text('Sửa đổi')
    expect(path.locator('.graph-evidence')).to_contain_text('dataset:56666 · block:22')
    expect(path.locator('.graph-evidence')).to_contain_text('1. Sửa đổi khoản 2 Điều 2 như sau:')

    if verify_semantic:
        path.get_by_role('button', name='Toàn bộ đồ thị').click()
        path.get_by_label('Tìm theo số hiệu hoặc tên văn bản').fill('99/2022/NĐ-CP')
        path.get_by_role('button', name='Tìm văn bản', exact=True).click()
        path.locator('.graph-results').get_by_role('button', name=re.compile(r'^99\/2022\/NĐ-CP ·')).click()
        path.get_by_role('button', name='Xem quanh văn bản này').click()

        semantic_edge = path.locator('.graph-edge').filter(has_text='Quan hệ ngữ nghĩa')
        expect(semantic_edge).to_have_count(1)

        doc_filter.click()
        expect(semantic_edge).to_have_count(0)
        expect(path.locator('.graph-edge').first).to_be_visible()

        sem_filter.click()
        expect(path.locator('.graph-edge')).to_have_count(1)
        expect(semantic_edge).to_be_visible()

        both_filter.click()
        expect(path.locator('.graph-edge').nth(1)).to_be_visible()
        path.locator('.graph-network').screenshot(path=evidence_dir / 'rg04-do-thi.png')
        semantic_edge.click()
        evidence = path.locator('.graph-evidence')
        expect(evidence).to_contain_text('dataset:159372 · block:60')
        expect(evidence).to_contain_text('dataset:147004 · block:121')
        expect(evidence).to_contain_text('Điều 6 · Khoản 1 · Điểm a')
        expect(evidence).to_contain_text('Điều 23 · Khoản 2')
        expect(evidence.locator('blockquote')).to_have_count(2)
        evidence.screenshot(path=evidence_dir / 'rg04-hai-dau.png')

    # Chuyển về tab "Phân tích văn bản sửa đổi" để chạy luồng phân tích S
    analysis_tab.click()
    expect(analysis_tab).to_have_attribute('aria-selected', 'true')
    expect(path).to_be_hidden()

    find_targets = page.get_by_role('button', name='Tìm văn bản gốc', exact=True)
    expect(find_targets).to_be_visible()
    expect(page.locator('#sample-select')).to_be_hidden()
    expect(page.locator('#load-sample')).to_be_hidden()
    amendment_case_02 = Path(__file__).resolve().parents[2] / 'data/raw/case_02/08_2020_TT-NHNN.docx'
    page.locator('#s-file').set_input_files(amendment_case_02)
    find_targets.click()
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_visible(timeout=REQUEST_TIMEOUT_MS)
    page.locator('#step-tab-conclusion').click()
    expect(page.get_by_role('heading', name='Báo cáo tổng hợp văn bản S')).to_be_visible()
    expect(page.locator('#step-conclusion')).to_contain_text('1/1 đích có kết quả so sánh')
    page.locator('#step-tab-diff').click()
    expect(page.locator('#report-items')).to_contain_text('Khoản 5 Điều 16')
    expect(page.locator('#report-items')).to_contain_text('V1 · Nội dung trước sửa đổi')
    expect(page.locator('#report-items')).to_contain_text('Kết luận và mức tác động')
    expect(page.locator('#report-items')).to_contain_text('Mức tác động')
    expect(page.locator('#report-items')).to_contain_text('Bằng chứng ·')
    expect(page.locator('#report-issues')).to_contain_text('LOCAL_BASELINE_ONLY')
    page.locator('#step-tab-documents').click()
    sample_target = page.locator('#target-lookup .result-card').filter(
        has=page.get_by_role('heading', name='22/2019/TT-NHNN', exact=True))
    expect(sample_target.locator('label.file-button')).to_have_text('Nộp V1 khác cho 22/2019/TT-NHNN')
    expect(sample_target.get_by_label('Bổ sung V1 cho 22/2019/TT-NHNN')).to_be_enabled()
    page.locator('#step-tab-diff').click()
    page.locator('#report-items article.result-card > details.item-evidence > summary').first.click()
    expect(page.locator('#report-items .item-evidence[open] .evidence').first).to_be_visible()
    page.locator('#results').screenshot(path=evidence_dir / 'tuananh-s-case02-report.png')

    page.locator('#step-tab-documents').click()
    amendment_152 = Path(__file__).resolve().parents[2] / 'data/legal-dataset-study/data/lightrag/152_2024_NĐ-CP-171896.docx'
    page.locator('#s-file').set_input_files(amendment_152)
    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
    card_62 = page.locator('#target-lookup .result-card').filter(
        has=page.get_by_role('heading', name='62/2015/NĐ-CP', exact=True))
    expect(card_62.locator('.selection-reason')).to_contain_text('đã được sửa đổi, bổ sung', timeout=REQUEST_TIMEOUT_MS)
    expect(card_62.locator('.selection-reason')).to_contain_text('chưa hợp nhất')
    expect(card_62.get_by_role('button', name='Kiểm tra văn bản').first).to_be_visible()
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_hidden()
    card_62.screenshot(path=evidence_dir / 'v1-152-2024.png')

    amendment = Path(__file__).resolve().parents[2] / 'data/legal-dataset-study/data/lightrag/01_2017_NĐ-CP-119683.docx'
    page.locator('#s-file').set_input_files(amendment)
    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
    targets = page.locator('#target-lookup')
    targets.wait_for(state='visible', timeout=REQUEST_TIMEOUT_MS)
    cards = targets.locator('.result-card').filter(has=page.locator('h4'))
    by_number = {card.locator('h4').inner_text(): card for card in cards.all()}
    candidate, missing = by_number['43/2014/NĐ-CP'], by_number['44/2014/NĐ-CP']
    expect(candidate).to_contain_text('43/2014/NĐ-CP', timeout=REQUEST_TIMEOUT_MS)
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_hidden()
    expect(candidate).to_contain_text('Xác nhận', ignore_case=True, timeout=REQUEST_TIMEOUT_MS)
    expect(candidate.locator('.selection-reason')).to_contain_text('43/2014/NĐ-CP')
    expect(missing.locator('.selection-reason')).to_contain_text('44/2014/NĐ-CP')
    expect(missing.locator('.selection-reason')).not_to_contain_text('43/2014/NĐ-CP')
    expect(candidate.get_by_role('button', name='Kiểm tra văn bản').first).to_be_visible(timeout=REQUEST_TIMEOUT_MS)
    expect(candidate.locator('label.file-button')).to_contain_text(
        'Nộp V1 khác cho 43/2014/NĐ-CP', timeout=REQUEST_TIMEOUT_MS)
    expect(missing).to_contain_text('Kho chưa có V1 cho đích này. Hãy bổ sung file nếu có.',
                                    timeout=REQUEST_TIMEOUT_MS)
    expect(missing.locator('label.file-button')).to_contain_text(
        'Bổ sung V1 cho 44/2014/NĐ-CP', timeout=REQUEST_TIMEOUT_MS)
    expect(by_number['47/2014/NĐ-CP']).to_contain_text(
        'Kho chưa có V1 cho đích này. Hãy bổ sung file nếu có.')
    page.locator('#target-lookup').screenshot(path=evidence_dir / 'tuananh-s-multi-target-missing-v1.png')

    candidate.get_by_role('button', name='Kiểm tra văn bản').first.click()
    preview = page.get_by_role('dialog')
    expect(preview.get_by_role('button', name='Dùng phiên bản này')).to_be_enabled(timeout=REQUEST_TIMEOUT_MS)
    preview.get_by_role('button', name='Dùng phiên bản này').click()
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_visible(timeout=REQUEST_TIMEOUT_MS)
    expect(page.locator('#report-items')).not_to_be_empty(timeout=REQUEST_TIMEOUT_MS)
    check_target_scoped_report(page)
    page.locator('#step-tab-documents').click()
    expect(candidate).to_contain_text('Đã có báo cáo', timeout=REQUEST_TIMEOUT_MS)
    expect(missing).to_contain_text('Kho chưa có V1 cho đích này. Hãy bổ sung file nếu có.',
                                    timeout=REQUEST_TIMEOUT_MS)
    page.locator('#step-tab-conclusion').click()
    with page.expect_download() as export:
        page.locator('#step-conclusion').get_by_role('button', name='Tải báo cáo cấp S (JSON)').click()
    analysis = json.loads(export.value.path().read_text(encoding='utf-8'))
    assert analysis['coverage']['targets_with_diff'] >= 1
    assert analysis['coverage']['indirect_analysis'] == 'NOT_RUN'
    assert any(item['reason'] == 'MISSING_V1' for item in analysis['unresolved_amendments'])
    assert all(t['source_bindings']['s']['content_sha256'] == analysis['amendment_document']['content_sha256']
               for t in analysis['targets'] if t['report'])

    # Kiểm tra chuyển sang Sơ đồ rồi quay lại Phân tích không làm mất báo cáo và đích đang xem
    page.locator('#step-tab-diff').click()
    graph_tab.click()
    expect(graph_tab).to_have_attribute('aria-selected', 'true')
    expect(page.locator('#results')).to_be_hidden()
    analysis_tab.click()
    expect(analysis_tab).to_have_attribute('aria-selected', 'true')
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_visible()
    expect(page.locator('#report-items')).not_to_be_empty()
    page.locator('#step-tab-documents').click()
    expect(page.locator('#target-lookup')).to_be_visible()

    # Kiểm tra giữ đồng thời zoom, bộ lọc và nút đang chọn khi đổi tab bằng bàn phím
    graph_tab.click()
    expect(graph_tab).to_have_attribute('aria-selected', 'true')
    path.get_by_role('button', name='Toàn bộ đồ thị').click()
    expect(canvas).to_be_visible()

    path.get_by_label('Tìm theo số hiệu hoặc tên văn bản').fill('08/2014/TT-BTP')
    path.get_by_role('button', name='Tìm văn bản', exact=True).click()
    path.locator('.graph-results').get_by_role(
        'button', name=re.compile('^08\\/2014\\/TT-BTP \u00b7')).click()
    expect(path.get_by_role('button', name='Xem quanh văn bản này')).to_be_visible()
    expect(path.locator('.graph-overview')).to_contain_text('08/2014/TT-BTP')

    zoom_badge = path.locator('.graph-zoom-value')
    zoom_before = zoom_badge.inner_text()
    path.get_by_role('button', name='Phóng to (+)', exact=True).click()
    expect(zoom_badge).not_to_have_text(zoom_before)
    zoom_level = zoom_badge.inner_text()

    doc_filter.click()
    expect(doc_filter).to_have_attribute('aria-checked', 'true')
    assert_overview_counts(direct_edges_str)
    info_popover.get_by_role('button', name='Đóng', exact=True).click()

    graph_tab.focus()
    page.keyboard.press('ArrowLeft')
    expect(analysis_tab).to_have_attribute('aria-selected', 'true')
    expect(analysis_tab).to_be_focused()
    expect(path).to_be_hidden()

    page.keyboard.press('ArrowRight')
    expect(graph_tab).to_have_attribute('aria-selected', 'true')
    expect(graph_tab).to_be_focused()
    expect(path).to_be_visible()
    expect(path.locator('.graph-zoom-value')).to_have_text(zoom_level)
    expect(doc_filter).to_have_attribute('aria-checked', 'true')
    assert_overview_counts(direct_edges_str)
    info_popover.get_by_role('button', name='Đóng', exact=True).click()
    expect(path.get_by_role('button', name='Xem quanh văn bản này')).to_be_visible()
    expect(path.locator('.graph-overview')).to_contain_text('08/2014/TT-BTP')

    check_semantic_statuses(page, base)

    return dict(nodes=nodes, edges=edges, first_paint_ms=painted_ms,
                sample_s='case_02', verified_source='dataset:56666 · block:22',
                multi_target_s='01_2017_NĐ-CP', retained_target='43/2014/NĐ-CP',
                missing_v1_targets=['44/2014/NĐ-CP','47/2014/NĐ-CP'],
                screenshots=['tuananh-s-case02-report.png','tuananh-s-multi-target-missing-v1.png'])


def check_target_scoped_report(page):
    """Step 2 lists the instructions of the target on screen, and counts only those.

    One report carries every instruction of S, so an instruction S addresses to another
    document would otherwise be listed here and counted as a failed comparison of this V1.
    """
    scope = page.evaluate("""() => {
        const items = document.querySelector('#report-items');
        const elsewhere = card => [...card.querySelectorAll('.badge')]
            .some(badge => badge.textContent.includes('Văn bản khác'));
        const listed = [...items.querySelectorAll(':scope > article.result-card')];
        const block = items.querySelector('.other-target-block');
        const folded = block ? [...block.querySelectorAll('article.result-card')] : [];
        return {
            listed: listed.length,
            listed_elsewhere: listed.filter(elsewhere).length,
            folded: folded.length,
            folded_elsewhere: folded.filter(elsewhere).length,
            summary: block ? block.querySelector('summary').textContent : '',
            open: block ? block.open : None_,
            stats: [...document.querySelectorAll('#report-summary .stat strong')].map(e => e.textContent),
        };
    }""".replace('None_', 'null'))
    assert scope['listed_elsewhere'] == 0, scope
    assert scope['folded'] == scope['folded_elsewhere'], scope
    assert scope['stats'][0] == str(scope['listed']), scope
    assert scope['stats'][3] == str(scope['folded']), scope
    if scope['folded']:
        assert scope['open'] is False, scope
        assert re.fullmatch(r'\d+ chỉ dẫn thuộc văn bản đích khác · .+', scope['summary']), scope
    return scope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph-file', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--semantic-cases', type=Path)
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    graph = json.loads(args.graph_file.read_text(encoding='utf-8'))
    with web_server(args.graph_file, args.output_dir / 'runtime', semantic_cases=args.semantic_cases,
                    port=args.port) as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True)
        page = context.new_page()
        page_errors = []
        page.on('pageerror', lambda error: page_errors.append(str(error)))
        try:
            result = check(page, base, graph, args.output_dir, verify_semantic=bool(args.semantic_cases))
            check_fee_conclusion(page)
            if page_errors:
                raise AssertionError(page_errors)
        except Exception:
            page.screenshot(path=args.output_dir / 'failure.png', full_page=True)
            context.tracing.stop(path=args.output_dir / 'trace.zip')
            raise
        else:
            context.tracing.stop()
            summary = json.dumps(result, ensure_ascii=False)
            (args.output_dir / 'web-summary.json').write_text(summary + '\n', encoding='utf-8')
            print(summary.encode('ascii', 'backslashreplace').decode('ascii'))
        finally:
            browser.close()


if __name__ == '__main__':
    main()
