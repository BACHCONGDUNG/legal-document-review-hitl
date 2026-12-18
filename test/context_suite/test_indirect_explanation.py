import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import quote

import httpx
from fastapi.testclient import TestClient

from backend.app.change_analysis.indirect_conclusion import conclude_indirect_impacts
from backend.app.change_analysis.indirect_explanation import changed_window, rule_source_windows
from backend.app.change_analysis.semantic_provider import SemanticModel
from backend.shared_demo import create_app
from test.context_suite.indirect_fixture import RG04


HTTP_MODEL = SemanticModel(mode='LLM_LIVE', provider='openai', model='test-only', key='test-only')
def model_response(answer):
    return httpx.Response(200, json={'choices': [
        {'finish_reason': 'stop', 'message': {'content': json.dumps(answer)}}]})


class IndirectExplanationTests(unittest.TestCase):
    def test_conclusion_scopes_evidence_for_each_target(self):
        impacts = [
            dict(target_id=f'A{index}', instruction_id='s:block:4',
                 related_provision=dict(number=f'B{index}', locator='Điều 2'),
                 verification=dict(state='VERIFIED', status='POTENTIALLY_AFFECTED'),
                 explanation=dict(points=[dict(kind='RULE_BASIS', text=f'Căn cứ {index}', evidence_ids=['b-usage'])]),
                 evidence=[dict(id='b-usage', quote=f'Nguồn {index}')])
            for index in (1, 2)
        ]
        result = conclude_indirect_impacts(
            impacts, HTTP_MODEL, monotonic() + 5, transport=httpx.MockTransport(
                lambda _: model_response({'claim_ids': ['claim-2', 'unknown', 'claim-1']})))
        self.assertEqual([row['target_id'] for row in result['statements']], ['A2', 'A1'])
        self.assertEqual([row['evidence_ids'] for row in result['statements']],
                         [['claim-2:b-usage'], ['claim-1:b-usage']])
        self.assertEqual([row['evidence'][0]['quote'] for row in result['statements']], ['Nguồn 2', 'Nguồn 1'])

    def test_expired_summary_deadline_keeps_verified_indirect_claim(self):
        impact = dict(target_id='A1', instruction_id='s:block:4',
                      related_provision=dict(number='B1', locator='Điều 2'),
                      verification=dict(state='VERIFIED', status='POTENTIALLY_AFFECTED'),
                      explanation=dict(points=[dict(kind='RULE_BASIS', text='Căn cứ', evidence_ids=['b-usage'])]),
                      evidence=[dict(id='b-usage', quote='Nguồn')])
        with patch.object(SemanticModel, 'request') as request:
            result = conclude_indirect_impacts([impact], HTTP_MODEL, monotonic() - 1)
        request.assert_not_called()
        self.assertEqual(result['state'], 'FALLBACK')
        self.assertEqual(result['issue'], 'LLM_BUDGET_EXHAUSTED')
        self.assertEqual(result['statements'][0]['target_id'], 'A1')

    def test_two_operations_of_one_instruction_keep_separate_statements(self):
        """One instruction can hold several operations on a target, so each claim names its own."""
        impacts = [
            dict(target_id='A1', instruction_id='s:block:4', amendment_id=f's:amendment_{index}',
                 related_provision=dict(number=f'B{index}', locator='Điều 2'),
                 verification=dict(state='VERIFIED', status='POTENTIALLY_AFFECTED'),
                 explanation=dict(points=[dict(kind='RULE_BASIS', text=f'Căn cứ {index}', evidence_ids=['b-usage'])]),
                 evidence=[dict(id='b-usage', quote=f'Nguồn {index}')])
            for index in (1, 2)
        ]
        result = conclude_indirect_impacts(
            impacts, HTTP_MODEL, monotonic() + 5, transport=httpx.MockTransport(
                lambda _: model_response({'claim_ids': ['claim-2', 'claim-1']})))
        # Same instruction and same target on both, so only the operation tells them apart.
        self.assertEqual([row['instruction_id'] for row in result['statements']], ['s:block:4', 's:block:4'])
        self.assertEqual([row['target_id'] for row in result['statements']], ['A1', 'A1'])
        self.assertEqual([row['amendment_id'] for row in result['statements']],
                         ['s:amendment_2', 's:amendment_1'])

    def test_two_impacts_on_one_operation_keep_their_own_basis(self):
        impacts = [
            dict(id=f'impact-{index}', target_id='A1', instruction_id='s:block:4',
                 amendment_id='s:amendment_1', impact_basis=basis,
                 related_provision=dict(number=f'B{index}', locator='Điều 2'),
                 verification=dict(state='VERIFIED', status='POTENTIALLY_AFFECTED'),
                 explanation=dict(points=[dict(kind='RULE_BASIS', text=basis, evidence_ids=['b-usage'])]),
                 evidence=[dict(id='b-usage', quote=f'Nguồn {index}')])
            for index, basis in enumerate(('RULE_VERIFIED', 'CITATION_SECTION_MEANING_CHANGED'), 1)
        ]
        result = conclude_indirect_impacts(
            impacts, HTTP_MODEL, monotonic() + 5, transport=httpx.MockTransport(
                lambda _: model_response({'claim_ids': ['claim-2', 'claim-1']})))
        self.assertEqual([(row['impact_id'], row['impact_basis']) for row in result['statements']],
                         [('impact-2', 'CITATION_SECTION_MEANING_CHANGED'), ('impact-1', 'RULE_VERIFIED')])

    def test_configured_rule_edges_flow_into_explanation_without_replacing_rule_fields(self):
        fixture = RG04()
        graph = SimpleNamespace(corpus_binding=None, summary={}, rule_edges=[fixture.edge])
        with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=[]), patch(
                'backend.shared_demo.DocumentGraphView', return_value=graph):
            path = Path(runtime)
            app = create_app(settings={}, runtime=path, knowledge_results=path,
                             impact_model=SemanticModel(mode='LLM_MOCK'))
            with TestClient(app) as client:
                source = ('rg04-s-mo-phong.docx', fixture.amendment)
                initial = client.post('/api/demo/analyses', files={'doc_s': source}).json()
                url = f"/api/demo/analyses/{initial['analysis_id']}"
                report = client.post(url + '/targets/' + quote('99/2022/NĐ-CP', safe=''), files={
                    'doc_s': source, 'doc_v1': (fixture.base_path.name, fixture.base_path.read_bytes())}).json()
                impact, = report['indirect_impacts']
                self.assertEqual(impact['status'], 'POTENTIALLY_AFFECTED')
                self.assertEqual(impact['rule_id'], fixture.edge['rule_id'])
                self.assertEqual(impact['related_provision']['source_ref'], 'block:121')
                self.assertEqual(impact['role_before']['code'], 'sets_registration_time')
                self.assertEqual(impact['explanation']['state'], 'EXPLAINED')
                usage, = [item for item in impact['evidence'] if item['purpose'] == 'B_USAGE']
                self.assertEqual((usage['document_id'], usage['source_ref']), ('dataset:147004', 'block:121'))
                self.assertEqual(usage['quote'], fixture.edge['target']['values']['semantic_role']['value'])
                self.assertEqual(report['indirect_summary']['by_status'], {'POTENTIALLY_AFFECTED': 1})
                self.assertEqual(report['indirect_conclusion']['state'], 'SUMMARIZED')
                self.assertEqual(len(report['indirect_conclusion']['statements']), 1)
                self.assertEqual(client.get(url).json(), report)

                source = ('rg04-s-mo-phong-nguoc.docx', fixture.reverse_amendment())
                initial = client.post('/api/demo/analyses', files={'doc_s': source}).json()
                url = f"/api/demo/analyses/{initial['analysis_id']}"
                report = client.post(url + '/targets/' + quote('21/2021/NĐ-CP', safe=''), files={
                    'doc_s': source, 'doc_v1': (fixture.b_path.name, fixture.b_path.read_bytes())}).json()
                impact, = report['indirect_impacts']
                self.assertEqual(impact['status'], 'NEEDS_REVIEW')
                self.assertEqual(impact['related_provision']['number'], '99/2022/NĐ-CP')
                selected, = [item for item in impact['evidence'] if item['purpose'] == 'B_REFERENCE']
                self.assertEqual((selected['document_id'], selected['source_ref']), ('dataset:159372', 'block:60'))
                self.assertEqual(selected['quote'], fixture.edge['source']['values']['semantic_role']['value'])
                self.assertEqual(impact['explanation']['state'], 'EXPLAINED')
                point, = [item for item in impact['explanation']['points'] if item['kind'] == 'B_REFERENCE']
                self.assertEqual(point['evidence_ids'], [selected['id']])
                self.assertNotIn('Quy định B sử dụng', point['text'])
                self.assertEqual(report['indirect_conclusion']['statements'], [])
                self.assertEqual(report['indirect_conclusion']['review_count'], 1)

    def test_source_bound_explanation_and_rule_fallbacks(self):
        for case, overrides, expected in [
            ('complete', {}, None),
            ('single_claim_array', {}, None),
            ('missing', {}, 'INDIRECT_INSUFFICIENT_EVIDENCE'),
            ('provider_error', {}, 'LLM_PROVIDER_ERROR'),
            ('outside_source', {'usage': 'unknown'}, 'INDIRECT_LLM_SOURCE_REJECTED'),
            ('bad_quote', {'b_quote': 'Văn bản B đã hết hiệu lực.'}, 'INDIRECT_LLM_SOURCE_REJECTED'),
            ('bad_quote_in_array', {'b_quote': 'Văn bản B đã hết hiệu lực.'}, 'INDIRECT_LLM_SOURCE_REJECTED'),
            ('multiple_claims', {}, 'INDIRECT_LLM_SOURCE_REJECTED'),
            ('wrong_relation', {'relation': 'SETS_EVENT_FOR_A'}, 'INDIRECT_CANDIDATE_DISAGREEMENT'),
            ('wrong_status', {'status': 'NO_IMPACT_SHOWN'}, 'INDIRECT_CANDIDATE_DISAGREEMENT'),
            ('no_overlap', {'touches_change': False}, 'INDIRECT_CANDIDATE_DISAGREEMENT'),
            ('extra_claim', {'claim': 'Văn bản B đã hết hiệu lực.'}, 'INDIRECT_LLM_SOURCE_REJECTED'),
            ('bad_summary', {}, None),
        ]:
            with self.subTest(case=case), TemporaryDirectory() as runtime:
                missing_b = case == 'missing'
                fixture = RG04(missing_b=missing_b)
                requests = []

                def respond(request):
                    payload = json.loads(json.loads(request.content)['messages'][1]['content'])
                    requests.append(payload)
                    if isinstance(payload, list):
                        if case == 'bad_summary':
                            return model_response({'claim_ids': [], 'text': 'Văn bản B đã hết hiệu lực.'})
                        return model_response({'claim_ids': ['unknown', 'claim-1', 'claim-1']})
                    if case == 'provider_error':
                        return httpx.Response(503)
                    sources = {item['purpose']: item for item in payload['evidence']}
                    selection = dict(
                        instruction=sources['S_INSTRUCTION']['id'], before=sources['V1_BEFORE']['id'],
                        after=sources['S_AFTER']['id'], usage=sources['B_USAGE']['id'],
                        a_before_quote=sources['V1_BEFORE']['quote'], a_after_quote=sources['S_AFTER']['quote'],
                        b_quote=sources['B_USAGE']['quote'], relation='USES_A', touches_change=True,
                        status='POTENTIALLY_AFFECTED',
                    ) | overrides
                    if case in {'single_claim_array', 'bad_quote_in_array'}:
                        return model_response([selection])
                    if case == 'multiple_claims':
                        return model_response([selection, selection])
                    return model_response(selection)

                app = create_app(settings={}, runtime=Path(runtime), impact_evaluator=fixture,
                                 impact_model=HTTP_MODEL, impact_transport=httpx.MockTransport(respond))
                with patch('backend.shared_demo.load_catalog', return_value=[]), TestClient(app) as client:
                    source = ('rg04-s-mo-phong.docx', fixture.amendment)
                    initial = client.post('/api/demo/analyses', files={'doc_s': source}).json()
                    url = f"/api/demo/analyses/{initial['analysis_id']}"
                    self.assertIsNone(initial['indirect_impacts'])
                    response = client.post(url + '/targets/' + quote('99/2022/NĐ-CP', safe=''), files={
                        'doc_s': source, 'doc_v1': (fixture.base_path.name, fixture.base_path.read_bytes())})
                    report = response.json()
                    self.assertEqual(report['errors'], [])
                    self.assertEqual(report['coverage']['targets_with_diff'], 1)
                    impact, = report['indirect_impacts']
                    self.assertEqual(impact['status'], 'POTENTIALLY_AFFECTED')
                    self.assertTrue(impact['simulated_s'])
                    self.assertEqual(impact['related_provision']['document_id'], 'dataset:147004')
                    self.assertIn(impact['instruction_id'], report['targets'][0]['instruction_results'])
                    evidence = {source['id']: source for source in impact['evidence']}
                    self.assertNotIn('block_text', impact['evidence'][0])
                    self.assertEqual(len(evidence), 3 if missing_b else 4)
                    explanation = impact['explanation']
                    self.assertEqual(explanation['issue'], expected)
                    # The explanation call is retried once when the provider answers 503.
                    attempts = 2 if expected is None else (0 if missing_b else 1)
                    self.assertEqual(len(requests), 2 if case == 'provider_error' else attempts)
                    if requests:
                        self.assertNotIn('block_text', requests[0]['evidence'][0])
                    if expected:
                        self.assertEqual(explanation['state'], 'NEEDS_REVIEW')
                        self.assertEqual(explanation['points'], [])
                        self.assertTrue(impact['reason'])
                        self.assertEqual(impact['verification']['status'], 'NEEDS_REVIEW')
                        self.assertEqual(report['indirect_conclusion']['statements'], [])
                    else:
                        self.assertEqual(explanation['state'], 'EXPLAINED')
                        self.assertEqual([point['kind'] for point in explanation['points']],
                                         ['DIRECT_CHANGE', 'B_USAGE', 'RULE_BASIS'])
                        self.assertTrue(all(ref in evidence for point in explanation['points']
                                            for ref in point['evidence_ids']))
                        self.assertIn('Sổ địa chính', explanation['points'][0]['text'])
                        self.assertIn('Cơ sở dữ liệu', explanation['points'][0]['text'])
                        conclusion = report['indirect_conclusion']
                        self.assertEqual(conclusion['state'], 'FALLBACK' if case == 'bad_summary' else 'SUMMARIZED')
                        statement, = conclusion['statements']
                        self.assertEqual(statement['claim_id'], 'claim-1')
                        self.assertNotIn('đã hết hiệu lực', statement['text'])
                        self.assertEqual(statement['evidence_ids'], [item['id'] for item in statement['evidence']])
                    self.assertEqual(client.get(url).json(), report)


