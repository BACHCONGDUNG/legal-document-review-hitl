"""Verify the RG-06/RG-07 reports and open source evidence in a real browser."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from backend.app.context.document_graph import CATALOG_PATH, CORPUS_DIR
from backend.civil_semantic_cli import run
from test.ci.snapshot_pilot import prepare
from test.ci.web_smoke import REQUEST_TIMEOUT_MS, web_server
from test.context_suite.test_indirect_review import V1, V1_NUMBER, amendment_fixture


def submit(page, case):
    page.locator('#step-tab-documents').click()
    page.locator('#s-file').set_input_files({
        'name': f'{case}-fixture.docx',
        'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'buffer': amendment_fixture(case),
    })
    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
    upload = page.get_by_label(f'Bổ sung V1 cho {V1_NUMBER}')
    expect(upload).to_be_enabled(timeout=REQUEST_TIMEOUT_MS)
    upload.set_input_files(V1)
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_visible(timeout=REQUEST_TIMEOUT_MS)
    page.locator('#step-tab-conclusion').click()
    expect(page.locator('#step-conclusion')).to_contain_text(
        '1/1 đích có kết quả so sánh', timeout=REQUEST_TIMEOUT_MS)
    return page.locator('#step-conclusion .impact-review')


def verify(page, base, *, recording):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(base)
    page.locator('#target-lookup').wait_for(state='attached')
    report = submit(page, 'RG-07')
    result = report.locator('article').filter(has_text='21/2021/NĐ-CP')
    expect(result).to_have_count(1)
    expect(result.get_by_text('Cần rà soát', exact=True)).to_be_visible()
    for label, anchor in [
        ('Xem chỉ dẫn sửa đổi và câu dẫn', 'Câu dẫn xác định đích'),
        ('Xem vị trí bị sửa trong V1', 'block:60'),
        ('So sánh trước và sau', 'Cơ sở dữ liệu'),
        ('Xem đoạn V1 được quy định liên quan sử dụng', 'Sổ địa chính'),
        ('Xem vị trí và đoạn nguồn của quy định liên quan', 'block:121'),
    ]:
        button = result.locator('summary').filter(has_text=label)
        button.click()
        expect(button.locator('xpath=..').get_by_text(anchor).first).to_be_visible()
        if recording:
            page.wait_for_timeout(1200)
        button.click()
    expect(result.locator('details').last).to_contain_text('Xem điều kiện áp dụng')
    report = submit(page, 'RG-06')
    expect(report.locator('article')).to_have_count(0)
    expect(report).to_contain_text('Chưa tìm thấy quy định có đủ bằng chứng')
    if recording:
        page.wait_for_timeout(1500)
    if errors:
        raise AssertionError(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph-file', type=Path)
    parser.add_argument('--knowledge-results', type=Path)
    parser.add_argument('--chromium-channel')
    parser.add_argument('--video', type=Path)
    args = parser.parse_args()
    if bool(args.graph_file) != bool(args.knowledge_results):
        parser.error('Provide both --graph-file and --knowledge-results, or omit both for the test corpus.')
    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        temp = Path(temp).resolve()
        graph, knowledge = args.graph_file, args.knowledge_results
        snapshot_root = None
        if graph is None:
            sample = temp / 'pilot'
            prepare(sample)
            snapshot_root = sample / 'sample-repo'
            graph, knowledge = sample / 'document-graph.json', sample / 'knowledge'
            run(snapshot_root / CORPUS_DIR, snapshot_root / CATALOG_PATH, knowledge)
        with web_server(graph, temp / 'runtime', knowledge_results=knowledge, snapshot_root=snapshot_root) as base:
            browser = playwright.chromium.launch(channel=args.chromium_channel)
            settings = {'viewport': {'width': 1380, 'height': 880}}
            if args.video:
                settings.update(record_video_dir=temp / 'recordings', record_video_size={'width': 1380, 'height': 880})
            context = browser.new_context(**settings)
            page = context.new_page()
            video = page.video
            try:
                try:
                    verify(page, base, recording=bool(args.video))
                finally:
                    context.close()
                if args.video and video:
                    video.save_as(args.video)
            finally:
                browser.close()
    print('PASS RG-07 sources and RG-06 exclusion in Chromium')


if __name__ == '__main__':
    main()
