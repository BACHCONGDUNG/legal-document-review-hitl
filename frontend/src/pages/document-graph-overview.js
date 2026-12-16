import {
  ALL_RELATION_TYPES,
  DIRECT_RELATION_TYPES,
  EDGE_FILTER_MODES,
  RELATION_LABELS,
  SEMANTIC_RELATION_TYPE,
  computeFilteredStats,
  getEnabledTypesForFilter,
  normalizeOverviewPayload,
} from '../services/graph-data.js';
import {relationStyles} from './document-graph-renderer.js';

const endpoint = '/api/demo/document-graph/overview';
const fmt = new Intl.NumberFormat('vi-VN');

const DEFAULT_EDGE_STYLE = {
  AMENDS: {color: '#b45309', dash: []},
  SUPPLEMENTS: {color: '#18766c', dash: []},
  REPEALS: {color: '#b91c1c', dash: []},
  CITES: {color: '#1d4ed8', dash: []},
  BASIS: {color: '#0f766e', dash: []},
  SEMANTIC: {color: '#7c3aed', dash: [6, 4]},
};

function getEdgeStyle(type) {
  const fromRenderer = relationStyles?.[type];
  const fallback = DEFAULT_EDGE_STYLE[type] || {color: '#18766c', dash: []};
  return {
    color: fromRenderer?.color || fallback.color,
    dash: type === SEMANTIC_RELATION_TYPE
      ? (fromRenderer?.dash?.length ? fromRenderer.dash : [6, 4])
      : (fromRenderer?.dash || []),
  };
}

function computeGraphLayout(nodes, edges) {
  const count = nodes.length;
  if (!count) return [];
  const positions = new Array(count);
  const degree = new Array(count).fill(0);
  const adj = Array.from({length: count}, () => []);

  for (const [u, v] of edges) {
    if (u === v) continue;
    degree[u] += 1;
    degree[v] += 1;
    adj[u].push(v);
    adj[v].push(u);
  }

  // Deterministic placement: connected nodes in inner rings, isolated nodes in outer ring
  const connected = [];
  const isolated = [];
  for (let i = 0; i < count; i++) {
    if (degree[i] > 0) connected.push(i);
    else isolated.push(i);
  }
  connected.sort((a, b) => degree[b] - degree[a] || a - b);

  const innerRadius = Math.max(180, Math.sqrt(Math.max(connected.length, 1)) * 58);
  connected.forEach((idx, rank) => {
    const ring = rank === 0 ? 0 : Math.floor(Math.sqrt(rank));
    const angle = rank * 2.399963229728653; // Golden angle for even spread
    const r = rank === 0 ? 0 : Math.min(innerRadius, 55 + ring * 48);
    positions[idx] = {x: Math.cos(angle) * r, y: Math.sin(angle) * r};
  });

  // Repulsion only acts below REPULSION_RANGE, so each node is compared with the
  // nodes in its own cell and the eight around it instead of every other node.
  // Same pairs, same result, without the quadratic sweep that froze the page
  // for about eight seconds on the full corpus.
  const REPULSION_RANGE = 140;
  const CELL_STRIDE = 100003;
  const rankOf = new Int32Array(count).fill(-1);
  connected.forEach((idx, rank) => { rankOf[idx] = rank; });
  const buckets = new Map();
  const cellOf = (value) => Math.floor(value / REPULSION_RANGE);

  // Light spring relaxation for connected nodes (fixed iterations, deterministic)
  for (let iter = 0; iter < 35 && connected.length > 1; iter++) {
    const dispX = new Float64Array(count);
    const dispY = new Float64Array(count);
    buckets.clear();
    for (const u of connected) {
      const key = cellOf(positions[u].x) * CELL_STRIDE + cellOf(positions[u].y);
      const bucket = buckets.get(key);
      if (bucket) bucket.push(u);
      else buckets.set(key, [u]);
    }
    for (const u of connected) {
      const cx = cellOf(positions[u].x);
      const cy = cellOf(positions[u].y);
      for (let ox = -1; ox <= 1; ox++) {
        for (let oy = -1; oy <= 1; oy++) {
          const bucket = buckets.get((cx + ox) * CELL_STRIDE + cy + oy);
          if (!bucket) continue;
          for (const v of bucket) {
            if (rankOf[v] <= rankOf[u]) continue;
            let dx = positions[u].x - positions[v].x;
            let dy = positions[u].y - positions[v].y;
            const dist = Math.hypot(dx, dy) || 0.01;
            if (dist >= REPULSION_RANGE) continue;
            const force = (REPULSION_RANGE - dist) * 0.08;
            dx = (dx / dist) * force;
            dy = (dy / dist) * force;
            dispX[u] += dx;
            dispY[u] += dy;
            dispX[v] -= dx;
            dispY[v] -= dy;
          }
        }
      }
    }
    for (const [u, v] of edges) {
      if (u === v) continue;
      const dx = positions[v].x - positions[u].x;
      const dy = positions[v].y - positions[u].y;
      const dist = Math.hypot(dx, dy) || 0.01;
      const force = (dist - 110) * 0.04;
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      dispX[u] += fx;
      dispY[u] += fy;
      dispX[v] -= fx;
      dispY[v] -= fy;
    }
    for (const idx of connected) {
      positions[idx].x += Math.max(-18, Math.min(18, dispX[idx]));
      positions[idx].y += Math.max(-18, Math.min(18, dispY[idx]));
    }
  }

  const outerBase = innerRadius + 95;
  isolated.forEach((idx, rank) => {
    const perRing = Math.max(18, Math.floor((2 * Math.PI * outerBase) / 42));
    const ringIndex = Math.floor(rank / perRing);
    const slot = rank % perRing;
    const r = outerBase + ringIndex * 44;
    const angle = (2 * Math.PI * slot) / perRing + ringIndex * 0.25;
    positions[idx] = {x: Math.cos(angle) * r, y: Math.sin(angle) * r};
  });

  return positions;
}

