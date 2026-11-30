import json
import unittest

import httpx

from backend.app.config import LightRAGConfig
from backend.app.context.corpus_publication import publish_graph


class PublicationTests(unittest.TestCase):
    def test_replay_and_readback_with_reversed_endpoints(self):
        nodes, edges, writes = {}, {}, []
        def serve(request):
            path = request.url.path
            data = json.loads(request.content or b'{}')
            if path == '/health':
                result = dict(status='healthy', core_version='1.5.7', configuration={'workspace': 'corpus'})
            elif path == '/graph/label/list':
                result = list(nodes)
            elif path == '/graphs':
                key = request.url.params['label']
                result = dict(nodes=[dict(id=k, properties=v) for k,v in nodes.items() if k == key],
                              edges=[dict(source=b, target=a, properties=v)
                                     for (a,b),v in edges.items() if key in (a,b)])
            elif path == '/graph/entity/create':
                name = data['entity_name']
                self.assertNotIn(name, nodes)
                nodes[name] = data['entity_data']
                writes.append(path)
                result = {'status': 'success'}
            elif path == '/graph/relation/create':
                key = (data['source_entity'], data['target_entity'])
                self.assertTrue(all(k in nodes for k in key))
                self.assertNotIn(key, edges)
                edges[key] = data['relation_data']
                writes.append(path)
                result = {'status': 'success'}
            else:
                self.fail(path)
            return httpx.Response(200, json=result)

        def node(k):
            return dict(id=k, number=k, title=k, source={'path': k+'.docx'}, full_text_status='AVAILABLE',
                        version={'snapshot_sha256': k*64}, provisions=[],
                        attributes={'actor': {'status':'NOT_FOUND','values':[]}})
        def edge(a,b):
            return dict(id=a+b, source_id=a, target_id=b, status='SUPPORTED', type='SEMANTIC',
                        relation='REGISTRATION_TIME_APPLIES', reason='lý do', scope=['đất'],
                        evidence=[dict(document_id=k, source_refs=['block:1'], quote='trích '+k)
                                  for k in (a,b)])
        graph = dict(nodes=[node('a'), node('b'), node('c')], edges=[edge('a','b'), edge('b','a')])
        config = LightRAGConfig('http://test', 'corpus')
        transport = httpx.MockTransport(serve)
        for _ in range(2):
            report = publish_graph(graph, config, transport=transport)
            self.assertEqual((report['nodes_verified'], report['pairs_verified']), (3,1))
        self.assertEqual(len(writes), 4)
        description = next(iter(edges.values()))['description']
        for expected in ('a → b', 'b → a', 'block:1', 'trích a', 'trích b'):
            self.assertIn(expected, description)
