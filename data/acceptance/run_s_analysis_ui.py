"""Exercise the S report UI with real DOCX and a controlled catalog."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import expect, sync_playwright

from backend.app.document_processing.target_lookup import Candidate
from test.ci.web_smoke import web_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/acceptance/evidence')
    parser.add_argument('--record', action='store_true')
    args = parser.parse_args()
    source = ROOT / 'data/raw/case_10/08_2014_TT-BTP.docx'
    upload = ROOT / 'data/acceptance/official-sources/05_2011_TT-BTP-official-derived.docx'
    from_catalog = ROOT / 'data/legal-dataset-study/data/lightrag/22_2010_TT-BTP-25860.docx'
    prior = ROOT / 'data/legal-dataset-study/data/lightrag/152_2024_NĐ-CP-171896.docx'
    entry = Candidate('22/2010/TT-BTP', from_catalog, sha256(from_catalog.read_bytes()).hexdigest(),
                      '', '2010-12-06', 'https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=25860',
                      'Historical version unverified', issuing_body='Bộ Tư pháp')
    evidence = args.output.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    page_errors = []
    with TemporaryDirectory(prefix='hci_s_analysis_') as tmp:
        folder = Path(tmp)
        with patch('backend.shared_demo.load_catalog', return_value=[entry]):
            with web_server(folder / 'no-graph.json', folder / 'runtime', port=args.port) as url, sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel='msedge', headless=True, slow_mo=500 if args.record else 0)
                try:
                    context = browser.new_context(viewport={'width': 1440, 'height': 960},
                        record_video_dir=folder / 'video' if args.record else None)
                    page = context.new_page()
                    page.route('**/*', lambda route: route.continue_()
                               if route.request.url.startswith(url) else route.abort())
                    page.on('pageerror', lambda error: page_errors.append(str(error)))
                    page.goto(url)
                    if args.record:
                        print(f'UI {url} | SHA {sha}')
                    page.locator('#s-file').set_input_files(source)
                    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
                    panel = page.locator('#target-lookup')
                    expect(panel).to_contain_text('0/2 đích có kết quả so sánh')
                    first = panel.locator('.result-card').filter(
                        has=page.get_by_role('heading', name='05/2011/TT-BTP', exact=True))
                    second = panel.locator('.result-card').filter(
                        has=page.get_by_role('heading', name='22/2010/TT-BTP', exact=True))
                    page.get_by_label('Bổ sung V1 cho 05/2011/TT-BTP', exact=True).set_input_files(upload)
                    expect(first).to_contain_text('Đã có báo cáo', timeout=60000)
                    expect(panel).to_contain_text('1/2 đích có kết quả so sánh')
                    expect(first).to_contain_text('V1 đã dùng · ' + upload.name)
                    page.get_by_label('Bổ sung V1 cho 22/2010/TT-BTP', exact=True).set_input_files(upload)
                    expect(second).to_contain_text('File có số hiệu 05/2011/TT-BTP', timeout=60000)
                    second.get_by_text('File có số hiệu 05/2011/TT-BTP', exact=False).scroll_into_view_if_needed()
                    expect(first).to_contain_text('Đã có báo cáo')
                    page.get_by_label('Bổ sung V1 cho 22/2010/TT-BTP', exact=True).set_input_files(from_catalog)
                    expect(second).to_contain_text('Đã có báo cáo', timeout=60000)
                    catalog_button = second.get_by_role('button', name='Kiểm tra văn bản')
                    expect(catalog_button).to_be_enabled()
                    catalog_button.click()
                    preview = page.get_by_role('dialog')
                    expect(preview.get_by_role('button', name='Dùng phiên bản này')).to_be_enabled()
                    with page.expect_response(lambda response: response.request.method == 'POST'
                                              and '/targets/' in response.url) as compared:
                        preview.get_by_role('button', name='Dùng phiên bản này').click()
                    assert compared.value.ok
                    expect(catalog_button).to_be_enabled()
                    expect(first).to_contain_text('Đã có báo cáo')
                    expect(page.locator('#s-list')).to_contain_text(source.name)
                    expect(panel).to_contain_text('Tác động gián tiếp: chưa phân tích.')
                    with page.expect_download() as download:
                        panel.get_by_role('button', name='Tải báo cáo cấp S (JSON)').click()
                    report = json.loads(download.value.path().read_text(encoding='utf-8'))
                    assert [target['selection']['kind'] for target in report['targets']] == ['UPLOADED', 'CATALOG_SELECTED']
                    assert all(any(r['text_diff'] is not None for r in target['report']['results'])
                               for target in report['targets'])
                    assert report['coverage']['targets_with_diff'] == 2
                    assert report['errors'] == [] and not page_errors
                    assert report['indirect_impacts'] is None
                    assert all(target['source_bindings']['s']['content_sha256'] == sha256(source.read_bytes()).hexdigest()
                               for target in report['targets'])
                    (evidence / 's-analysis-ui.json').write_text(
                        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                    page.locator('#s-file').set_input_files(prior)
                    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
                    prior_target = panel.locator('.result-card').filter(
                        has=page.get_by_role('heading', name='62/2015/NĐ-CP', exact=True))
                    expect(prior_target).to_be_visible()
                    expect(panel.get_by_role('heading', name='33/2020/NĐ-CP', exact=True)).to_have_count(0)
                    prior_target.get_by_text('Chỉ dẫn trong S (18)', exact=True).click()
                    prior_link = prior_target.get_by_text('Văn bản sửa đổi trung gian · 33/2020/NĐ-CP', exact=True).first
                    prior_link.scroll_into_view_if_needed()
                    expect(prior_link).to_be_visible()
                    video = page.video
                    context.close()
                    if args.record:
                        video.save_as(evidence / 'target-v1-ui.webm')
                        (evidence / 'run.json').write_text(json.dumps({
                            'tested_sha': sha, 'url': url, 'comparison_mode': 'local',
                            'sources': {path.name: sha256(path.read_bytes()).hexdigest()
                                        for path in (source, upload, from_catalog, prior)},
                        }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                    print('PASS Edge: target discovery, missing V1, wrong V1 retry, source binding and prior amendment.')
                finally:
                    browser.close()


if __name__ == '__main__':
    main()
