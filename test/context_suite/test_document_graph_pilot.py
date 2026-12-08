import json
from pathlib import Path
import unittest

from backend.app.context.document_graph import _relations, prepare_pilot
from backend.app.document_processing.parser.legal_structure_parser import parse_docx
from backend.app.schemas.report_validation import validate_sources


ROOT = Path(__file__).resolve().parents[2]


class DocumentGraphPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selection = json.loads((ROOT / 'data/legal-dataset-study/document-graph-pilot.json').read_text(encoding='utf-8'))
        cls.graph, cls.registry = prepare_pilot(ROOT, selection, 'pilot-test')

    def test_two_docx_and_missing_target_are_separate_nodes(self):
        nodes = {node['id']: node for node in self.graph['nodes']}
        self.assertEqual(nodes['dataset:26170']['number'], '05/2011/TT-BTP')
        self.assertEqual(nodes['dataset:56666']['full_text_status'], 'AVAILABLE_IN_PILOT')
        targets = [node for node in nodes.values() if node['number'] == '22/2010/TT-BTP']
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]['full_text_status'], 'AVAILABLE_OUTSIDE_PILOT')
        self.assertTrue((ROOT / targets[0]['source']['path']).is_file())
        self.assertTrue(any(edge['target_id'] == targets[0]['id'] for edge in self.graph['edges']))
        missing = nodes['number:65/2005/NĐ-CP']
        self.assertEqual(missing['full_text_status'], 'MISSING_FULL_TEXT')
        self.assertIsNone(missing['version'])
        self.assertTrue(any(edge['target_id'] == missing['id'] for edge in self.graph['edges']))

    def test_relation_and_review_quotes_reopen_against_original_docx(self):
        sources = {file['document_id']: {'blocks': parse_docx(ROOT / file['path'])['source_blocks']}
                   for file in self.graph['files']}
        validate_sources(self.graph['edges'], sources)
        validate_sources(self.graph['needs_review'], sources)
        edges = [edge for edge in self.graph['edges'] if edge['source_id'] == 'dataset:56666'
                 and edge['target_id'] == 'dataset:26170' and edge['scope'] == ['khoản 2', 'Điều 2']]
        self.assertTrue(edges)
        self.assertEqual(edges[0]['basis'], 'SCOPED_BY_HEADING')
        self.assertEqual([e['source_refs'] for e in edges[0]['evidence']], [['block:22'], ['block:21']])

    def test_index_source_map_resolves_only_selected_blocks(self):
        self.assertEqual(len(self.graph['lightrag_source_map']), 3)
        for record in self.graph['lightrag_source_map']:
            self.assertEqual(self.registry.evidence(dict(file_path=record['file_source'], content=record['text'])),
                             dict(document_id=record['document_id'], source_refs=record['source_refs'], quote=record['text']))

    def test_compound_actions_and_quoted_text_do_not_become_edges(self):
        blocks = [dict(source_ref=f'block:{index}', text=text) for index, text in enumerate([
            'Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 05/2011/TT-BTP',
            '1. Sửa đổi khoản 1 và bãi bỏ khoản 2 Điều 4 như sau:',
            '“Bãi bỏ Điều 1 Thông tư số 22/2010/TT-BTP.',
            'Kết thúc nội dung thay thế.”',
            '2. Bãi bỏ khoản 2 và 3 Điều 7.',
            '3. Bổ sung khoản 6a, 6b Điều 9.',
            '4. Thực hiện theo quy định tại khoản 1 Điều 2 của Thông tư số 22/2010/TT-BTP.',
        ], 1)]
        relations = list(_relations('dataset:example', '08/2014/TT-BTP', blocks))
        self.assertEqual([r['reason'] for r in relations if 'reason' in r],
                         ['COLLECTIVE_AMENDMENT_HEADING', 'COMPOUND_ACTION'])
        self.assertEqual([(r['relation'], r['target_number'], r['scope']) for r in relations if 'reason' not in r], [
            ('REPEALS', '05/2011/TT-BTP', ['khoản 2 và 3', 'Điều 7']),
            ('SUPPLEMENTS', '05/2011/TT-BTP', ['khoản 6a, 6b', 'Điều 9']),
            ('CITES', '22/2010/TT-BTP', ['khoản 1', 'Điều 2']),
        ])


