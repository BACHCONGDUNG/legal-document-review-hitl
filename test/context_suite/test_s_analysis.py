"""S reports keep target failures and source bindings scoped to one analysis."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import quote

from fastapi.testclient import TestClient

from backend.app.document_processing.target_lookup import Candidate
from backend.shared_demo import ROOT, create_app


class SAnalysisTests(unittest.TestCase):
    def test_real_two_target_run_keeps_result_after_failed_retry(self):
        raw = ROOT / 'data/raw/case_10'
        corpus = ROOT / 'data/legal-dataset-study/data/lightrag'
        source = raw / '08_2014_TT-BTP.docx'
        paths = [raw / '05_2011_TT-BTP.docx', corpus / '22_2010_TT-BTP-25860.docx']
        entries = [
            Candidate(number, path, sha256(path.read_bytes()).hexdigest(), '', '',
                      'test catalog', 'Historical version unverified')
            for number, path in zip(('05/2011/TT-BTP', '22/2010/TT-BTP'), paths)
        ]

        def file(path):
            return path.name, path.read_bytes()

        with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=entries):
            with TestClient(create_app(settings={}, runtime=Path(runtime))) as client:
                initial = client.post('/api/demo/analyses', files={'doc_s': file(source)})
                self.assertEqual(initial.status_code, 200, initial.text[:500])
                report = initial.json()
                url = '/api/demo/analyses/' + report['analysis_id']
                self.assertEqual(report['coverage']['targets_with_diff'], 0)
                self.assertEqual(report['coverage']['indirect_analysis'], 'NOT_RUN')
                self.assertIsNone(report['indirect_impacts'])
                self.assertEqual({item['reason'] for item in report['unresolved_amendments']},
                                 {'V1_SELECTION_REQUIRED'})
                self.assertEqual(len(report['effect_info']), 2)

                def submit(entry, base, amendment=source):
                    response = client.post(url + '/targets/' + quote(entry.number, safe=''),
                                           data={'candidate_id': entry.id},
                                           files={'doc_s': file(amendment), 'doc_v1': file(base)})
                    self.assertEqual(response.status_code, 200, response.text[:500])
                    return response.json()

                first = submit(entries[0], paths[0])
                self.assertEqual(first['coverage']['targets_with_diff'], 1)
                self.assertEqual(first['targets'][0]['source_bindings']['v1']['content_sha256'],
                                 entries[0].digest)
                self.assertEqual(first['targets'][0]['source_bindings']['s'], report['amendment_document'])
                first_comparison = first['targets'][0]['report']['comparison_id']
                first_links = first['targets'][0]['instruction_results']
                self.assertTrue(any(len(ids) == 3 for ids in first_links.values()))

                wrong = submit(entries[1], paths[0])
                self.assertEqual(wrong['errors'][0]['code'], 'V1_CANDIDATE_CHANGED')
                self.assertEqual(wrong['targets'][0]['report']['comparison_id'], first_comparison)
                swapped_s = submit(entries[0], paths[0], amendment=paths[1])
                self.assertEqual(swapped_s['errors'][0]['code'], 'ANALYSIS_SOURCE_MISMATCH')
                self.assertEqual(swapped_s['targets'][0]['report']['comparison_id'], first_comparison)

                final = submit(entries[1], paths[1])
                self.assertEqual(final['analysis_id'], report['analysis_id'])
                self.assertEqual(final['corpus_snapshot_id'], report['corpus_snapshot_id'])
                self.assertEqual(final['targets'][0]['report']['comparison_id'], first_comparison)
                self.assertIsNotNone(final['targets'][1]['report'])
                self.assertEqual(final['targets'][1]['source_bindings']['v1']['content_sha256'],
                                 entries[1].digest)
                self.assertEqual(final['status'], 'PARTIAL')
                self.assertEqual(client.get(url).json(), final)
                self.assertFalse(any(entry['target_id'] == entries[1].number for entry in final['errors']))
                self.assertEqual(client.get('/api/demo/analyses/unknown').status_code, 404)


if __name__ == '__main__':
    unittest.main()
