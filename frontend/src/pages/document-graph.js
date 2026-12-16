import {createGraphOverview} from './document-graph-overview.js';
import {relationGroups, relationStyles} from './document-graph-renderer.js';
import {resolveSemanticStatusMeta} from '../services/graph-data.js';

const labels = Object.fromEntries(Object.entries(relationStyles).map(([key, value]) => [key, value.label]));
const statuses = {AVAILABLE:'Có toàn văn DOCX', MISSING_FULL_TEXT:'Chưa có toàn văn', READ_ERROR:'Không đọc được DOCX'};
const endpoint = '/api/demo/document-graph';
const attributeLabels = {
  actor:'Chủ thể', activity:'Hành vi', object:'Đối tượng', modality:'Tính chất quy định',
  right_or_duty:'Nội dung quyền hoặc nghĩa vụ', condition:'Điều kiện', exception:'Ngoại lệ',
  temporal_scope:'Thời điểm hoặc thời hạn', territory:'Phạm vi địa bàn', semantic_role:'Vai trò ngữ nghĩa',
};
const attributeReasons = {
  NO_PARSED_ARTICLES:'Cấu trúc nguồn chưa được hỗ trợ.',
  NO_ATTRIBUTE_PATTERN_MATCH:'Chưa tìm thấy thuộc tính trong phạm vi quy tắc.',
  NO_RESULT_FOR_NODE:'Chưa có kết quả trích thuộc tính cho văn bản này.',
  MULTIPLE_UNRESOLVED_PREDICATES:'Chưa đủ căn cứ để gắn thuộc tính vào từng mệnh đề.',
};

function sourceLocator(entry) {
  return [entry.component_id && 'Phần kèm theo ' + entry.component_id,
    entry.unit_label && 'Mục ' + entry.unit_label, entry.article && 'Điều ' + entry.article,
    entry.clause && 'Khoản ' + entry.clause, entry.point && 'Điểm ' + entry.point].filter(Boolean).join(' · ');
}