function createLegendLineSvg(color, dashed) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('width', '28');
  svg.setAttribute('height', '10');
  svg.setAttribute('viewBox', '0 0 28 10');
  svg.setAttribute('aria-hidden', 'true');
  const line = document.createElementNS(ns, 'line');
  line.setAttribute('x1', '1');
  line.setAttribute('y1', '5');
  line.setAttribute('x2', '27');
  line.setAttribute('y2', '5');
  line.setAttribute('stroke', color);
  line.setAttribute('stroke-width', '2.5');
  if (dashed) line.setAttribute('stroke-dasharray', '5 3');
  svg.append(line);
  return svg;
}

const spacing = 23;

export function arrange(nodes, edges) {
  const adjacency = nodes.map(() => new Set());
  for (const [from, to] of edges) {
    adjacency[from].add(to);
    adjacency[to].add(from);
  }
  const order = nodes.map((_, i) => i).sort((a, b) => adjacency[b].size - adjacency[a].size);
  const groupIndex = new Int32Array(nodes.length).fill(-1);
  const seeds = [];
  const groups = [];
  const queue = [];
  function startGroup(node) {
    groupIndex[node] = groups.length;
    groups.push([node]);
    queue.push(node);
  }
  for (const node of order) {
    if (seeds.length >= Math.ceil(Math.sqrt(nodes.length) / 2) || adjacency[node].size < 4) break;
    if (seeds.some(seed => adjacency[node].has(seed))) continue;
    seeds.push(node);
    startGroup(node);
  }
  function spread() {
    for (let i = 0; i < queue.length; i++) {
      const node = queue[i];
      for (const peer of adjacency[node]) {
        if (groupIndex[peer] !== -1) continue;
        groupIndex[peer] = groupIndex[node];
        groups[groupIndex[node]].push(peer);
        queue.push(peer);
      }
    }
    queue.length = 0;
  }
  spread();
  const isolates = [];
  for (const node of order) {
    if (groupIndex[node] !== -1) continue;
    if (adjacency[node].size === 0) {
      isolates.push(node);
      continue;
    }
    startGroup(node);
    spread();
  }
  groups.sort((a, b) => b.length - a.length);
  if (isolates.length) groups.push(isolates);

  const positions = new Array(nodes.length);
  const shelfWidth = Math.max(2, Math.ceil(Math.sqrt(Math.max(1, nodes.length)) * 1.6));
  let left = 1;
  let top = 1;
  let shelfHeight = 0;
  let extentX = 2;
  for (const group of groups) {
    const cols = Math.max(1, Math.ceil(Math.sqrt(group.length * 1.45)));
    const rows = Math.ceil(group.length / cols);
    if (left > 1 && left + cols > shelfWidth) {
      left = 1;
      top += shelfHeight + 1;
      shelfHeight = 0;
    }
    group.forEach((node, i) => {
      const dx = ((node * 19) % 13 - 6) / 35;
      const dy = ((node * 29) % 11 - 5) / 35;
      positions[node] = [(left + i % cols + dx) * spacing, (top + Math.floor(i / cols) + dy) * spacing];
    });
    left += cols + 1;
    extentX = Math.max(extentX, left);
    shelfHeight = Math.max(shelfHeight, rows);
  }
  return {positions, width: extentX * spacing, height: (top + shelfHeight + 1) * spacing};
}

