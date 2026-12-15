import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import quote

import httpx
from fastapi.testclient import TestClient

from backend.app.change_analysis.semantic_provider import SemanticModel
from backend.shared_demo import create_app
from test.context_suite.indirect_fixture import RG04


HTTP_MODEL = SemanticModel(mode='LLM_LIVE', provider='openai', model='test-only', key='test-only')
VALID_ANSWER = dict(instruction='s-instruction', before='v1-before', after='s-after', usage='b-usage')


def model_response(answer):
    return httpx.Response(200, json={'choices': [
        {'finish_reason': 'stop', 'message': {'content': json.dumps(answer)}}]})


class IndirectExplanationTests(unittest.TestCase):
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

    def test_source_bound_explanation_and_rule_fallbacks(self):
        for case, answer, missing_b, expected in [
            ('complete', model_response(VALID_ANSWER), False, None),
            ('missing', None, True, 'INDIRECT_INSUFFICIENT_EVIDENCE'),
            ('provider_error', httpx.Response(503), False, 'LLM_PROVIDER_ERROR'),
            ('outside_source', model_response({**VALID_ANSWER, 'usage': 'unknown'}), False,
             'INDIRECT_LLM_SOURCE_REJECTED'),
            ('extra_claim', model_response({**VALID_ANSWER, 'claim': 'Văn bản B đã hết hiệu lực.'}),
             False, 'INDIRECT_LLM_SOURCE_REJECTED'),
        ]:
            with self.subTest(case=case), TemporaryDirectory() as runtime:
                fixture = RG04(missing_b=missing_b)
                requests = []

                def respond(request):
                    requests.append(json.loads(request.content))
                    return answer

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
                    self.assertEqual(len(requests), 0 if missing_b else 1)
                    if requests:
                        self.assertNotIn('block_text', requests[0]['messages'][1]['content'])
                    explanation = impact['explanation']
                    self.assertEqual(explanation['issue'], expected)
                    if expected:
                        self.assertEqual(explanation['state'], 'NEEDS_REVIEW')
                        self.assertEqual(explanation['points'], [])
                        self.assertTrue(impact['reason'])
                    else:
                        self.assertEqual(explanation['state'], 'EXPLAINED')
                        self.assertEqual([point['kind'] for point in explanation['points']],
                                         ['DIRECT_CHANGE', 'B_USAGE', 'RULE_BASIS'])
                        self.assertTrue(all(ref in evidence for point in explanation['points']
                                            for ref in point['evidence_ids']))
                        self.assertIn('Sổ địa chính', explanation['points'][0]['text'])
                        self.assertIn('Cơ sở dữ liệu', explanation['points'][0]['text'])
                    self.assertEqual(client.get(url).json(), report)