class DocumentRelationRuleTests(unittest.TestCase):
    def extract(self, *paragraphs):
        blocks = [dict(source_ref=f'block:{index}', text=text)
                  for index, text in enumerate(paragraphs, 1)]
        return list(_relations('dataset:example', '08/2014/TT-BTP', blocks, track_inline_quotes=True))

    def test_keeps_section_and_appendix_in_target_scope(self):
        for text, scope in (
            ('Sửa đổi điểm a khoản 2 Mục II Thông tư số 05/2011/TT-BTP.',
             ['điểm a', 'khoản 2', 'Mục II']),
            ('Bãi bỏ khoản 1 Điều 2 của Phụ lục 2 ban hành kèm theo Thông tư số 05/2011/TT-BTP.',
             ['khoản 1', 'Điều 2', 'Phụ lục 2']),
            ('Sửa đổi điểm b tiểu mục 2.4 mục 2 Thông tư số 05/2011/TT-BTP.',
             ['điểm b', 'tiểu mục 2.4', 'mục 2']),
            ('Bãi bỏ các mục 6 và 7 của Thông tư số 05/2011/TT-BTP.',
             ['mục 6 và 7']),
        ):
            with self.subTest(text=text):
                record, = self.extract(text)
                self.assertEqual(record['scope'], scope)
                self.assertEqual(record['target_number'], '05/2011/TT-BTP')
                self.assertEqual(record['evidence'][0]['quote'], text)

    def test_point_list_ends_before_insertion_preposition(self):
        record, = self.extract('Bổ sung các điểm c, d và đ vào khoản 2 Điều 15 Thông tư số 05/2011/TT-BTP.')
        self.assertEqual(record['relation'], 'SUPPLEMENTS')
        self.assertEqual(record['scope'], ['điểm c, d và đ', 'khoản 2', 'Điều 15'])

    def test_citation_scope_belongs_to_the_cited_document(self):
        for text, scope in (
            ('Thực hiện theo quy định tại Mục I.4.1 Thông tư số 05/2011/TT-BTP.', ['Mục I.4.1']),
            ('Thực hiện theo danh mục 2.276 dự án đã được thông qua tại Nghị quyết số 04/2005/NQ-HĐTP.', None),
            ('Thực hiện theo Mục 6.2 Quy chuẩn kỹ thuật được ban hành tại Thông tư số 05/2011/TT-BTP.', None),
        ):
            with self.subTest(text=text):
                record, = self.extract(text)
                self.assertEqual((record['relation'], record['scope']), ('CITES', scope))

    def test_repeal_scope_excludes_renumbering(self):
        heading = 'Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 05/2011/TT-BTP'
        records = self.extract(
            heading,
            '1. Bãi bỏ khoản 3, chuyển khoản 4 thành khoản 3 và khoản 5 thành khoản 4 của Điều 50.',
            '2. Bãi bỏ khoản 1 Điều 3, chuyển khoản 4 Điều 50 thành khoản 3.',
            '3. Bãi bỏ khoản 1; chuyển khoản 2 thành khoản 3 của Điều 4.',
            '4. Bãi bỏ khoản 1, chuyển khoản 2, 3 thành khoản 1, 2 của Điều 4.',
        )
        first, second, third, fourth = [r for r in records if r.get('relation') == 'REPEALS']
        self.assertEqual(first['scope'], ['khoản 3', 'Điều 50'])
        self.assertEqual(first['target_number'], '05/2011/TT-BTP')
        self.assertEqual(first['basis'], 'SCOPED_BY_HEADING')
        self.assertEqual([piece['source_refs'] for piece in first['evidence']], [['block:2'], ['block:1']])
        self.assertEqual(second['scope'], ['khoản 1', 'Điều 3'])
        self.assertEqual([third['scope'], fourth['scope']], [['khoản 1'], ['khoản 1', 'Điều 4']])

    def test_semicolon_separates_basis_entries_but_nested_reference_is_description(self):
        text = ('Căn cứ Nghị định số 23/2015/NĐ-CP quy định chi tiết Luật số 22/2012/QH13; '
                'Thông tư số 05/2011/TT-BTP hướng dẫn thực hiện;')
        records = self.extract(text)
        self.assertEqual([(record['relation'], record['target_number']) for record in records],
                         [('BASIS', '23/2015/NĐ-CP'), ('BASIS', '05/2011/TT-BTP')])
        self.assertTrue(all(record['evidence'][0]['quote'] == text for record in records))

    def test_semicolon_with_provision_locators_still_resolves_basis_document(self):
        text = ('Căn cứ khoản 6 Điều 7; điểm c khoản 1, khoản 4 Điều 19 '
                'Nghị định số 29/2018/NĐ-CP;')
        record, = self.extract(text)
        self.assertEqual((record.get('relation'), record.get('target_number')),
                         ('BASIS', '29/2018/NĐ-CP'))

    def test_basis_description_does_not_identify_an_independent_basis(self):
        for text in (
            'Căn cứ Nghị định số 23/2015/NĐ-CP; căn cứ Nghị quyết về thi hành Luật số 22/2012/QH13.',
            'Căn cứ Nghị định số 23/2015/NĐ-CP quy định chi tiết khoản 1 Điều 3; '
            'khoản 2 Điều 4 Luật số 22/2012/QH13.',
        ):
            with self.subTest(text=text):
                self.assertEqual([record['target_number'] for record in self.extract(text)], ['23/2015/NĐ-CP'])

    def test_basis_coordinated_with_an_unnumbered_document_keeps_the_numbered_target(self):
        for text, number in (
            ('Căn cứ Pháp lệnh Thủ đô và Nghị định số 92/2005/NĐ-CP '
             'quy định chi tiết thi hành Pháp lệnh Thủ đô;', '92/2005/NĐ-CP'),
            ('Căn cứ Pháp lệnh Thi hành án dân sự ngày 14/01/2004 và '
             'Nghị định số 173/2004/NĐ-CP;', '173/2004/NĐ-CP'),
            ('Căn cứ vào Điều 22 của Pháp lệnh và khoản 2 Điều 36 '
             'Nghị định số 184-CP;', '184-CP'),
        ):
            with self.subTest(text=text):
                self.assertEqual([record.get('target_number') for record in self.extract(text)], [number])

    def test_application_heading_does_not_enter_legal_change_review(self):
        records = self.extract(
            '17.1. Sửa đổi, bổ sung đơn đăng ký',
            'Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 05/2011/TT-BTP',
            '1. Sửa đổi, bổ sung khoản 2 Điều 3 như sau:',
            'Điều 3. Sửa đổi, bổ sung hồ sơ',
        )
        self.assertEqual([record['reason'] for record in records],
                         ['COLLECTIVE_AMENDMENT_HEADING', 'COMPOUND_ACTION',
                          'COLLECTIVE_AMENDMENT_HEADING'])
