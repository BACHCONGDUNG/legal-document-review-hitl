"""S reports keep target failures and source bindings scoped to one analysis."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import quote

from fastapi.testclient import TestClient

from backend.app.context.shared_service import SharedContextService
from backend.app.document_processing.target_lookup import Candidate
from backend.app.s_analysis import catalog_snapshot
from backend.shared_demo import ROOT, create_app
from test.context_suite.test_shared_demo import DoubleOwnedServer, SETTINGS
from test.demo_suite.test_web_demo import docx


class SAnalysisTests(unittest.TestCase):
    def test_explicit_unrecognized_issuer_cannot_be_treated_as_an_omission(self):
        number = '01/2020/TT-BKHCN'
        v1 = docx('BỘ TÀI CHÍNH', f'Số: {number}', 'Hà Nội, ngày 01 tháng 02 năm 2020',
                  'THÔNG TƯ', 'Điều 2. Thời hạn là 30 ngày.')
        with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=[]):
            with TestClient(create_app(settings={}, runtime=Path(runtime))) as client:
                for suffix, expected_status in [
                    (' của Bộ Khoa học và Công nghệ', 'UNVERIFIED'),
                    (' của Bộ trưởng Bộ Khoa học và Công nghệ', 'UNVERIFIED'),
                    (' do Ủy ban chuyên ngành ban hành', 'UNVERIFIED'),
                    (' được ban hành bởi Bộ Chuyển đổi số', 'UNVERIFIED'),
                    ('', 'NOT_STATED'),
                ]:
                    with self.subTest(cited_issuer=suffix):
                        s = docx(f'Điều 1. Sửa đổi một số điều của Thông tư số {number} ngày 01/02/2020{suffix}',
                                 'Thay cụm từ “30 ngày” bằng “15 ngày” tại Điều 2.')
                        files = {'doc_s': ('s.docx', s), 'doc_v1': ('v1.docx', v1)}
                        initial = client.post('/api/demo/analyses', files={'doc_s': files['doc_s']}).json()
                        self.assertEqual(initial['targets'][0]['cited_issuer_status'], expected_status)
                        self.assertEqual(initial['unresolved_amendments'][0]['reason'],
                                         'V1_ISSUER_UNVERIFIED' if suffix else 'MISSING_V1')
                        endpoint = f"/api/demo/analyses/{initial['analysis_id']}/targets/{quote(number, safe='')}"
                        result = client.post(endpoint, files=files).json()
                        if suffix:
                            self.assertEqual(result['errors'][0]['code'], 'V1_ISSUER_UNVERIFIED')
                            self.assertIn('Cần làm rõ cơ quan', result['errors'][0]['message'])
                            self.assertIsNone(result['targets'][0]['report'])
                            self.assertEqual(result['coverage']['targets_with_diff'], 0)
                            pair = client.post('/api/compare', files=files)
                            self.assertEqual(pair.json()['detail']['code'], 'V1_ISSUER_UNVERIFIED')
                        else:
                            self.assertEqual(result['errors'], [])
                            self.assertEqual(result['coverage']['targets_with_diff'], 1)

    def test_catalog_refresh_records_lookup_saved_report_and_failed_retry_snapshots(self):
        number = '05/2011/TT-BTP'
        s = docx(f'Điều 1. Sửa đổi một số điều của Thông tư số {number}',
                 'Thay cụm từ “30 ngày” bằng “15 ngày” tại Điều 2.')
        v1 = docx('Điều 2. Thời hạn là 30 ngày.')
        with TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / 'data'
            data.mkdir()
            manifest = data / 'manifest.csv'
            source = data / 'original.docx'
            source.write_bytes(v1)
            entry = Candidate(number, source, sha256(v1).hexdigest(), '', '', '', '')
            inventories = {'added': [entry], 'removed': []}
            with patch('backend.shared_demo.load_catalog',
                       side_effect=lambda _: inventories.get(manifest.read_text(), []) if manifest.exists() else []):
                with TestClient(create_app(settings={}, snapshot_root=root, runtime=root / 'runtime')) as client:
                    files = {'doc_s': ('s.docx', s), 'doc_v1': (source.name, v1)}
                    initial = client.post('/api/demo/analyses', files={'doc_s': files['doc_s']}).json()
                    url = f"/api/demo/analyses/{initial['analysis_id']}"
                    endpoint = url + '/targets/' + quote(number, safe='')
                    self.assertEqual(initial['targets'][0]['lookup_status'], 'NEEDS_V1')
                    self.assertEqual(initial['lookup_catalog'], catalog_snapshot([]))
                    self.assertIsNone(initial['targets'][0]['latest_attempt'])

                    manifest.write_text('added')
                    accepted = client.post(endpoint, files=files).json()
                    target = accepted['targets'][0]
                    self.assertEqual(accepted['errors'], [])
                    self.assertEqual(accepted['coverage']['targets_with_diff'], 1)
                    self.assertEqual(accepted['lookup_catalog'], initial['lookup_catalog'])
                    self.assertEqual(accepted['corpus_snapshot_id'], initial['corpus_snapshot_id'])
                    self.assertEqual(accepted['coverage']['catalog_candidates'], 0)
                    self.assertEqual(target['selection']['validation_catalog'], catalog_snapshot([entry]))
                    self.assertEqual(target['latest_attempt']['validation_catalog'], catalog_snapshot([entry]))

                    manifest.write_text('removed')
                    retried = client.post(endpoint, files=files).json()
                    kept = retried['targets'][0]
                    self.assertEqual(retried['errors'][0]['code'], 'V1_IDENTITY_MISMATCH')
                    self.assertEqual(kept['latest_attempt']['validation_catalog'], catalog_snapshot([]))
                    self.assertEqual(kept['latest_attempt']['error'], kept['error'])
                    self.assertEqual(kept['selection'], target['selection'])
                    self.assertEqual(kept['report']['comparison_id'], target['report']['comparison_id'])
                    self.assertEqual(client.get(url).json(), retried)

    def test_upload_checks_central_authority_and_issuance_date(self):
        number = '05/2011/TT-BTP'
        with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=[]):
            with TestClient(create_app(settings={}, runtime=Path(runtime))) as client:
                for citation, issuer, date, code in [
                    (' của Bộ Tư pháp ngày 01 tháng 02 năm 2011', 'BỘ TÀI CHÍNH', '01 tháng 02 năm 2011', 'V1_IDENTITY_MISMATCH'),
                    (' của Bộ Tư pháp ngày 01 tháng 02 năm 2011', 'BỘ TƯ PHÁP', '02 tháng 02 năm 2011', 'V1_IDENTITY_MISMATCH'),
                    (' ngày 01 tháng 02 năm 2011', 'BỘ TƯ PHÁP', '', 'V1_IDENTITY_UNVERIFIED'),
                    ('', 'BỘ TƯ PHÁP', '05 tháng 06 năm 2015', 'V1_ISSUED_AFTER_S'),
                    (' của Bộ Tư pháp ngày 01 tháng 02 năm 2011', 'BỘ TƯ PHÁP', '01 tháng 02 năm 2011', None),
                ]:
                    with self.subTest(citation=citation, issuer=issuer, date=date):
                        s = docx('Hà Nội, ngày 01 tháng 01 năm 2014',
                                 f'Điều 1. Sửa đổi một số điều của Thông tư số {number}{citation}',
                                 'Sửa đổi Điều 2 theo quy định tại Thông tư số 02/2012/TT-BTC như sau:',
                                 '“Điều 2. Thời hạn là 15 ngày.”')
                        header_date = [f'Hà Nội, ngày {date}'] if date else []
                        v1 = docx(issuer, f'Số: {number}', *header_date, 'THÔNG TƯ',
                                  'Điều 2. Thời hạn là 30 ngày.')
                        files = {'doc_s': ('s.docx', s)}
                        initial = client.post('/api/demo/analyses', files=files).json()
                        self.assertEqual([item['target_id'] for item in initial['targets']], [number])
                        endpoint = f"/api/demo/analyses/{initial['analysis_id']}/targets/{quote(number, safe='')}"
                        # The misleading file name is irrelevant to identity.
                        result = client.post(endpoint, files={**files, 'doc_v1': ('02_2012_TT-BTC.docx', v1)}).json()
                        self.assertEqual([item['code'] for item in result['errors']], [code] if code else [])
                        if not code:
                            self.assertEqual(result['targets'][0]['source_bindings']['v1']['content_sha256'],
                                             sha256(v1).hexdigest())
                            self.assertFalse(result['targets'][0]['selection']['historical_version_verified'])

    def test_catalog_candidate_changed_after_selection_can_retry_with_upload(self):
        number = '05/2011/TT-BTP'
        s = docx(f'Điều 1. Sửa đổi một số điều của Thông tư số {number}',
                 'Thay cụm từ “30 ngày” bằng “15 ngày” tại Điều 2.')
        v1 = docx(f'Số: {number}', 'Điều 2. Thời hạn là 30 ngày.')
        with TemporaryDirectory() as runtime:
            source = Path(runtime) / 'v1.docx'
            source.write_bytes(v1)
            entry = Candidate(number, source, sha256(v1).hexdigest(), '', '', '', '')
            with patch('backend.shared_demo.load_catalog', return_value=[entry]):
                with TestClient(create_app(settings={}, runtime=Path(runtime))) as client:
                    files = {'doc_s': ('s.docx', s)}
                    initial = client.post('/api/demo/analyses', files=files).json()
                    endpoint = f"/api/demo/analyses/{initial['analysis_id']}/targets/{quote(number, safe='')}"
                    source.write_bytes(b'new source')
                    files['doc_v1'] = ('v1.docx', v1)
                    rejected = client.post(endpoint, files=files, data={'candidate_id': entry.id}).json()
                    self.assertEqual(rejected['errors'][0]['code'], 'V1_CANDIDATE_CHANGED')
                    accepted = client.post(endpoint, files=files).json()
                    self.assertEqual(accepted['coverage']['targets_with_diff'], 1)
                    self.assertEqual(accepted['errors'], [])

    def test_real_two_target_run_keeps_result_after_failed_retry(self):
        raw = ROOT / 'data/raw/case_10'
        corpus = ROOT / 'data/legal-dataset-study/data/lightrag'
        source = raw / '08_2014_TT-BTP.docx'
        paths = [raw / '05_2011_TT-BTP.docx', corpus / '22_2010_TT-BTP-25860.docx']
        entries = [
            Candidate(number, path, sha256(path.read_bytes()).hexdigest(), '', issued,
                      'acceptance catalog', 'Historical version unverified', issuing_body='Bộ Tư pháp')
            for number, path, issued in zip(('05/2011/TT-BTP', '22/2010/TT-BTP'), paths,
                                            ('2011-02-16', '2010-12-06'))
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

                preview = client.get('/api/demo/targets/candidates/' + entries[0].id + '/preview')
                self.assertEqual(preview.status_code, 200, preview.text[:300])
                self.assertEqual(preview.json()['number'], entries[0].number)
                self.assertTrue(preview.json()['blocks'])
                self.assertTrue(preview.json()['preview_available'])
                with patch('backend.shared_demo.read_docx_blocks', side_effect=ValueError('unreadable preview')):
                    unavailable = client.get('/api/demo/targets/candidates/' + entries[0].id + '/preview')
                self.assertEqual(unavailable.status_code, 200)
                self.assertFalse(unavailable.json()['preview_available'])
                self.assertEqual(unavailable.json()['code'], 'V1_PREVIEW_UNAVAILABLE')
                self.assertEqual(client.get('/api/demo/targets/candidates/' + entries[0].id).content,
                                 paths[0].read_bytes())
                self.assertEqual(client.get('/api/demo/targets/candidates/unknown/preview').status_code, 404)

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
                self.assertIsNone(swapped_s['targets'][0]['latest_attempt']['validation_catalog'])

                final = submit(entries[1], paths[1])
                self.assertEqual(final['analysis_id'], report['analysis_id'])
                self.assertEqual(final['corpus_snapshot_id'], report['corpus_snapshot_id'])
                self.assertEqual(final['targets'][0]['report']['comparison_id'], first_comparison)
                self.assertIsNotNone(final['targets'][1]['report'])
                self.assertEqual(final['targets'][1]['source_bindings']['v1']['content_sha256'],
                                 entries[1].digest)
                direct = final['direct_conclusion']
                self.assertEqual(direct['statistics']['targets_with_diff'], 2)
                self.assertEqual(direct['statistics']['compared'], 75)
                self.assertEqual(direct['statistics']['operations'], {'AMEND': 32, 'ADD': 29, 'REPEAL': 14})
                self.assertEqual(direct['pending_targets'], [])
                self.assertEqual(first['direct_conclusion']['pending_targets'][0]['target_id'], entries[1].number)
                for claim in direct['conclusion']['statements']:
                    target = next(t for t in final['targets'] if t['target_id'] == claim['target_id'])
                    self.assertTrue(any(row['amendment']['amendment_id'] == claim['amendment_id']
                                        for row in target['report']['results']))
                self.assertEqual(final['status'], 'PARTIAL')
                self.assertEqual(client.get(url).json(), final)
                self.assertFalse(any(entry['target_id'] == entries[1].number for entry in final['errors']))
                self.assertEqual(client.get('/api/demo/analyses/unknown').status_code, 404)


    def test_pdf_preview_without_optional_reader_keeps_verified_candidate_available(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / 'data'
            data.mkdir()
            path = data / 'candidate.pdf'
            payload = b'%PDF-1.4\n% test candidate'
            path.write_bytes(payload)
            candidate = Candidate('99/2022/NĐ-CP', path, sha256(payload).hexdigest(), '', '',
                                  'test catalog', 'Test version')
            with patch('backend.shared_demo.load_catalog', return_value=[candidate]), patch.dict(
                    'sys.modules', {'fitz': None}), TestClient(create_app(settings={}, snapshot_root=root,
                                                                        runtime=root / 'runtime')) as client:
                endpoint = '/api/demo/targets/candidates/' + candidate.id
                preview = client.get(endpoint + '/preview')
                self.assertEqual(preview.status_code, 200)
                self.assertFalse(preview.json()['preview_available'])
                self.assertEqual(client.get(endpoint).content, payload)
                path.write_bytes(payload + b'changed')
                self.assertEqual(client.get(endpoint + '/preview').status_code, 404)

    def test_same_number_targets_use_cited_authority_and_date_before_comparison(self):
        folder = ROOT / 'data/legal-dataset-study/data/lightrag'
        number = '55/2006/QĐ-UBND'
        entries = []
        for key, issuer, date in [(49067, 'UBND tỉnh Quảng Nam', '15/12/2006'),
                                   (56281, 'UBND tỉnh Quảng Ngãi', '22/09/2006')]:
            path = folder / f'55_2006_QĐ-UBND-{key}.docx'
            entries.append(Candidate(number, path, sha256(path.read_bytes()).hexdigest(),
                                     '', date, 'test catalog', 'History unverified', issuing_body=issuer))
        correct, wrong = entries
        with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=entries):
            with TestClient(create_app(settings={}, runtime=Path(runtime))) as client:
                for citation in [
                    ' của Ủy ban nhân dân tỉnh Quảng Nam',
                    ' ngày 15 tháng 12 năm 2006',
                    ' ngày 15 tháng 12 năm 2006 của UBND tỉnh Quảng Nam',
                ]:
                    with self.subTest(citation=citation):
                        s = docx(f'Điều 1. Sửa đổi một số điều của Quyết định số {number}{citation}',
                                 'Điều 1 được sửa đổi như sau:', '“Điều 1. Nội dung mới kiểm thử.”')
                        files = {'doc_s': ('s.docx', s)}
                        initial = client.post('/api/demo/analyses', files=files).json()
                        target, = initial['targets']
                        self.assertEqual([entry['id'] for entry in target['candidates']], [correct.id])
                        endpoint = f"/api/demo/analyses/{initial['analysis_id']}/targets/{quote(number, safe='')}"
                        wrong_files = {**files, 'doc_v1': (wrong.path.name, wrong.path.read_bytes())}
                        rejected = client.post(endpoint, files=wrong_files).json()
                        self.assertEqual(rejected['errors'][0]['code'], 'V1_IDENTITY_MISMATCH')
                        self.assertEqual(rejected['coverage']['targets_with_diff'], 0)
                        self.assertIsNone(rejected['targets'][0]['report'])

                        legacy = client.post('/api/compare', files=wrong_files)
                        self.assertEqual(legacy.status_code, 422)
                        self.assertEqual(legacy.json()['detail']['code'], 'V1_IDENTITY_MISMATCH')

                        accepted = client.post(endpoint, data={'candidate_id': correct.id},
                            files={**files, 'doc_v1': (correct.path.name, correct.path.read_bytes())}).json()
                        self.assertEqual(accepted['errors'], [])
                        self.assertEqual(accepted['coverage']['targets_with_diff'], 1)
                        self.assertEqual(accepted['targets'][0]['source_bindings']['v1']['content_sha256'],
                                         correct.digest)

                s = docx(f'Điều 1. Sửa đổi một số điều của Quyết định số {number}',
                         'Điều 1 được sửa đổi như sau:', '“Điều 1. Nội dung mới kiểm thử.”')
                files = {'doc_s': ('s.docx', s)}
                initial = client.post('/api/demo/analyses', files=files).json()
                endpoint = f"/api/demo/analyses/{initial['analysis_id']}/targets/{quote(number, safe='')}"
                ambiguous = client.post(endpoint, data={'candidate_id': correct.id},
                    files={**files, 'doc_v1': (correct.path.name, correct.path.read_bytes())}).json()
                self.assertEqual(ambiguous['errors'][0]['code'], 'V1_IDENTITY_AMBIGUOUS')
                self.assertEqual(ambiguous['coverage']['targets_with_diff'], 0)



class SAnalysisContextTests(unittest.TestCase):
    @staticmethod
    def sources():
        numbers = ('01/2020/NĐ-CP', '02/2020/NĐ-CP')
        old_texts = ('Cơ quan A phải báo cáo trong 30 ngày.', 'Bên nhận tài sản có 45 ngày để báo cáo.')
        bases = [docx(f'Số: {number}', 'Điều 2. Thời hạn', text)
                 for number, text in zip(numbers, old_texts)]
        amendment = docx(
            f'Điều 1. Sửa đổi một số điều của Nghị định số {numbers[0]}',
            'Thay cụm từ “30 ngày” bằng “15 ngày” tại Điều 2.',
            f'Điều 2. Sửa đổi một số điều của Nghị định số {numbers[1]}',
            'Thay cụm từ “45 ngày” bằng “20 ngày” tại Điều 2.',
        )
        return numbers, old_texts, bases, amendment

    def test_context_is_saved_by_target_and_wrong_v1_cannot_start_retrieval(self):
        numbers, old_texts, bases, amendment = self.sources()

        class TrackingServer(DoubleOwnedServer):
            instances = []

        with TemporaryDirectory() as runtime, patch('backend.shared_demo.load_catalog', return_value=[]):
            service = SharedContextService(ROOT, runtime, SETTINGS, server_factory=TrackingServer)
            with TestClient(create_app(service=service)) as client:
                files = {'doc_s': ('s.docx', amendment)}
                initial = client.post('/api/demo/analyses', files=files).json()
                url = '/api/demo/analyses/' + initial['analysis_id']

                def compare(index, base):
                    response = client.post(url + '/targets/' + quote(numbers[index], safe=''),
                        files={**files, 'doc_v1': (f'v1-{index}.docx', base)})
                    self.assertEqual(response.status_code, 200, response.text[:500])
                    return response.json()

                first = compare(0, bases[0])
                self.assertEqual(first['coverage']['retrieval'], 'PARTIAL')
                self.assertIsNone(first['targets'][1]['retrieval'])
                first_context = first['targets'][0]['retrieval']
                self.assertEqual(first_context['state'], 'READY')
                self.assertEqual(len(TrackingServer.instances), 1)

                rejected = compare(1, bases[0])
                self.assertEqual(rejected['errors'][0]['code'], 'V1_IDENTITY_MISMATCH')
                self.assertEqual(len(TrackingServer.instances), 1)
                self.assertEqual(rejected['targets'][0]['retrieval'], first_context)

                final = compare(1, bases[1])
                self.assertEqual(final['coverage']['retrieval'], 'COMPLETE')
                self.assertEqual(final['coverage']['indirect_analysis'], 'NOT_RUN')
                self.assertEqual(final['targets'][0]['retrieval'], first_context)
                for index, target in enumerate(final['targets']):
                    retrieval = target['retrieval']
                    self.assertEqual(retrieval['comparison_id'], target['report']['comparison_id'])
                    base_quotes = {evidence['quote'] for item in retrieval['items']
                                   for evidence in item['evidence'] if evidence['document_id'] == 'v1'}
                    self.assertIn(old_texts[index], base_quotes)
                    self.assertNotIn(old_texts[1 - index], base_quotes)
                self.assertEqual(len(TrackingServer.instances), 2)
                self.assertTrue(all(server.finished for server in TrackingServer.instances))
                self.assertEqual(client.get(url).json(), final)
                self.assertNotIn(SETTINGS['GEMINI_API_KEY'], str(final))

    def test_text_diff_survives_disabled_or_empty_retrieval(self):
        numbers, _, bases, amendment = self.sources()

        class EmptyServer(DoubleOwnedServer):
            behavior = 'empty'
            instances = []

        for enabled in (False, True):
            with self.subTest(enabled=enabled), TemporaryDirectory() as runtime:
                service = SharedContextService(ROOT, runtime, SETTINGS if enabled else {},
                                               server_factory=EmptyServer)
                with patch('backend.shared_demo.load_catalog', return_value=[]), TestClient(
                        create_app(service=service)) as client:
                    files = {'doc_s': ('s.docx', amendment)}
                    initial = client.post('/api/demo/analyses', files=files).json()
                    url = f"/api/demo/analyses/{initial['analysis_id']}/targets/{quote(numbers[0], safe='')}"
                    response = client.post(url, files={**files, 'doc_v1': ('v1.docx', bases[0])})
                    self.assertEqual(response.status_code, 200, response.text[:500])
                    report = response.json()
                    target = report['targets'][0]
                    self.assertTrue(any(result['text_diff'] for result in target['report']['results']))
                    self.assertEqual(report['coverage']['retrieval'], 'PARTIAL' if enabled else 'NOT_RUN')
                    self.assertEqual(target['retrieval']['state'], 'PARTIAL' if enabled else 'NOT_RUN')
                    self.assertFalse(any(item['evidence'] for item in target['retrieval']['items']))


if __name__ == '__main__':
    unittest.main()
