"""Exercise and optionally record RG-04 explanations on the S report UI."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from playwright.sync_api import expect, sync_playwright

from backend.app.change_analysis.semantic_provider import SemanticModel
from backend.shared_demo import create_app
from test.ci.web_smoke import serve_app
from test.context_suite.indirect_fixture import RG04, ROOT, TwoOperations


def submit_report(page, url, source, v1, target):
    page.goto(url)
    # A prior analysis may be restored on navigation. Playwright can set files
    # on a disabled input, but choose() deliberately ignores input while busy.
    expect(page.locator('#compare-form')).to_have_attribute('aria-busy', 'false', timeout=15000)
    expect(page.locator('#s-file')).to_be_enabled()
    page.locator('#s-file').set_input_files(source)
    expect(page.locator('#s-list')).to_contain_text(source.name)
    page.get_by_role('button', name='Tìm văn bản gốc', exact=True).click()
    with page.expect_response(lambda response: response.request.method == 'POST'
                              and '/targets/' in response.url) as posted:
        page.get_by_label(f'Bổ sung V1 cho {target}', exact=True).set_input_files(v1)
    expect(page.get_by_role('heading', name='Báo cáo đối chiếu')).to_be_visible(timeout=15000)
    page.locator('#step-tab-conclusion').click()
    return posted.value.json()['indirect_impacts']


def check_jump_lands_on_its_operation(page, impact):
    """The jump must open the card of this statement's own operation, not the first card."""
    page.locator('section.indirect-impact .jump-diff-btn').first.click()
    assert_only_card(page, impact['amendment_id'])
    page.locator('#step-tab-conclusion').click()


def assert_only_card(page, amendment_id):
    highlighted = page.locator('#report-items article.result-card.jump-highlight')
    expect(highlighted).to_have_count(1)
    assert highlighted.get_attribute('data-amendment-id') == amendment_id, (
        highlighted.get_attribute('data-amendment-id'), amendment_id)
    expect(page.locator('#step-notice')).to_be_hidden()


def check_two_operations_of_one_instruction(page, output, port, record):
    """One instruction, two operations on one target: each conclusion opens its own card.

    The statements share instruction_id and target_id, so only the operation id
    tells them apart; the second statement must open the second card.
    """
    fixture = TwoOperations()
    source = output / 'mot-chi-dan-hai-thao-tac.docx'
    output.mkdir(parents=True, exist_ok=True)
    source.write_bytes(fixture.amendment)
    app = create_app(settings={}, runtime=output, impact_evaluator=fixture,
                     impact_model=SemanticModel(mode='LLM_MOCK'))
    with patch('backend.shared_demo.load_catalog', return_value=[]), serve_app(app, port) as url:
        impacts = submit_report(page, url, source, fixture.base_path, '99/2022/NĐ-CP')
        assert len(impacts) == 2, impacts
        assert len({impact['instruction_id'] for impact in impacts}) == 1, impacts
        assert len({impact['target_id'] for impact in impacts}) == 1, impacts
        ordered = [impact['amendment_id'] for impact in impacts]
        assert len(set(ordered)) == 2, ordered
        statements = page.locator('.indirect-conclusion .conclusion-statement')
        expect(statements).to_have_count(2)
        for index in (1, 0):
            statements.nth(index).locator('.jump-diff-btn').click()
            assert_only_card(page, ordered[index])
            if record:
                page.wait_for_timeout(900)
            page.locator('#step-tab-conclusion').click()
    return dict(instruction_id=impacts[0]['instruction_id'], operations=ordered,
                locators=list(fixture.LOCATORS))


