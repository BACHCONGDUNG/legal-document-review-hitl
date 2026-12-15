import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from backend.app.context.document_graph import CATALOG_PATH, CORPUS_DIR
from backend.civil_semantic_cli import run
from backend.shared_demo import create_app
from test.ci.snapshot_pilot import prepare


class FullKnowledgeGraphTests(unittest.TestCase):
    def test_api_checks_sources_and_keeps_direct_graph_when_a_result_fails(self):
        with TemporaryDirectory() as temp:
            output = Path(temp).resolve() / 'pilot'
            prepare(output)
            root = output / 'sample-repo'
            graph = output / 'document-graph.json'
            results = output / 'full-results'
            run(root / CORPUS_DIR, root / CATALOG_PATH, results)
            app = create_app(settings={}, runtime=output / 'runtime', document_graph_path=graph,
                             snapshot_root=root, knowledge_results=results)
            endpoint = '/api/demo/document-graph'
            source = {'node_id': 'dataset:159372'}
            with TestClient(app) as client:
                overview = client.get(endpoint + '/overview').json()
                self.assertEqual(overview['semantic_data_status'], 'CORPUS_RULES')
                self.assertEqual(overview['snapshot_status'], 'MATCHED')
                self.assertEqual(overview['semantic_edge_count'], 1, overview['semantic_review'])
                graph_edges = client.get(endpoint, params={**source, 'relations': 'SEMANTIC'}).json()['edges']
                edge, = graph_edges
                self.assertEqual([e['source_refs'] for e in edge['evidence'][:2]], [['block:60'], ['block:121']])
                self.assertEqual(edge['impact_status'], 'NOT_ASSESSED')
                page = client.get(endpoint + '/attributes', params={**source, 'offset': 1, 'limit': 2}).json()
                self.assertEqual(page['status'], 'EXTRACTED')
                self.assertEqual(len(page['items']), 2)
                self.assertTrue(page['version_sha256'])

                path = results / 'relations.json'
                payload = json.loads(path.read_text(encoding='utf-8'))
                payload['edges'][0]['target']['quote'] += ' Bằng chứng đã bị đổi.'
                path.write_text(json.dumps(payload), encoding='utf-8')
                overview = client.get(endpoint + '/overview').json()
                self.assertEqual(overview['semantic_data_status'], 'REVIEW_REQUIRED')
                self.assertEqual(overview['semantic_edge_count'], 0)
                self.assertGreater(overview['direct_edge_count'], 0)

                index = json.loads((results / 'attribute-index.json').read_text(encoding='utf-8'))
                with (results / 'attributes.jsonl').open('r+b') as stream:
                    stream.seek(index['documents'][source['node_id']]['offset'])
                    position = stream.tell()
                    line = stream.readline()
                    # The first page must reject the changed quote before reading other rows.
                    row = json.loads(line)
                    row['quote'] = '!' + row['quote'][1:]
                    changed = (json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
                    self.assertGreater(len(changed), 0)
                    stream.seek(position)
                    stream.write(changed)
                page = client.get(endpoint + '/attributes', params=source).json()
                self.assertEqual(page['status'], 'REVIEW_REQUIRED')
                self.assertEqual(page['items'], [])
