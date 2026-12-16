"""Record the actual UI 8002 with a bound corpus graph and verified batch results."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from playwright.sync_api import expect, sync_playwright

from test.ci.web_smoke import web_server


def record(page, base):
    page.goto(base)
    page.get_by_role('tab', name='Sơ đồ quan hệ văn bản', exact=True).click()
    graph = page.get_by_role('region', name='Sơ đồ quan hệ văn bản pháp luật')

    def choose(number):
        full = graph.get_by_role('button', name='Toàn bộ đồ thị', exact=True)
        if full.get_attribute('aria-pressed') != 'true':
            full.click()
        search = graph.get_by_label('Tìm theo số hiệu hoặc tên văn bản')
        expect(search).to_be_visible(timeout=120000)
        search.fill(number)
        graph.get_by_role('button', name='Tìm văn bản', exact=True).click()
        number_prefix = re.escape(number).replace('/', r'\/')
        graph.locator('.graph-results').get_by_role('button', name=re.compile('^' + number_prefix + ' ·')).click()
        graph.get_by_role('button', name='Xem quanh văn bản này').click()

    choose('08/2014/TT-BTP')
    graph.get_by_role('button', name='Quan hệ trực tiếp · 05/2011/TT-BTP', exact=True).press('Enter')
    expect(graph.locator('.graph-evidence')).to_contain_text('dataset:56666 · block:22')
    page.wait_for_timeout(1500)

    choose('99/2022/NĐ-CP')
    graph.get_by_role('button', name='Xem thuộc tính cùng nguồn').click()
    attributes = graph.locator('.graph-attributes')
    expect(attributes.get_by_role('heading', name='Thuộc tính và nguồn')).to_be_visible(timeout=120000)
    attributes.locator('summary').first.click()
    expect(attributes.locator('blockquote').first).to_be_visible()
    page.wait_for_timeout(1800)
    graph.get_by_role('radio', name='Chỉ quan hệ ngữ nghĩa', exact=True).click()
    edges = graph.locator('.graph-edge').filter(has_text='Quan hệ ngữ nghĩa')
    expect(edges).to_have_count(4, timeout=120000)
    edges.first.click()
    evidence = graph.locator('.graph-evidence')
    expect(evidence).to_contain_text('LAND_SECURITY_REGISTRATION_TIME')
    expect(evidence).to_contain_text('dataset:159372 · block:60')
    expect(evidence.get_by_role('heading', name=re.compile('^Đầu sử dụng mốc'))).to_be_visible()
    expect(evidence.locator('blockquote').nth(1)).to_be_attached()
    civil_code = graph.locator('.graph-neighbor').filter(has_text='91/2015/QH13')
    for edge in civil_code.locator('.graph-edge').filter(has_text='Quan hệ ngữ nghĩa').all():
        edge.click()
        if 'block:1357' in evidence.inner_text():
            break
    expect(evidence).to_contain_text('dataset:95942 · block:1357')
    expect(evidence).to_contain_text('Cạnh chỉ nối nhánh đăng ký')
    page.wait_for_timeout(1800)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph-file', type=Path, required=True)
    parser.add_argument('--knowledge-results', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--chromium-channel', help='Optional locally installed Chromium channel, e.g. chrome')
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    graph = json.loads(args.graph_file.read_text(encoding='utf-8'))
    stats = json.loads((args.knowledge_results / 'statistics.json').read_text(encoding='utf-8'))
    summary = {
        'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        'source_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'])),
        'corpus_snapshot_id': graph['corpus_binding']['snapshot_id'],
        'corpus_snapshot_sha256': stats['corpus_snapshot_sha256'],
        'docx_read': stats['files_read'],
        'provider': 'local_rules',
        'port': 8002,
    }
    with web_server(args.graph_file, args.output_dir / 'runtime', port=8002,
                    knowledge_results=args.knowledge_results) as base, sync_playwright() as driver:
        browser = driver.chromium.launch(channel=args.chromium_channel)
        context = browser.new_context(viewport={'width': 1366, 'height': 900},
                                      record_video_dir=args.output_dir / 'recordings')
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            try:
                record(page, base)
                if errors:
                    raise AssertionError(errors)
            finally:
                context.close()
            page.video.save_as(args.output_dir / 'knowledge-graph-ui-8002.webm')
        finally:
            browser.close()
    (args.output_dir / 'verification.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                                       encoding='utf-8')


if __name__ == '__main__':
    main()
