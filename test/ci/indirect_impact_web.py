"""Exercise and optionally record RG-04 explanations on the S report UI."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from playwright.sync_api import expect, sync_playwright

from backend.app.change_analysis.semantic_provider import SemanticModel
from backend.shared_demo import create_app
from test.ci.web_smoke import serve_app
from test.context_suite.indirect_fixture import RG04, ROOT


def run(output, port, record, channel):
    output.mkdir(parents=True, exist_ok=True)
    source = output / 'rg04-s-mo-phong.docx'
    fixture = RG04()
    source.write_bytes(fixture.amendment)
    results = []
    with TemporaryDirectory(prefix='hci_rg04_') as temporary, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, slow_mo=350 if record else 0)
        context = browser.new_context(viewport={'width': 1280, 'height': 850},
                                      record_video_dir=Path(temporary) if record else None)
        page = context.new_page()
        video = page.video
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            for scenario in ('complete', 'missing', 'error'):
                bad_http = scenario == 'error'
                evaluator = RG04(missing_b=scenario == 'missing', amendment=source.read_bytes())
                model = (SemanticModel(mode='LLM_LIVE', provider='openai', model='test-only', key='test-only')
                         if bad_http else SemanticModel(mode='LLM_MOCK'))
                transport = httpx.MockTransport(lambda _: httpx.Response(503)) if bad_http else None
                app = create_app(settings={}, runtime=Path(temporary) / scenario,
                                 impact_evaluator=evaluator, impact_model=model, impact_transport=transport)
                with patch('backend.shared_demo.load_catalog', return_value=[]), serve_app(app, port) as url:
                    page.goto(url)
                    page.locator('#s-file').set_input_files(source)
                    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
                    with page.expect_response(lambda response: response.request.method == 'POST'
                                              and '/targets/' in response.url) as posted:
                        page.get_by_label('Bổ sung V1 cho 99/2022/NĐ-CP').set_input_files(fixture.base_path)
                    report = posted.value.json()
                    impact, = report['indirect_impacts']
                    related = page.locator('section.indirect-impact').filter(
                        has=page.get_by_role('heading', name='21/2021/NĐ-CP · Khoản 2 Điều 23', exact=True))
                    expect(related.get_by_text('Có khả năng bị ảnh hưởng', exact=True)).to_be_visible()
                    expect(related.get_by_text('S mô phỏng', exact=True)).to_be_visible()
                    if scenario == 'complete':
                        evidence = related.get_by_text('Mở bằng chứng · B sử dụng nội dung đó ra sao', exact=True)
                        evidence.click()
                        expect(evidence.locator('..').get_by_text(
                            'B · 21/2021/NĐ-CP · Khoản 2 Điều 23 · block:121', exact=True)).to_be_visible()
                    else:
                        expect(related.get_by_text('Cần kiểm tra', exact=True)).to_be_visible()
                        related.get_by_text('Mở nguồn hiện có', exact=True).click()
                        expect(related.get_by_text('V1 · 99/2022/NĐ-CP · Điểm a khoản 1 Điều 6 · block:60')).to_be_visible()
                    if record:
                        related.scroll_into_view_if_needed()
                        page.wait_for_timeout(1600)
                    results.append(dict(scenario=scenario, state=impact['explanation']['state'],
                                        issue=impact['explanation']['issue'], rule_status=impact['status']))
            assert [item['issue'] for item in results] == [None, 'INDIRECT_INSUFFICIENT_EVIDENCE', 'LLM_PROVIDER_ERROR']
            assert not errors, errors
            context.close()
            if record:
                video.save_as(output / 'rg04-ui-8002.webm')
        finally:
            browser.close()
    metadata = dict(
        commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        port=port, simulated_s=True, model='mock and simulated HTTP failure', results=results,
        source_sha256={path.name: sha256(path.read_bytes()).hexdigest()
                       for path in (source, fixture.base_path, fixture.b_path)},
    )
    (output / 'run.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--record', action='store_true')
    parser.add_argument('--channel')
    args = parser.parse_args()
    run(args.output_dir, args.port, args.record, args.channel)
