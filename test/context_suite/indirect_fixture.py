"""RG-04 source windows and a simulated S for handoff and browser tests."""
from hashlib import sha256
import json
from pathlib import Path

from backend.app.change_analysis.indirect_explanation import ImpactAssessment
from backend.app.context.civil_semantic_graph import verify_change
from backend.app.document_processing.parser.legal_structure_parser import parse_docx
from backend.app.s_analysis import instruction_id
from test.demo_suite.test_web_demo import docx


ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = ROOT / 'data/legal-dataset-study/data/lightrag'
CASE_DIR = ROOT / 'data/semantic-relation-cases'


class RG04:
    def __init__(self, *, missing_b=False, amendment=None):
        self.missing_b = missing_b
        cases = json.loads((CASE_DIR / 'results/cases.json').read_text(encoding='utf-8'))
        self.edge = next(case['edge'] for case in cases if case['case'] == 'RG-04')
        sources = json.loads((CASE_DIR / 'sources.json').read_text(encoding='utf-8'))['documents']
        source_paths = {f"dataset:{item['id']}": SOURCE_DIR / item['path'] for item in sources}
        self.base_path = source_paths[self.edge['source_id']]
        self.b_path = source_paths[self.edge['target_id']]
        for endpoint, path in [(self.edge['source'], self.base_path), (self.edge['target'], self.b_path)]:
            tree = parse_docx(path, document_id=endpoint['document_id'])
            block = next(row['text'] for row in tree['source_blocks'] if row['source_ref'] == endpoint['source_ref'])
            if (sha256(path.read_bytes()).hexdigest() != endpoint['version_sha256']
                    or block[endpoint['start']:endpoint['end']] != endpoint['quote']):
                raise ValueError('RG04_SOURCE_CHANGED')
            if endpoint is self.edge['target']:
                self.b_block = block
        if amendment is None:
            before = self.edge['source']['quote']
            after = before.replace('vào Sổ địa chính', 'vào Cơ sở dữ liệu', 1)
            amendment = docx('S MÔ PHỎNG · RG-04',
                             'Điều 1. Sửa đổi một số điều của Nghị định số 99/2022/NĐ-CP',
                             'Sửa đổi điểm a khoản 1 Điều 6 như sau:', '“' + after + '”')
        self.amendment = amendment
        self.s_sha256 = sha256(amendment).hexdigest()

    def reverse_amendment(self):
        after = self.edge['target']['quote'].replace(' theo quy định của pháp luật liên quan', '', 1)
        return docx('S MÔ PHỎNG · RG-04 · chiều đối chiếu',
                    'Điều 1. Sửa đổi một số điều của Nghị định số 21/2021/NĐ-CP',
                    'Sửa đổi khoản 2 Điều 23 như sau:', '“' + after + '”')

    def __call__(self, target_id, report, bindings, blocks):
        edge = self.edge
        if (target_id != edge['source']['number'] or bindings['s']['content_sha256'] != self.s_sha256
                or bindings['v1']['content_sha256'] != edge['source']['version_sha256']):
            return None
        assessments = []
        for row in report['results']:
            item, diff = row['amendment'], row['text_diff']
            if not diff or item['target_locator'] != 'Điều 6 / khoản 1 / điểm a':
                continue
            outcome = verify_change(edge, dict(
                target_id=edge['source_id'], target_version_sha256=bindings['v1']['content_sha256'],
                article='6', clause='1', point='a', operation=item['operation'],
                applicability=item['applicability'], before_text=item['before_text'],
                after_text=item['after_text'], text_diff=diff,
            ))
            b = edge['target']
            evidence = []

            def capture(id_, purpose, document_id, ref, locator, quote, block, digest):
                evidence.append(dict(id=id_, purpose=purpose, document_id=document_id,
                                     source_ref=ref, locator=locator, quote=quote, block_text=block,
                                     version_sha256=digest))

            instruction = item['instruction']
            ref = instruction['source_refs'][0]
            capture('s-instruction', 'S_INSTRUCTION', 's', ref, 'Điều 1 của S mô phỏng',
                    instruction['quote'], blocks['s'][ref], self.s_sha256)
            if 'role_before' in outcome:
                ref = edge['source']['source_ref']
                capture('v1-before', 'V1_BEFORE', 'v1', ref, 'Điểm a khoản 1 Điều 6',
                        outcome['role_before']['quote'], blocks['v1'][ref], bindings['v1']['content_sha256'])
            if 'role_after' in outcome:
                after_quote = outcome['role_after']['quote']
                ref = next(ref for ref, text in blocks['s'].items() if after_quote in text)
                capture('s-after', 'S_AFTER', 's', ref, 'Nội dung thay thế trong S mô phỏng',
                        after_quote, blocks['s'][ref], self.s_sha256)
            if not self.missing_b:
                capture('b-usage', 'B_USAGE', b['document_id'], b['source_ref'], 'Khoản 2 Điều 23',
                        b['values']['semantic_role']['value'], self.b_block, b['version_sha256'])
            assessments.append(ImpactAssessment(
                instruction_id=instruction_id(instruction), text_diff=diff, edge_id=edge['id'],
                related_provision=dict(document_id=b['document_id'], number=b['number'],
                                       locator='Khoản 2 Điều 23', version_sha256=b['version_sha256']),
                status=outcome['status'], reason=outcome['reason'], limits=outcome.get('limits', ()),
                simulated_s=True, evidence=evidence,
            ))
        return assessments
