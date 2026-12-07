"""Exercise target-level retrieval with Edge and an in-process HTTP double."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import expect, sync_playwright

from backend.app.context.shared_service import SharedContextService
from test.ci.web_smoke import web_server
from test.context_suite.test_s_analysis import SAnalysisContextTests
from test.context_suite.test_shared_demo import DoubleOwnedServer, SETTINGS


def check_context(browser, enabled):
    numbers, old_texts, bases, amendment = SAnalysisContextTests.sources()
    with TemporaryDirectory(prefix='hci_target_context_') as temp:
        directory = Path(temp)
        service = SharedContextService(ROOT, directory, SETTINGS if enabled else {},
                                       server_factory=DoubleOwnedServer)
        with patch('backend.shared_demo.load_catalog', return_value=[]), web_server(
                directory / 'no-graph.json', directory, service=service) as url:
            page = browser.new_page()
            page.route('**/*', lambda route: route.continue_()
                       if route.request.url.startswith(url) else route.abort())
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            try:
                page.goto(url)
                page.locator('#s-file').set_input_files(
                    {'name': 's.docx', 'mimeType': 'application/octet-stream', 'buffer': amendment})
                page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
                for index, number in enumerate(numbers):
                    page.get_by_label(f'Bổ sung V1 cho {number}', exact=True).set_input_files({
                        'name': f'v1-{index}.docx', 'mimeType': 'application/octet-stream', 'buffer': bases[index],
                    })
                    card = page.locator('#target-lookup .result-card').filter(
                        has=page.get_by_role('heading', name=number, exact=True))
                    expect(card).to_contain_text('Đã có báo cáo', timeout=60000)
                for index, number in enumerate(numbers):
                    card = page.locator('#target-lookup .result-card').filter(
                        has=page.get_by_role('heading', name=number, exact=True))
                    context = card.locator('.target-context')
                    context.locator(':scope > summary').click()
                    if enabled:
                        expect(context).to_contain_text(old_texts[index])
                        expect(context).not_to_contain_text(old_texts[1 - index])
                        context.locator('details > summary').first.click()
                        expect(context.get_by_text(old_texts[index], exact=True)).to_be_visible()
                    else:
                        expect(context).to_contain_text('Chưa truy xuất được ngữ cảnh')
                    card.get_by_role('button', name='Xem báo cáo đích này', exact=True).click()
                    expect(page.locator('#report-items')).not_to_be_empty()
                assert not errors, errors
                print('WEB_PASS', 'retrieval_http_double' if enabled else 'retrieval_off', flush=True)
            finally:
                page.close()


def main():
    with sync_playwright() as playwright, playwright.chromium.launch(
            channel='msedge', headless=True) as browser:
        for enabled in (False, True):
            check_context(browser, enabled)


if __name__ == '__main__':
    main()
