"""Publish the corpus snapshot to a persistent LightRAG document graph."""
from collections import defaultdict

import httpx

from .lightrag_client import UPSTREAM_VERSION, RetrievalError


def _projection(graph):
    entities, names = {}, {}
    for node in graph['nodes']:
        if node['full_text_status'] == 'MISSING_FULL_TEXT':
            continue  # A citation placeholder has no DOCX version to publish.
        digest = node['version']['snapshot_sha256'] or 'unreadable'
        name = f"{node['number'] or node['id']} [{node['id']}@{digest}]"
        names[node['id']] = name
        lines = [node['title'] or node['id'], node['id'], node['full_text_status']]
        semantic = node.get('semantics')
        if semantic:
            lines.append('Ngữ nghĩa · ' + (semantic['summary'] or semantic['status']))
        for field, group in node['attributes'].items():
            values = group['values']
            examples = []
            for item in values[:3]:
                row = node['provisions'][item['provision']]
                examples.append(f"{item['value'][:140]} ({row['source_ref']})")
            lines.append(' '.join(filter(None, (f"{field} [{group['status']}, {len(values)}]", ', '.join(examples)))))
        entities[name] = dict(entity_type='LEGAL_DOCUMENT', description='\n'.join(lines),
                              file_path=node['source']['path'])

    pairs = defaultdict(list)
    for edge in graph['edges']:
        if edge.get('type') == 'SEMANTIC' and edge.get('status') == 'SUPPORTED':
            pair = tuple(sorted((names[edge['source_id']], names[edge['target_id']])))
            pairs[pair].append(edge)
    relations = {}
    for pair, records in pairs.items():
        lines = []
        for edge in sorted(records, key=lambda r: r['id']):
            lines.extend((f"{edge['source_id']} → {edge['target_id']} · {edge['relation']}",
                          edge['reason'], ' · '.join(edge['scope'])))
            for entry in edge['evidence']:
                locator = ', '.join(f'{label} {entry[key]}' for key, label in
                                    [('article', 'Điều'), ('clause', 'khoản'), ('point', 'điểm')]
                                    if entry.get(key))
                lines.append(' · '.join(filter(None, (entry['document_id'], locator,
                             ', '.join(entry['source_refs']), entry['quote']))))
        relations[pair] = dict(description='\n'.join(lines),
                               keywords=', '.join(sorted({e['relation'] for e in records})))
    return entities, relations


def publish_graph(graph, config, *, transport=None):
    """Create missing items and verify graph readback; retrying resumes an interrupted snapshot."""
    entities, relations = _projection(graph)
    neighbors = defaultdict(dict)
    for (a, b), properties in relations.items():
        neighbors[a][b] = neighbors[b][a] = properties
    with httpx.Client(base_url=config.base_url.rstrip('/'), timeout=config.timeout,
                      headers={'X-API-Key': config.api_key} if config.api_key else {},
                      trust_env=False, transport=transport) as client:
        def request(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()

        def create(path, **data):
            if request('POST', path, json=data).get('status') != 'success':
                raise RetrievalError('GRAPH_WRITE_UNCONFIRMED')

        def read(name):
            view = request('GET', '/graphs', params=dict(label=name, max_depth=1,
                           max_nodes=len(neighbors[name]) + 2))
            properties = next((n['properties'] for n in view['nodes'] if n['id'] == name), {})
            if any(properties.get(k) != v for k, v in entities[name].items()):
                raise RetrievalError('GRAPH_NODE_SNAPSHOT_MISMATCH')
            seen = set()
            for edge in view['edges']:
                a, b = edge['source'], edge['target']
                if name not in (a, b):
                    continue
                other = b if name == a else a
                expected = neighbors[name].get(other)
                if not expected or any(edge['properties'].get(k) != v for k, v in expected.items()):
                    raise RetrievalError('GRAPH_RELATION_SNAPSHOT_MISMATCH')
                seen.add(other)
            return seen

        health = request('GET', '/health')
        if health.get('status') != 'healthy' or health.get('core_version') != UPSTREAM_VERSION:
            raise RetrievalError('SERVER_VERSION_UNVERIFIED')
        if health.get('configuration', {}).get('workspace') != config.workspace:
            raise RetrievalError('SERVER_SCOPE_UNVERIFIED')
        existing = set(request('GET', '/graph/label/list'))
        if existing - entities.keys():
            raise RetrievalError('WORKSPACE_CONTAINS_ANOTHER_GRAPH')
        known_pairs = set()
        for name, data in entities.items():
            if name not in existing:
                create('/graph/entity/create', entity_name=name, entity_data=data)
            for other in read(name):
                known_pairs.add(tuple(sorted((name, other))))
        for (a, b), properties in relations.items():
            if (a, b) not in known_pairs:
                create('/graph/relation/create', source_entity=a, target_entity=b, relation_data=properties)
                if b not in read(a):
                    raise RetrievalError('GRAPH_RELATION_READBACK_FAILED')
    return dict(workspace=config.workspace, nodes_verified=len(entities), pairs_verified=len(relations))