class CitationWindowTests(unittest.TestCase):
    """A citation edge names no role, so the window is cut back to the changed sentences."""

    UNIT = ('1. Người yêu cầu đăng ký nộp hồ sơ bằng bản giấy. '
            '2. Cơ quan đăng ký tiếp nhận hồ sơ trong thời hạn 30 ngày. '
            '3. Phí đăng ký nộp theo quy định của Bộ Tài chính.')

    def test_only_the_sentences_the_diff_touches_become_the_window(self):
        start = self.UNIT.index('30 ngày')
        window = changed_window(self.UNIT, [dict(old_start=start, old_end=start + len('30 ngày'))], 'old')
        self.assertEqual(window, '2. Cơ quan đăng ký tiếp nhận hồ sơ trong thời hạn 30 ngày.')

    def test_a_passage_that_reads_twice_is_never_cut(self):
        text = 'Hồ sơ nộp trong 30 ngày. Hồ sơ nộp trong 30 ngày.'
        self.assertEqual(changed_window(text, [dict(old_start=16, old_end=23)], 'old'), text)

    def test_the_whole_unit_stands_when_there_is_nothing_to_cut_by(self):
        self.assertEqual(changed_window(self.UNIT, [], 'old'), self.UNIT)
        self.assertEqual(changed_window(self.UNIT, [dict(old_start=0, old_end=9999)], 'old'), self.UNIT)

    def source_windows(self, after_unit):
        refs = ['block:7']
        amendment = dict(
            instruction=dict(source_refs=['block:3'], quote='Sửa đổi khoản 2 Điều 5 như sau:'),
            target_locator='Điều 5 / khoản 2', before_text=self.UNIT, after_text=after_unit,
            evidence=[dict(document_id='v1', source_refs=refs, quote=self.UNIT),
                      dict(document_id='s', source_refs=refs, quote=after_unit)])
        blocks = {'s': {'block:3': 'Sửa đổi khoản 2 Điều 5 như sau:', 'block:7': after_unit},
                  'v1': {'block:7': self.UNIT}}
        bindings = {key: dict(content_sha256='0' * 64) for key in ('s', 'v1')}
        changed = self.UNIT.index('30 ngày')
        diff = dict(changes=[dict(old_start=changed, old_end=changed + len('30 ngày'),
                                 new_start=changed, new_end=changed + len('15 ngày'))])
        return {source.purpose: source for source in rule_source_windows(
            dict(related_provision=None), amendment, blocks, bindings, {}, diff)}

    def test_both_sides_of_a_citation_change_carry_the_changed_sentence_only(self):
        after = self.UNIT.replace('30 ngày', '15 ngày')
        windows = self.source_windows(after)
        self.assertEqual(windows['V1_BEFORE'].quote,
                         '2. Cơ quan đăng ký tiếp nhận hồ sơ trong thời hạn 30 ngày.')
        self.assertEqual(windows['S_AFTER'].quote,
                         '2. Cơ quan đăng ký tiếp nhận hồ sơ trong thời hạn 15 ngày.')
        # The window still reads inside the block it came from, so evidence stays checkable.
        for window in windows.values():
            self.assertIn(window.quote, window.block_text)