export function edgeGeometry(positions, edges) {
  const parallel = new Map();
  const totals = new Map();
  const pair = (from, to) => Math.min(from, to) + ':' + Math.max(from, to);
  for (const [from, to] of edges) {
    const key = pair(from, to);
    totals.set(key, (totals.get(key) || 0) + 1);
  }
  return edges.map(([from, to, type]) => {
    const key = pair(from, to);
    const lane = parallel.get(key) || 0;
    parallel.set(key, lane + 1);
    const [ax, ay] = positions[from];
    const [bx, by] = positions[to];
    const dx = bx - ax;
    const dy = by - ay;
    const length = Math.hypot(dx, dy) || 1;
    const offset = (lane - (totals.get(key) - 1) / 2) * 5 * (from < to ? 1 : -1);
    return {
      from, to, type, ax, ay, bx, by,
      mx: (ax + bx) / 2 - dy / length * offset,
      my: (ay + by) / 2 + dx / length * offset,
    };
  });
}

export function createGraphOverview(
  container,
  make,
  request,
  onSelectNode,
  filterHost,
  onFilterChange,
  onLoaded
) {
  let model = null;
  let positions = [];
  let loadRun = 0;
  let loading = false;
  let loadError = null;
  let filterMode = EDGE_FILTER_MODES.BOTH;
  let selectedIndex = -1;
  let hoveredIndex = -1;
  let popoverOpen = false;
  let expanded = false;

  // Camera state preserved when opening/closing the overview popover
  const camera = {x: 0, y: 0, zoom: 1};

  // --- 1. Filter bar + Data Overview Popover (in filterHost) ---
  const filterBar = make('div', undefined, 'graph-filter-bar');

  const filterGroup = make('div', undefined, 'graph-control-group');
  filterGroup.setAttribute('role', 'radiogroup');
  filterGroup.setAttribute('aria-label', 'Bộ lọc loại quan hệ');
  filterGroup.append(make('span', 'Bộ lọc cạnh:', 'graph-group-label'));

  const filterOptions = [
    {mode: EDGE_FILTER_MODES.BOTH, label: 'Tất cả quan hệ'},
    {mode: EDGE_FILTER_MODES.DOCUMENT, label: 'Chỉ quan hệ văn bản'},
    {mode: EDGE_FILTER_MODES.SEMANTIC, label: 'Chỉ quan hệ ngữ nghĩa'},
  ];
  const filterButtons = new Map();

  for (const opt of filterOptions) {
    const btn = make('button', opt.label, 'graph-filter-option');
    btn.type = 'button';
    btn.setAttribute('role', 'radio');
    btn.setAttribute('aria-checked', String(opt.mode === filterMode));
    btn.addEventListener('click', () => {
      if (filterMode === opt.mode) return;
      filterMode = opt.mode;
      for (const [m, el] of filterButtons.entries()) {
        el.setAttribute('aria-checked', String(m === filterMode));
      }
      updateOverviewTable();
      renderCanvas();
      if (typeof onFilterChange === 'function') onFilterChange();
    });
    filterButtons.set(opt.mode, btn);
    filterGroup.append(btn);
  }

  // Floating Overview Dialog anchor (Click-only toggle; NEVER opens on hover or focus)
  const infoAnchor = make('div', undefined, 'graph-info-anchor');
  const infoTrigger = make('button', 'Tổng quan dữ liệu', 'secondary graph-info-trigger');
  infoTrigger.type = 'button';
  infoTrigger.setAttribute('aria-expanded', 'false');
  infoTrigger.setAttribute('aria-haspopup', 'dialog');

  const popover = make('div', undefined, 'graph-info-popover');
  popover.setAttribute('role', 'dialog');
  popover.setAttribute('aria-label', 'Tổng quan dữ liệu đồ thị');
  popover.hidden = true;

  const popoverHead = make('div', undefined, 'graph-popover-head');
  const closeBtn = make('button', 'Đóng', 'secondary graph-popover-close');
  closeBtn.type = 'button';
  popoverHead.append(make('h4', 'Tổng quan dữ liệu'), closeBtn);

  const table = make('table', undefined, 'graph-overview-table');
  const thead = make('thead');
  const headRow = make('tr');
  headRow.append(
    make('th', 'Chỉ số', 'col-metric'),
    make('th', 'Đã nạp', 'col-num'),
    make('th', 'Đang hiển thị', 'col-num')
  );
  thead.append(headRow);
  const tbody = make('tbody');
  table.append(thead, tbody);

  popover.append(popoverHead, table);
  infoAnchor.append(infoTrigger, popover);
  filterBar.append(filterGroup, infoAnchor);

  // Legend distinguishing nodes & two relation groups by BOTH color and line style
  const legend = make('div', undefined, 'graph-legend');
  const nodeAvailItem = make('span', undefined, 'graph-legend-item');
  nodeAvailItem.append(make('span', undefined, 'graph-legend-dot available'), make('span', 'Có toàn văn'));
  const nodeMissItem = make('span', undefined, 'graph-legend-item');
  nodeMissItem.append(make('span', undefined, 'graph-legend-dot missing'), make('span', 'Chưa có toàn văn'));

  const docEdgeItem = make('span', undefined, 'graph-legend-item');
  docEdgeItem.append(
    createLegendLineSvg('#18766c', false),
    make('span', 'Quan hệ văn bản (nét liền · Sửa đổi, Bổ sung, Bãi bỏ, Dẫn chiếu, Căn cứ)')
  );

  const semEdgeItem = make('span', undefined, 'graph-legend-item');
  semEdgeItem.append(
    createLegendLineSvg('#7c3aed', true),
    make('span', 'Quan hệ ngữ nghĩa (nét đứt · hai chiều)')
  );

  legend.append(nodeAvailItem, nodeMissItem, docEdgeItem, semEdgeItem);
  filterHost.replaceChildren(filterBar, legend);

  function setPopoverOpen(nextOpen, {restoreFocus = false} = {}) {
    if (popoverOpen === nextOpen) return;
    popoverOpen = nextOpen;
    popover.hidden = !popoverOpen;
    infoTrigger.setAttribute('aria-expanded', String(popoverOpen));
    if (popoverOpen) {
      updateOverviewTable();
    } else if (restoreFocus) {
      infoTrigger.focus();
    }
    // Intentionally do NOT modify camera.x, camera.y, camera.zoom, or selectedIndex
  }

  infoTrigger.addEventListener('click', event => {
    event.stopPropagation();
    setPopoverOpen(!popoverOpen);
  });
  closeBtn.addEventListener('click', () => setPopoverOpen(false, {restoreFocus: true}));

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && popoverOpen) {
      event.preventDefault();
      setPopoverOpen(false, {restoreFocus: true});
    }
  });

  document.addEventListener('click', event => {
    if (popoverOpen && !infoAnchor.contains(event.target)) {
      setPopoverOpen(false);
    }
  });

  function addTableRow(metricText, loadedText, visibleText, isSubRow = false) {
    const tr = make('tr', undefined, isSubRow ? 'sub-row' : undefined);
    tr.append(
      make('td', metricText, 'col-metric'),
      make('td', loadedText, 'col-num'),
      make('td', visibleText, 'col-num')
    );
    tbody.append(tr);
  }

  function updateOverviewTable() {
    tbody.replaceChildren();
    if (!model) {
      addTableRow('Trạng thái dữ liệu', loading ? 'Đang tải…' : 'Chưa có dữ liệu', '—');
      return;
    }
    const enabled = getEnabledTypesForFilter(filterMode);
    const stats = computeFilteredStats(model, enabled);

    addTableRow('Tổng số văn bản (nút)', fmt.format(model.totalNodes), fmt.format(stats.visibleNodes));
    addTableRow('Tổng số quan hệ (cạnh)', fmt.format(model.totalEdges), fmt.format(stats.visibleEdges));
    addTableRow(
      'Quan hệ văn bản trực tiếp',
      fmt.format(model.documentRelationCount),
      fmt.format(stats.visibleDocumentEdges)
    );
    for (const relType of DIRECT_RELATION_TYPES) {
      addTableRow(
        RELATION_LABELS[relType] || relType,
        fmt.format(model.byType.get(relType) || 0),
        fmt.format(stats.visibleByType.get(relType) || 0),
        true
      );
    }
    addTableRow(
      'Quan hệ ngữ nghĩa',
      model.semanticSummaryText,
      model.semanticLoaded ? fmt.format(stats.visibleSemanticEdges) : 'Chưa nạp'
    );
    for (const prov of model.provenance || []) {
      addTableRow(prov.label, prov.value, '—', true);
    }
  }

  // --- 2. State banners + Separate Zoom Controls + Canvas (in container) ---
  const stateBox = make('div', undefined, 'graph-state-box');
  stateBox.setAttribute('aria-live', 'polite');

  const zoomTools = make('div', undefined, 'graph-overview-tools graph-control-group');
  zoomTools.setAttribute('role', 'group');
  zoomTools.setAttribute('aria-label', 'Điều khiển thu phóng đồ thị');
  zoomTools.append(make('span', 'Thu phóng:', 'graph-group-label'));

  const zoomOutBtn = make('button', 'Thu nhỏ (−)', 'secondary');
  zoomOutBtn.type = 'button';
  const zoomLabel = make('span', '100%', 'graph-zoom-value');
  const zoomInBtn = make('button', 'Phóng to (+)', 'secondary');
  zoomInBtn.type = 'button';
  const fitBtn = make('button', 'Vừa khung hình', 'secondary');
  fitBtn.type = 'button';
  const expandBtn = make('button', 'Toàn màn hình', 'secondary');
  expandBtn.type = 'button';
  expandBtn.setAttribute('aria-pressed', 'false');

  zoomTools.append(zoomOutBtn, zoomLabel, zoomInBtn, fitBtn, expandBtn);

  const stage = make('div', undefined, 'graph-overview-stage');
  const canvas = make('canvas', undefined, 'graph-overview-canvas');
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', 'Sơ đồ tổng quan các văn bản và quan hệ pháp luật');

  const minimap = make('canvas', undefined, 'graph-minimap');
  minimap.setAttribute('aria-hidden', 'true');

  const tooltip = make('div', undefined, 'graph-overview-tooltip');
  tooltip.hidden = true;

  stage.append(canvas, minimap, tooltip);

  const selectionBar = make('div', undefined, 'graph-overview-selection');
  const selectionText = make('span', 'Nhấp vào một nút văn bản trên đồ thị để xem thông tin hoặc mở chi tiết.', 'meta');
  const inspectBtn = make('button', 'Xem quanh văn bản này', 'primary-compact');
  inspectBtn.type = 'button';
  inspectBtn.hidden = true;
  inspectBtn.addEventListener('click', () => {
    if (model && selectedIndex >= 0 && model.nodes[selectedIndex]) {
      onSelectNode(model.nodes[selectedIndex].id);
    }
  });
  selectionBar.append(selectionText, inspectBtn);

  container.replaceChildren(stateBox, zoomTools, stage, selectionBar);

  function renderStateBanners() {
    stateBox.replaceChildren();
    if (loading) {
      const banner = make('div', 'Đang tải dữ liệu đồ thị quan hệ…', 'graph-state-banner');
      banner.setAttribute('role', 'status');
      stateBox.append(banner);
      return;
    }
    if (loadError) {
      const banner = make('div', undefined, 'graph-state-banner error');
      banner.setAttribute('role', 'alert');
      const retryBtn = make('button', 'Thử lại', 'secondary');
      retryBtn.type = 'button';
      retryBtn.addEventListener('click', () => load(true));
      banner.append(make('span', `Tải dữ liệu đồ thị thất bại: ${loadError}`), retryBtn);
      stateBox.append(banner);
      return;
    }
    if (!model) return;

    if (model.isEmpty) {
      const banner = make('div', undefined, 'graph-state-banner warning');
      const reloadBtn = make('button', 'Tải lại', 'secondary');
      reloadBtn.type = 'button';
      reloadBtn.addEventListener('click', () => load(true));
      banner.append(make('span', 'Chưa nạp dữ liệu đồ thị (0 văn bản).'), reloadBtn);
      stateBox.append(banner);
      return;
    }
    if (model.hasZeroEdges) {
      const banner = make(
        'div',
        `Đã nạp ${fmt.format(model.totalNodes)} văn bản nhưng đồ thị hiện có 0 cạnh quan hệ.`,
        'graph-state-banner warning'
      );
      stateBox.append(banner);
    }
    if (model.semanticDataStatus === 'PILOT') {
      stateBox.append(
        make(
          'div',
          'Quan hệ ngữ nghĩa đang hiển thị từ dữ liệu pilot (thử nghiệm).',
          'graph-state-banner warning'
        )
      );
    } else if (model.semanticDataStatus === 'REVIEW_REQUIRED' || model.semanticReview.length > 0) {
      stateBox.append(
        make(
          'div',
          'Dữ liệu quan hệ ngữ nghĩa có mục cần rà soát trước khi kết luận.',
          'graph-state-banner warning'
        )
      );
    }
  }

  function updateSelectionBar() {
    if (!model || selectedIndex < 0 || !model.nodes[selectedIndex]) {
      selectionText.textContent = 'Nhấp vào một nút văn bản trên đồ thị để xem thông tin hoặc mở chi tiết.';
      inspectBtn.hidden = true;
      return;
    }
    const n = model.nodes[selectedIndex];
    const extra = n.title && n.title !== n.displayTitle ? ` · ${n.title}` : '';
    selectionText.textContent = `Đang chọn: ${n.displayTitle}${extra} (${n.fullTextLabel})`;
    inspectBtn.hidden = false;
  }

  function fitToViewport(resetSelection = false) {
    if (resetSelection) selectedIndex = -1;
    updateSelectionBar();
    if (!positions.length) {
      camera.x = 0;
      camera.y = 0;
      camera.zoom = 1;
      zoomLabel.textContent = '100%';
      renderCanvas();
      return;
    }
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const p of positions) {
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }
    const spanX = Math.max(240, maxX - minX + 120);
    const spanY = Math.max(200, maxY - minY + 120);
    const width = canvas.clientWidth || 800;
    const height = canvas.clientHeight || 520;
    camera.zoom = Math.max(0.15, Math.min(2.5, Math.min(width / spanX, height / spanY)));
    camera.x = (minX + maxX) / 2;
    camera.y = (minY + maxY) / 2;
    zoomLabel.textContent = `${Math.round(camera.zoom * 100)}%`;
    renderCanvas();
  }

  function setZoom(nextZoom, anchorScreenX = null, anchorScreenY = null) {
    const clamped = Math.max(0.12, Math.min(5, nextZoom));
    const width = canvas.clientWidth || 800;
    const height = canvas.clientHeight || 520;
    if (anchorScreenX !== null && anchorScreenY !== null) {
      const worldX = camera.x + (anchorScreenX - width / 2) / camera.zoom;
      const worldY = camera.y + (anchorScreenY - height / 2) / camera.zoom;
      camera.zoom = clamped;
      camera.x = worldX - (anchorScreenX - width / 2) / camera.zoom;
      camera.y = worldY - (anchorScreenY - height / 2) / camera.zoom;
    } else {
      camera.zoom = clamped;
    }
    zoomLabel.textContent = `${Math.round(camera.zoom * 100)}%`;
    renderCanvas();
  }

  zoomInBtn.addEventListener('click', () => setZoom(camera.zoom * 1.25));
  zoomOutBtn.addEventListener('click', () => setZoom(camera.zoom / 1.25));
  fitBtn.addEventListener('click', () => fitToViewport(false));
  expandBtn.addEventListener('click', () => {
    expanded = !expanded;
    const rootPanel = container.closest('.document-graph');
    if (rootPanel) rootPanel.classList.toggle('graph-expanded', expanded);
    expandBtn.setAttribute('aria-pressed', String(expanded));
    expandBtn.textContent = expanded ? 'Thu gọn màn hình' : 'Toàn màn hình';
    resize();
  });

  function worldToScreen(wx, wy, width, height) {
    return {
      x: (wx - camera.x) * camera.zoom + width / 2,
      y: (wy - camera.y) * camera.zoom + height / 2,
    };
  }

  function screenToWorld(sx, sy, width, height) {
    return {
      x: camera.x + (sx - width / 2) / camera.zoom,
      y: camera.y + (sy - height / 2) / camera.zoom,
    };
  }

  function hitTestNode(sx, sy) {
    if (!model || !positions.length) return -1;
    const width = canvas.clientWidth || 800;
    const height = canvas.clientHeight || 520;
    const hitRadius = Math.max(9, 7 * Math.sqrt(camera.zoom));
    for (let i = positions.length - 1; i >= 0; i--) {
      const sp = worldToScreen(positions[i].x, positions[i].y, width, height);
      if (Math.hypot(sp.x - sx, sp.y - sy) <= hitRadius) return i;
    }
    return -1;
  }

  function renderCanvas() {
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.clientWidth || 800;
    const height = canvas.clientHeight || 520;
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    const ctx = canvas.getContext('2d');
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    if (!model || !positions.length) {
      ctx.restore();
      renderMinimap();
      return;
    }

    const enabled = getEnabledTypesForFilter(filterMode);
    const activeNode = selectedIndex >= 0 ? selectedIndex : hoveredIndex;

    // 1. Draw edges (Solid for Document relations; Dashed for Semantic relations)
    for (const [u, v, type] of model.edges) {
      if (!enabled.has(type)) continue;
      const p1 = worldToScreen(positions[u].x, positions[u].y, width, height);
      const p2 = worldToScreen(positions[v].x, positions[v].y, width, height);
      if (
        (p1.x < -60 && p2.x < -60) ||
        (p1.x > width + 60 && p2.x > width + 60) ||
        (p1.y < -60 && p2.y < -60) ||
        (p1.y > height + 60 && p2.y > height + 60)
      ) {
        continue;
      }
      const isHighlighted = activeNode >= 0 && (u === activeNode || v === activeNode);
      const style = getEdgeStyle(type);
      ctx.save();
      ctx.beginPath();
      ctx.strokeStyle = style.color;
      ctx.globalAlpha = activeNode >= 0 ? (isHighlighted ? 0.95 : 0.16) : 0.55;
      ctx.lineWidth = isHighlighted ? 2.2 : 1.15;
      ctx.setLineDash(style.dash);
      ctx.moveTo(p1.x, p1.y);
      ctx.lineTo(p2.x, p2.y);
      ctx.stroke();

      // Arrowhead only for directed document relations
      if (type !== SEMANTIC_RELATION_TYPE && (camera.zoom >= 0.45 || isHighlighted)) {
        const angle = Math.atan2(p2.y - p1.y, p2.x - p1.x);
        const r = isHighlighted ? 8 : 6;
        const ax = p2.x - Math.cos(angle) * r;
        const ay = p2.y - Math.sin(angle) * r;
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.fillStyle = style.color;
        ctx.moveTo(ax, ay);
        ctx.lineTo(ax - 7 * Math.cos(angle - 0.38), ay - 7 * Math.sin(angle - 0.38));
        ctx.lineTo(ax - 7 * Math.cos(angle + 0.38), ay - 7 * Math.sin(angle + 0.38));
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();
    }

    // 2. Draw nodes
    const baseR = Math.max(4, Math.min(11, 5.5 * Math.sqrt(camera.zoom)));
    for (let i = 0; i < positions.length; i++) {
      const sp = worldToScreen(positions[i].x, positions[i].y, width, height);
      if (sp.x < -30 || sp.x > width + 30 || sp.y < -30 || sp.y > height + 30) continue;
      const node = model.nodes[i];
      const isSelected = i === selectedIndex;
      const isHovered = i === hoveredIndex;
      const r = isSelected ? baseR + 3 : isHovered ? baseR + 2 : baseR;

      ctx.beginPath();
      ctx.arc(sp.x, sp.y, r, 0, Math.PI * 2);
      ctx.fillStyle = isSelected ? '#18766c' : node.hasFullText ? '#243c56' : '#8e9faf';
      ctx.fill();

      if (isSelected || isHovered) {
        ctx.lineWidth = 2.5;
        ctx.strokeStyle = isSelected ? '#0f4c45' : '#18766c';
        ctx.stroke();
      }

      if (isSelected || isHovered || camera.zoom >= 1.15) {
        ctx.font = isSelected ? '600 12px Inter, system-ui, sans-serif' : '11px Inter, system-ui, sans-serif';
        ctx.fillStyle = '#172d3a';
        ctx.fillText(node.displayTitle, sp.x + r + 5, sp.y + 4);
      }
    }

    ctx.restore();
    renderMinimap();
  }

  function renderMinimap() {
    const mw = 156;
    const mh = 105;
    const dpr = window.devicePixelRatio || 1;
    if (minimap.width !== Math.round(mw * dpr) || minimap.height !== Math.round(mh * dpr)) {
      minimap.width = Math.round(mw * dpr);
      minimap.height = Math.round(mh * dpr);
    }
    const ctx = minimap.getContext('2d');
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, mw, mh);
    if (!model || !positions.length) {
      ctx.restore();
      return;
    }

    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const p of positions) {
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }
    const pad = 60;
    minX -= pad;
    maxX += pad;
    minY -= pad;
    maxY += pad;
    const scale = Math.min(mw / (maxX - minX || 1), mh / (maxY - minY || 1));
    const ox = (mw - (maxX - minX) * scale) / 2;
    const oy = (mh - (maxY - minY) * scale) / 2;

    ctx.fillStyle = '#647582';
    for (let i = 0; i < positions.length; i++) {
      const mx = ox + (positions[i].x - minX) * scale;
      const my = oy + (positions[i].y - minY) * scale;
      ctx.fillRect(mx - 1, my - 1, 2, 2);
    }

    const cw = canvas.clientWidth || 800;
    const ch = canvas.clientHeight || 520;
    const topLeft = screenToWorld(0, 0, cw, ch);
    const botRight = screenToWorld(cw, ch, cw, ch);
    ctx.strokeStyle = '#18766c';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(
      ox + (topLeft.x - minX) * scale,
      oy + (topLeft.y - minY) * scale,
      (botRight.x - topLeft.x) * scale,
      (botRight.y - topLeft.y) * scale
    );
    ctx.restore();
  }

  // Canvas pointer interactions
  let dragging = false;
  let moved = false;
  let lastClientX = 0;
  let lastClientY = 0;

  canvas.addEventListener('pointerdown', event => {
    dragging = true;
    moved = false;
    lastClientX = event.clientX;
    lastClientY = event.clientY;
    canvas.setPointerCapture(event.pointerId);
  });

  canvas.addEventListener('pointermove', event => {
    const rect = canvas.getBoundingClientRect();
    const sx = event.clientX - rect.left;
    const sy = event.clientY - rect.top;
    if (dragging) {
      const dx = event.clientX - lastClientX;
      const dy = event.clientY - lastClientY;
      if (Math.hypot(dx, dy) > 2) moved = true;
      camera.x -= dx / camera.zoom;
      camera.y -= dy / camera.zoom;
      lastClientX = event.clientX;
      lastClientY = event.clientY;
      tooltip.hidden = true;
      renderCanvas();
      return;
    }
    const hit = hitTestNode(sx, sy);
    if (hit !== hoveredIndex) {
      hoveredIndex = hit;
      canvas.style.cursor = hit >= 0 ? 'pointer' : 'grab';
      renderCanvas();
    }
    if (hit >= 0 && model?.nodes[hit]) {
      const n = model.nodes[hit];
      tooltip.hidden = false;
      tooltip.textContent = `${n.displayTitle}${n.title && n.title !== n.displayTitle ? ' · ' + n.title : ''} (${n.fullTextLabel})`;
      tooltip.style.left = `${Math.min(rect.width - 220, Math.max(8, sx + 12))}px`;
      tooltip.style.top = `${Math.max(8, sy - 28)}px`;
    } else {
      tooltip.hidden = true;
    }
  });

  canvas.addEventListener('pointerup', event => {
    const rect = canvas.getBoundingClientRect();
    const sx = event.clientX - rect.left;
    const sy = event.clientY - rect.top;
    if (dragging && !moved) {
      const hit = hitTestNode(sx, sy);
      selectedIndex = hit;
      updateSelectionBar();
      renderCanvas();
    }
    dragging = false;
  });

  canvas.addEventListener('dblclick', event => {
    const rect = canvas.getBoundingClientRect();
    const hit = hitTestNode(event.clientX - rect.left, event.clientY - rect.top);
    if (hit >= 0 && model?.nodes[hit]) {
      onSelectNode(model.nodes[hit].id);
    }
  });

  canvas.addEventListener('wheel', event => {
    event.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const factor = event.deltaY < 0 ? 1.15 : 1 / 1.15;
    setZoom(camera.zoom * factor, event.clientX - rect.left, event.clientY - rect.top);
  }, {passive: false});

  async function load(force = false) {
    if (model && !force && !loadError) return model;
    const run = ++loadRun;
    loading = true;
    loadError = null;
    renderStateBanners();
    updateOverviewTable();
    try {
      const raw = await request(endpoint);
      if (run !== loadRun) return null;
      model = normalizeOverviewPayload(raw);
      positions = computeGraphLayout(model.nodes, model.edges);
      loading = false;
      renderStateBanners();
      updateOverviewTable();
      fitToViewport(true);
      // A reload started from the graph itself must refresh the surrounding
      // totals and search form too, not only the canvas.
      if (typeof onLoaded === 'function') onLoaded(model);
      return model;
    } catch (error) {
      if (run !== loadRun) return null;
      loading = false;
      loadError = error.message || 'Không thể kết nối tới máy chủ đồ thị.';
      renderStateBanners();
      updateOverviewTable();
      renderCanvas();
      if (typeof onLoaded === 'function') onLoaded(null);
      return null;
    }
  }

  function focus(nodeId) {
    if (!model) return;
    const idx = model.idToIndex.get(nodeId);
    if (idx === undefined || !positions[idx]) return;
    selectedIndex = idx;
    camera.x = positions[idx].x;
    camera.y = positions[idx].y;
    if (camera.zoom < 1.25) camera.zoom = 1.25;
    zoomLabel.textContent = `${Math.round(camera.zoom * 100)}%`;
    updateSelectionBar();
    renderCanvas();
  }

  function resize() {
    renderCanvas();
  }

  function enabledRelations() {
    return Array.from(getEnabledTypesForFilter(filterMode));
  }

  return {load, focus, resize, enabledRelations};
}