export function mountDocumentGraph(make, request, {retrievalEnabled = false} = {}) {
  const panel = make('section', undefined, 'workspace document-graph');
  const heading = make('h2', 'Sơ đồ quan hệ văn bản pháp luật');
  heading.id = 'document-graph-title';
  panel.setAttribute('aria-labelledby', heading.id);
  const totals = make('p', 'Đang tải đồ thị…', 'meta');
  totals.setAttribute('role', 'status');
  const form = make('form', undefined, 'graph-search');
  form.hidden = true;
  const label = make('label', 'Tìm theo số hiệu hoặc tên văn bản');
  label.htmlFor = 'graph-search';
  const input = make('input');
  input.id = 'graph-search';
  input.type = 'search';
  input.maxLength = 240;
  input.placeholder = 'Ví dụ 08/2014/TT-BTP';
  form.append(label, input, make('button', 'Tìm văn bản', 'secondary'));
  const results = make('div', undefined, 'graph-results');
  results.setAttribute('aria-live', 'polite');
  const neighborhood = make('div', undefined, 'graph-neighborhood');
  neighborhood.setAttribute('aria-live', 'polite');
  const evidence = make('section', undefined, 'graph-evidence');
  evidence.tabIndex = -1;
  evidence.hidden = true;
  const switcher = make('div', undefined, 'graph-overview-tools graph-view-controls');
  const fullView = make('div', undefined, 'graph-overview');
  const filters = make('div');
  const review = make('p', undefined, 'meta');
  review.hidden = true;
  panel.append(heading, totals, switcher, filters, review, form, results, fullView, neighborhood, evidence);
  document.querySelector('[aria-labelledby="upload-title"]').before(panel);

  const number = new Intl.NumberFormat('vi-VN');
  const title = node => node.number || node.number_raw || node.title || node.id;
  const status = node => statuses[node.full_text_status] || 'Chưa xác định nguồn';
  let selectionRun = 0;
  let searchRun = 0;
  let selectionId;
  let fullMode = true;
  let latestSemanticMeta = null;

  function button(text, action, css = 'secondary') {
    const control = make('button', text, css);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }

  const overview = createGraphOverview(fullView, make, request, id => setMode(false, id),
    filters, () => { if (!fullMode) select(selectionId); },
    snapshot => {
      if (!fullMode) return;
      if (snapshot) showTotals(snapshot.totalNodes, snapshot.totalEdges, snapshot.semanticReview, snapshot);
      else totals.textContent = '';
    });
  const fullButton = button('Toàn bộ đồ thị', () => setMode(true));
  const detailButton = button('Quanh một văn bản', () => setMode(false));
  switcher.append(fullButton, detailButton);

  function showTotals(nodes, edges, issues = [], semanticMeta = latestSemanticMeta) {
    if (semanticMeta) latestSemanticMeta = semanticMeta;
    const semanticSuffix = latestSemanticMeta
      ? ` · Quan hệ ngữ nghĩa: ${latestSemanticMeta.semanticSummaryText}`
      : '';
    totals.textContent = number.format(nodes) + ' nút · ' + number.format(edges) + ' cạnh' + semanticSuffix;
    form.hidden = !nodes;
    review.hidden = !issues.length;
    review.textContent = issues.length ? 'Quan hệ ngữ nghĩa cần rà soát · ' + issues.join(' · ') : '';
  }

  async function setMode(full, id = selectionId) {
    fullMode = full;
    fullView.hidden = !full;
    neighborhood.hidden = full;
    evidence.hidden = true;
    fullButton.setAttribute('aria-pressed', String(full));
    detailButton.setAttribute('aria-pressed', String(!full));
    if (full) {
      const snapshot = await overview.load();
      if (fullMode && snapshot) {
        showTotals(snapshot.totalNodes, snapshot.totalEdges, snapshot.semanticReview, snapshot);
      } else if (fullMode) {
        totals.textContent = '';
      }
    } else {
      select(id);
    }
  }

  function addPaging(parent, data, update) {
    if (data.total <= data.limit) return;
    const nav = make('div', undefined, 'graph-paging');
    const previous = button('Trang trước', () => update(data.offset - data.limit));
    previous.disabled = data.offset === 0;
    const next = button('Trang sau', () => update(data.offset + data.limit));
    next.disabled = data.offset + data.limit >= data.total;
    const range = (data.offset + 1) + '–' + Math.min(data.offset + data.limit, data.total);
    nav.append(previous, make('span', range + ' / ' + number.format(data.total)), next);
    parent.append(nav);
  }

  function showEvidence(edge, source, target) {
    const undirected = edge.relation === 'SEMANTIC';
    evidence.hidden = false;
    evidence.replaceChildren(
      make('h3', title(source) + (undirected ? ' ↔ ' : ' → ') + title(target)),
      make('p', labels[edge.relation] || edge.relation));
    if (edge.scope?.length) evidence.append(make('p', 'Phạm vi ' + edge.scope.join(' · '), 'meta'));
    if (edge.target_resolution === 'OUTSIDE_CATALOG') {
      evidence.append(make('p', 'Đích ngoài danh mục. Số hiệu được giữ theo đoạn nguồn.', 'meta'));
    }
    const semantic = undirected;
    if (semantic) evidence.append(make('p', edge.case_id || edge.rule_id, 'meta'), make('p', edge.explanation),
      make('p', 'Quan hệ hai chiều giữa hai quy định, không phải quan hệ có hướng. Đánh giá tác động của một chỉ dẫn S cần đối chiếu trước–sau riêng.', 'meta'));
    else evidence.append(make('p', 'Nguồn ' + (source.source?.path || source.id), 'meta'));
    for (const [index, entry] of edge.evidence.entries()) {
      if (semantic) {
        const side = index === 0 ? 'Đầu xác định mốc · ' : index === 1 ? 'Đầu sử dụng mốc · ' : 'Điều kiện bổ sung · ';
        evidence.append(make('h4', side + title(index === 0 ? source : target)),
          make('p', sourceLocator(entry), 'meta'), make('p', entry.path, 'meta'));
        if (entry.version_sha256) evidence.append(make('p', 'SHA-256 ' + entry.version_sha256, 'meta'));
      }
      evidence.append(make('p', entry.document_id + ' · ' + entry.source_refs.join(', '), 'meta'),
        make('blockquote', entry.quote, 'instruction'));
    }
    evidence.focus();
    evidence.scrollIntoView({block:'nearest'});
  }

  function drawNetwork(node, neighbors, byNeighbor) {
    const ns = 'http://www.w3.org/2000/svg';
    function svgElement(tag, attrs, text) {
      const element = document.createElementNS(ns, tag);
      for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
      if (text) element.textContent = text;
      return element;
    }
    function interactive(element, label, action) {
      element.setAttribute('tabindex', '0');
      element.setAttribute('role', 'button');
      element.setAttribute('aria-label', label);
      element.addEventListener('click', action);
      element.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          action();
        }
      });
    }

    const network = svgElement('svg', {viewBox:'0 0 1000 530', class:'graph-network',
      role:'group', 'aria-label':'Sơ đồ nút và mũi tên quan hệ văn bản'});
    const defs = svgElement('defs', {});
    for (const [type, style] of Object.entries(relationStyles)) {
      const marker = svgElement('marker', {id:'document-graph-arrow-' + type, viewBox:'0 0 10 10',
        refX:9, refY:5, markerWidth:7, markerHeight:7, orient:'auto-start-reverse'});
      marker.append(svgElement('path', {d:'M 0 0 L 10 5 L 0 10 z', fill:style.color}));
      defs.append(marker);
    }
    network.append(defs);
    const cx = 500;
    const cy = 265;
    const points = neighbors.map((peer, i) => {
      const angle = 2 * Math.PI * i / neighbors.length - Math.PI / 2;
      return {peer, x:cx + 362 * Math.cos(angle), y:cy + 196 * Math.sin(angle)};
    });

    for (const {peer, x, y} of points) {
      const dx = x - cx;
      const dy = y - cy;
      const length = Math.hypot(dx, dy);
      const ux = dx / length;
      const uy = dy / length;
      const edges = byNeighbor.get(peer.id);
      const outgoing = edges.find(edge => edge.source_id === node.id);
      const incoming = edges.find(edge => edge.target_id === node.id);
      for (const edge of [outgoing, incoming].filter(Boolean)) {
        const fromCurrent = edge === outgoing;
        const offset = outgoing && incoming ? (fromCurrent ? -9 : 9) : 0;
        const shiftX = -uy * offset;
        const shiftY = ux * offset;
        const a = [cx + ux * 46 + shiftX, cy + uy * 46 + shiftY];
        const b = [x - ux * 30 + shiftX, y - uy * 30 + shiftY];
        const [from, to] = fromCurrent ? [a, b] : [b, a];
        const group = svgElement('g', {class:'graph-network-link'});
        const coords = {x1:from[0], y1:from[1], x2:to[0], y2:to[1]};
        const edgeLabel = relationGroups.find(group => group.types.includes(edge.relation))?.label || edge.relation;
        const style = relationStyles[edge.relation];
        if (style) group.style.setProperty('--relation-color', style.color);
        group.append(svgElement('line', {...coords, class:'graph-link-hit'}),
          svgElement('line', {...coords, class:'graph-link-stroke',
            'stroke-dasharray':style?.dash.join(' ') || 'none',
            'marker-end': edge.relation === 'SEMANTIC'
              ? 'none' : 'url(#document-graph-arrow-' + edge.relation + ')'}),
          svgElement('title', {}, edge.relation === 'SEMANTIC'
            ? title(node) + ' ↔ ' + title(peer) + ' · ' + edgeLabel
            : title(fromCurrent ? node : peer) + ' → ' + title(fromCurrent ? peer : node) + ' · ' + edgeLabel));
        const mx = (a[0] + b[0]) / 2 - uy * (offset ? Math.sign(offset) * 8 : 0);
        const my = (a[1] + b[1]) / 2 + ux * (offset ? Math.sign(offset) * 8 : 0);
        const count = edges.filter(item => (item.source_id === node.id) === fromCurrent).length;
        group.append(svgElement('text', {x:mx, y:my - 5, 'text-anchor':'middle', class:'graph-link-label'},
          edgeLabel + (count > 1 ? ' +' + (count - 1) : '')));
        interactive(group, edgeLabel + ' · ' + title(peer),
          () => showEvidence(edge, fromCurrent ? node : peer, fromCurrent ? peer : node));
        network.append(group);
      }
    }

    for (const {peer, x, y} of points) {
      const label = title(peer);
      const group = svgElement('g', {class:'graph-network-node'});
      group.append(svgElement('circle', {cx:x, cy:y, r:28}),
        svgElement('text', {x, y:y + 45, 'text-anchor':'middle'}, label.length > 32 ? label.slice(0, 30) + '…' : label),
        svgElement('title', {}, label + ' · ' + status(peer)));
      interactive(group, 'Chọn ' + label, () => select(peer.id));
      network.append(group);
    }
    network.append(svgElement('circle', {cx, cy, r:42, class:'graph-network-focus'}),
      svgElement('text', {x:cx, y:cy + 60, 'text-anchor':'middle', class:'graph-network-title'}, title(node)));
    const viewport = make('div', undefined, 'graph-network-viewport');
    viewport.append(network);
    return viewport;
  }

  function retrievalControls(data, parent) {
    const {node} = data;
    const box = make('section', undefined, 'graph-corpus-retrieval');
    box.append(make('h4', 'Ng\u1eef c\u1ea3nh t\u1eeb ch\u1ec9 m\u1ee5c LightRAG'));
    if (!data.retrieval_coverage?.indexed) {
      box.append(make('p', 'V\u0103n b\u1ea3n n\u00e0y ch\u01b0a c\u00f3 \u0111o\u1ea1n trong ch\u1ec9 m\u1ee5c m\u1eabu; kh\u00f4ng \u0111\u1ed3ng ngh\u0129a thi\u1ebfu to\u00e0n v\u0103n.'));
      parent.append(box);
      return;
    }
    box.append(make('p', 'Ch\u1ec9 truy xu\u1ea5t c\u00e1c \u0111o\u1ea1n \u0111\u00e3 index; k\u1ebft qu\u1ea3 li\u00ean quan ch\u01b0a ph\u1ea3i k\u1ebft lu\u1eadn t\u00e1c \u0111\u1ed9ng ph\u00e1p l\u00fd.'));
    const query = make('textarea');
    query.rows = 3;
    query.maxLength = 1000;
    query.setAttribute('aria-label', 'C\u00e2u h\u1ecfi ng\u1eef c\u1ea3nh cho ' + title(node));
    query.value = [title(node), node.title].filter(Boolean).join(' ').slice(0, 420);
    const output = make('div');
    output.setAttribute('aria-live', 'polite');
    const action = button('Truy xu\u1ea5t ng\u1eef c\u1ea3nh c\u1ee7a v\u0103n b\u1ea3n', async () => {
      const selected = node.id;
      action.disabled = true;
      output.replaceChildren(make('p', '\u0110ang truy xu\u1ea5t v\u00e0 ki\u1ec3m tra ngu\u1ed3n\u2026'));
      try {
        const result = await request(endpoint + '/retrieve', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({node_id: selected, query: query.value}),
        });
        if (selectionId !== selected) return;
        output.replaceChildren(
          make('p', '\u0110\u00e3 ki\u1ec3m tra ID/hash/nguy\u00ean v\u0103n ngu\u1ed3n \u00b7 snapshot ' + result.corpus_snapshot_id),
          make('p', 'C\u00e1c \u0111o\u1ea1n l\u00e0 \u1ee9ng vi\u00ean ng\u1eef c\u1ea3nh; ch\u01b0a x\u00e1c nh\u1eadn tr\u1ea3 l\u1eddi \u0111\u00fang c\u00e2u h\u1ecfi ho\u1eb7c ch\u1ee9ng minh t\u00e1c \u0111\u1ed9ng ph\u00e1p l\u00fd.', 'meta')
        );
        output.append(make('p', 'C\u00e1c \u0111o\u1ea1n d\u01b0\u1edbi \u0111\u00e2y l\u00e0 \u1ee9ng vi\u00ean ng\u1eef c\u1ea3nh, kh\u00f4ng x\u00e1c nh\u1eadn v\u0103n b\u1ea3n b\u1ecb \u1ea3nh h\u01b0\u1edfng.'));
        for (const ref of result.evidence) {
          const card = make('article', undefined, 'result-card');
          card.append(
            make('h5', (ref.selected_document ? 'V\u0103n b\u1ea3n \u0111ang ch\u1ecdn \u00b7 ' : 'Ngu\u1ed3n li\u00ean quan \u00b7 ') + (ref.number || ref.document_id)),
            make('p', ref.document_id + ' \u00b7 ' + ref.source_refs.join(', '), 'meta')
          );
          const detail = make('div');
          card.append(button('M\u1edf b\u1eb1ng ch\u1ee9ng ' + (ref.number || ref.document_id), async () => {
            try {
              const checked = await request('/api/demo/corpus/evidence/' + encodeURIComponent(ref.evidence_id));
              if (selectionId !== selected) return;
              detail.replaceChildren(
                make('p', 'SHA-256 ' + checked.version, 'meta'),
                make('p', checked.relative_path, 'meta'),
                make('blockquote', checked.quote)
              );
            } catch (e) {
              detail.replaceChildren(make('p', e.message, 'message error'));
            }
          }), detail);
          output.append(card);
        }
        output.append(button('T\u1ea3i k\u1ebft qu\u1ea3 truy xu\u1ea5t (JSON)', () => {
          const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'}));
          const a = document.createElement('a');
          a.href = url;
          a.download = 'corpus-retrieval.json';
          a.click();
          URL.revokeObjectURL(url);
        }));
      } catch (e) {
        if (selectionId === selected) output.replaceChildren(make('p', e.message, 'message error'));
      } finally {
        action.disabled = false;
      }
    });
    box.append(query, action, output);
    parent.append(box);
  }

  function attributeControls(node, parent) {
    const output = make('section', undefined, 'graph-attributes');
    output.setAttribute('aria-live', 'polite');
    const selectedRun = selectionRun;
    async function loadAttributes(offset = 0) {
      output.replaceChildren(make('p', 'Đang kiểm tra nguồn thuộc tính…', 'meta'));
      try {
        const params = new URLSearchParams({node_id:node.id, offset});
        const result = await request(endpoint + '/attributes?' + params);
        if (selectedRun !== selectionRun || fullMode) return;
        output.replaceChildren(make('h4', 'Thuộc tính và nguồn'));
        if (result.status !== 'EXTRACTED') {
          const reason = attributeReasons[result.reason] || result.reason || result.issues?.join(' · ');
          output.append(make('p', reason || 'Kết quả trích thuộc tính chưa khả dụng.', 'meta'));
          return;
        }
        output.append(make('p', result.path + ' · SHA-256 ' + result.version_sha256, 'meta'));
        for (const row of result.items) {
          const card = make('details');
          card.append(make('summary', [sourceLocator(row), row.source_ref].filter(Boolean).join(' · ')));
          const values = make('dl');
          for (const [field, value] of Object.entries(row.values)) {
            if (value.status === 'NOT_FOUND') continue;
            values.append(make('dt', attributeLabels[field] || field), make('dd',
              value.status === 'FOUND' ? value.value : (attributeReasons[value.reason] || value.status)));
          }
          card.append(values, make('blockquote', row.quote, 'instruction'),
            make('p', row.document_id + ' · ký tự ' + row.start + '–' + row.end, 'meta'));
          output.append(card);
        }
        if (result.decisions?.length) {
          const notes = make('details');
          notes.append(make('summary', 'Quyết định ngữ nghĩa cần xem · ' + result.decisions.length));
          for (const decision of result.decisions) {
            const status = decision.status === 'REJECTED' ? 'Bị loại' : 'Cần rà soát';
            notes.append(make('p', status + ' · ' + decision.reason, 'meta'));
          }
          output.append(notes);
        }
        addPaging(output, result, loadAttributes);
      } catch (error) {
        if (selectedRun === selectionRun) output.replaceChildren(make('p', error.message, 'message error'));
      }
    }
    parent.append(button('Xem thuộc tính cùng nguồn', () => loadAttributes()), output);
  }

  function renderNeighborhood(data) {
    neighborhood.replaceChildren();
    const {node} = data;
    if (!node) {
      neighborhood.append(make('p', 'Đồ thị chưa có văn bản.'));
      return;
    }
    const current = make('div', undefined, 'graph-current');
    current.append(make('h3', title(node)));
    if (node.title && node.title !== title(node)) current.append(make('p', node.title));
    current.append(make('p', status(node) + ' · ' + number.format(data.total) + ' cạnh đi/đến', 'meta'));
    current.append(make('p', [node.id, node.source?.path].filter(Boolean).join(' · '), 'meta'));
    neighborhood.append(current);
    if (data.knowledge_graph_status === 'LOADED') attributeControls(node, neighborhood);
    else if (data.knowledge_graph_status === 'REVIEW_REQUIRED') {
      neighborhood.append(make('p', 'Kết quả thuộc tính cần rà soát nguồn trước khi hiển thị.', 'meta'));
    }
    if (retrievalEnabled) retrievalControls(data, neighborhood);
    if (!data.total) {
      neighborhood.append(drawNetwork(node, [], new Map()), make('p', 'Văn bản này chưa có cạnh theo bộ lọc đang chọn.'));
      return;
    }
    const connections = make('div', undefined, 'graph-connections');
    const byNeighbor = new Map(data.neighbors.map(neighbor => [neighbor.id, []]));
    for (const edge of data.edges) {
      const neighbor = edge.source_id === node.id ? edge.target_id : edge.source_id;
      byNeighbor.get(neighbor).push(edge);
    }
    neighborhood.append(drawNetwork(node, data.neighbors, byNeighbor));
    for (const other of data.neighbors) {
      const card = make('div', undefined, 'graph-neighbor');
      const linked = button(title(other), () => select(other.id), 'graph-node');
      linked.title = other.title || title(other);
      card.append(linked, make('span', status(other), 'meta'));
      const relations = make('div', undefined, 'graph-relations');
      for (const edge of byNeighbor.get(other.id)) {
        const fromCurrent = edge.source_id === node.id;
        const twoWay = edge.relation === 'SEMANTIC';
        const name = labels[edge.relation] || edge.relation;
        const relation = button(twoWay ? '↔ ' + name : fromCurrent ? '→ ' + name : name + ' →',
          () => showEvidence(edge, fromCurrent ? node : other, fromCurrent ? other : node), 'graph-edge');
        const style = relationStyles[edge.relation];
        if (style) relation.style.setProperty('--relation-color', style.color);
        relation.title = (twoWay ? 'Cạnh hai chiều' : fromCurrent ? 'Cạnh đi' : 'Cạnh đến') +
          (edge.scope?.length ? ' · ' + edge.scope.join(' · ') : '');
        relations.append(relation);
      }
      card.append(relations);
      connections.append(card);
    }
    neighborhood.append(make('p', '→ Nhãn là cạnh đi · Nhãn → là cạnh đến · ↔ Nhãn là cạnh ngữ nghĩa hai chiều', 'meta'), connections);
    addPaging(neighborhood, data, next => select(node.id, next));
  }

  async function select(id, offset = 0) {
    const run = ++selectionRun;
    const params = new URLSearchParams({offset, relations:overview.enabledRelations().join(',')});
    if (id) params.set('node_id', id);
    evidence.hidden = true;
    neighborhood.replaceChildren(make('p', 'Đang đọc quan hệ…', 'meta'));
    try {
      const data = await request(endpoint + '?' + params);
      if (run !== selectionRun) return;
      selectionId = data.node?.id;
      const semanticCountInDetail = Array.isArray(data.edges)
        ? data.edges.filter(e => e.relation === 'SEMANTIC').length
        : 0;
      const detailSemanticMeta = resolveSemanticStatusMeta(
        data.semantic_data_status ?? data.semantic_status ?? latestSemanticMeta?.semanticDataStatus,
        latestSemanticMeta?.semanticRelationCount ?? semanticCountInDetail,
        data.semantic_review || []
      );
      if (!fullMode) showTotals(data.node_count, data.edge_count, data.semantic_review, detailSemanticMeta);
      renderNeighborhood(data);
    } catch (error) {
      if (run !== selectionRun) return;
      if (!id) totals.textContent = '';
      neighborhood.replaceChildren(make('p', error.message, 'message error'));
    }
  }

  async function search(query, offset = 0) {
    const run = ++searchRun;
    results.replaceChildren(make('p', 'Đang tìm…', 'meta'));
    try {
      const params = new URLSearchParams({q:query, offset, limit:12});
      const data = await request(endpoint + '?' + params);
      if (run !== searchRun) return;
      results.replaceChildren();
      if (!data.total) {
        results.append(make('p', 'Không tìm thấy văn bản phù hợp.'));
        return;
      }
      results.append(make('p', number.format(data.total) + ' văn bản tìm thấy', 'meta'));
      const list = make('ul');
      for (const node of data.matches) {
        const row = make('li');
        const text = [...new Set([title(node), node.title, status(node)].filter(Boolean))].join(' · ');
        row.append(button(text, () => {
          selectionId = node.id;
          if (fullMode) overview.focus(node.id);
          else select(node.id);
        }, 'graph-node'));
        list.append(row);
      }
      results.append(list);
      addPaging(results, data, next => search(query, next));
    } catch (error) {
      if (run === searchRun) results.replaceChildren(make('p', error.message, 'message error'));
    }
  }

  form.addEventListener('submit', event => {
    event.preventDefault();
    search(input.value.trim());
  });
  setMode(true);
  return {
    onPanelVisible() {
      if (fullMode) overview.resize();
    },
  };
}