def check_rule_directions(page, fixture, source, reverse_source, output, port, record):
    graph = SimpleNamespace(corpus_binding=None, summary={}, overview={'nodes': [], 'edges': []},
                            rule_edges=[fixture.edge])
    app = create_app(settings={}, runtime=output, knowledge_results=output,
                     impact_model=SemanticModel(mode='LLM_MOCK'))
    results = []
    with patch('backend.shared_demo.load_catalog', return_value=[]), patch(
            'backend.shared_demo.DocumentGraphView', return_value=graph), serve_app(app, port) as url:
        for document, v1, target, other, purpose, heading, chosen_ref, status, label in [
            (source, fixture.base_path, '99/2022/NĐ-CP', '21/2021/NĐ-CP', 'B_USAGE',
             'B sử dụng nội dung đó ra sao', 'block:121', 'POTENTIALLY_AFFECTED',
             'Có khả năng bị ảnh hưởng'),
            (reverse_source, fixture.b_path, '21/2021/NĐ-CP', '99/2022/NĐ-CP', 'B_REFERENCE',
             'Căn cứ đối chiếu · Quy định xác định mốc', 'block:60', 'NEEDS_REVIEW',
             'Quy tắc yêu cầu rà soát'),
        ]:
            impact, = submit_report(page, url, document, v1, target)
            assert impact['status'] == status
            assert impact['related_provision']['number'] == other
            endpoint = fixture.edge['source' if purpose == 'B_REFERENCE' else 'target']
            source_window, = [entry for entry in impact['evidence'] if entry['purpose'] == purpose]
            assert source_window['source_ref'] == chosen_ref
            assert source_window['quote'] == endpoint['values']['semantic_role']['value']
            related = page.locator('section.indirect-impact')
            expect(related.get_by_role('heading', name=other, exact=False)).to_be_visible()
            expect(related.get_by_text(label, exact=True)).to_be_visible()
            evidence = related.get_by_text('Mở bằng chứng · ' + heading, exact=True)
            evidence.click()
            pane = evidence.locator('..')
            expect(pane.locator('p.source')).to_contain_text(other)
            expect(pane.locator('p.source')).to_contain_text(chosen_ref)
            expect(pane.locator('blockquote')).to_have_text(source_window['quote'])
            conclusion = page.locator('.indirect-conclusion')
            if purpose == 'B_REFERENCE':
                expect(related.get_by_role('heading', name='B sử dụng nội dung đó ra sao')).to_have_count(0)
                expect(conclusion).to_contain_text('1 nhận định cần rà soát')
                expect(conclusion.get_by_text('Mở bằng chứng kết luận', exact=True)).to_have_count(0)
            else:
                summary_evidence = conclusion.get_by_text('Mở bằng chứng kết luận', exact=True)
                summary_evidence.click()
                expect(summary_evidence.locator('..').get_by_text(source_window['quote'], exact=True)).to_be_visible()
            check_jump_lands_on_its_operation(page, impact)
            if record:
                page.wait_for_timeout(1200)
            results.append(dict(target=target, related=other, source_ref=chosen_ref, purpose=purpose, rule_status=status))
    return results


def run(output, port, record, channel):
    output.mkdir(parents=True, exist_ok=True)
    source = output / 'rg04-s-mo-phong.docx'
    fixture = RG04()
    source.write_bytes(fixture.amendment)
    reverse_source = output / 'rg04-s-mo-phong-nguoc.docx'
    reverse_source.write_bytes(fixture.reverse_amendment())
    results = []
    with TemporaryDirectory(prefix='hci_rg04_') as temporary, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, slow_mo=350 if record else 0)
        context = browser.new_context(viewport={'width': 1280, 'height': 850},
                                      record_video_dir=Path(temporary) if record else None)
        page = context.new_page()
        video = page.video
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('response', lambda response: errors.append(f'HTTP 500: {response.url}')
                if response.status == 500 else None)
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
                    impact, = submit_report(page, url, source, fixture.base_path, '99/2022/NĐ-CP')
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
            directions = check_rule_directions(page, fixture, source, reverse_source,
                                               Path(temporary) / 'rules', port, record)
            two_operations = check_two_operations_of_one_instruction(
                page, Path(temporary) / 'two-operations', port, record)
            assert not errors, errors
            context.close()
            if record:
                video.save_as(output / 'rg04-ui-8002.webm')
        finally:
            browser.close()
    metadata = dict(
        commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        port=port, simulated_s=True, model='mock and simulated HTTP failure', results=results, directions=directions,
        two_operations=two_operations,
        source_sha256={path.name: sha256(path.read_bytes()).hexdigest()
                       for path in (source, reverse_source, fixture.base_path, fixture.b_path)},
    )
    (output / 'run.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(results=results, directions=directions, two_operations=two_operations)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--record', action='store_true')
    parser.add_argument('--channel')
    args = parser.parse_args()
    run(args.output_dir, args.port, args.record, args.channel)
