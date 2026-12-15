import {createGraphRenderer, relationStyles} from './document-graph-renderer.js';
import {
  DIRECT_RELATION_TYPES,
  EDGE_FILTER_MODES,
  RELATION_LABELS,
  computeFilteredStats,
  getEnabledTypesForFilter,
  normalizeOverviewPayload,
} from '../services/graph-data.js';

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

function createLegendElement(make) {
  const legend = make('div', undefined, 'graph-legend');
  legend.setAttribute('aria-label', 'Chú giải ký hiệu sơ đồ');

  const items = [
    {
      label: 'Quan hệ văn bản (nét liền · A → B: văn bản A tác động/dẫn chiếu B)',
      color: relationStyles.AMENDS.color,
      dash: '',
      arrow: true,
    },
    {
      label: 'Quan hệ ngữ nghĩa (nét đứt · cạnh hai chiều, liên kết quy định giữa A và B)',
      color: relationStyles.SEMANTIC.color,
      dash: '7 3 2 3',
      arrow: false,
    },
  ];

  for (const item of items) {
    const entry = make('span', undefined, 'graph-legend-item');
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('width', '36');
    svg.setAttribute('height', '12');
    svg.setAttribute('viewBox', '0 0 36 12');
    svg.setAttribute('aria-hidden', 'true');
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('x1', '1');
    line.setAttribute('y1', '6');
    line.setAttribute('x2', item.arrow ? '29' : '35');
    line.setAttribute('y2', '6');
    line.setAttribute('stroke', item.color);
    line.setAttribute('stroke-width', '2.4');
    if (item.dash) line.setAttribute('stroke-dasharray', item.dash);
    svg.append(line);
    if (item.arrow) {
      const arrow = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      arrow.setAttribute('d', 'M 27 2 L 35 6 L 27 10 z');
      arrow.setAttribute('fill', item.color);
      svg.append(arrow);
    }
    entry.append(svg, make('span', item.label));
    legend.append(entry);
  }

  const nodeAvailable = make('span', undefined, 'graph-legend-item');
  const dotAvail = make('span', '', 'graph-legend-dot available');
  nodeAvailable.append(dotAvail, make('span', 'Văn bản có toàn văn'));

  const nodeMissing = make('span', undefined, 'graph-legend-item');
  const dotMiss = make('span', '', 'graph-legend-dot missing');
  nodeMissing.append(dotMiss, make('span', 'Chưa có toàn văn'));

  legend.append(nodeAvailable, nodeMissing);
  return legend;
}

export function createGraphOverview(container, make, request, openNodeDetail, filterPanel, onFilterChange, onStateNotice) {
  const number = new Intl.NumberFormat('vi-VN');
  const percent = new Intl.NumberFormat('vi-VN', {style: 'percent'});

  // 1. Non-action Overview Info Trigger + Accessible Hover/Focus/Touch Popover
  const infoAnchor = make('div', undefined, 'graph-info-anchor');
  const infoTrigger = make('div', 'ⓘ Tổng quan dữ liệu đồ thị', 'graph-info-trigger');
  infoTrigger.tabIndex = 0;
  infoTrigger.setAttribute('role', 'button');
  infoTrigger.setAttribute('aria-expanded', 'false');
  infoTrigger.setAttribute('aria-controls', 'graph-overview-info-popover');
  infoTrigger.setAttribute('aria-label', 'Thông tin tổng quan đồ thị. Di chuột, đưa tiêu điểm hoặc chạm để xem; bấm không thực hiện hành động.');

  const infoPopover = make('div', undefined, 'graph-info-popover');
  infoPopover.id = 'graph-overview-info-popover';
  infoPopover.setAttribute('role', 'region');
  infoPopover.setAttribute('aria-label', 'Chi tiết số liệu tổng quan đồ thị');
  infoPopover.hidden = true;
  infoAnchor.append(infoTrigger, infoPopover);

  let touchPinned = false;
  function setInfoOpen(open) {
    infoPopover.hidden = !open;
    infoTrigger.setAttribute('aria-expanded', String(open));
  }

  // Click performs NO action
  infoTrigger.addEventListener('click', event => {
    event.preventDefault();
  });

  // Mouse hover opens/closes
  infoAnchor.addEventListener('mouseenter', () => {
    if (!touchPinned) setInfoOpen(true);
  });
  infoAnchor.addEventListener('mouseleave', () => {
    if (!touchPinned && !infoAnchor.contains(document.activeElement)) setInfoOpen(false);
  });

  // Keyboard focus opens/closes
  infoAnchor.addEventListener('focusin', () => setInfoOpen(true));
  infoAnchor.addEventListener('focusout', event => {
    if (!infoAnchor.contains(event.relatedTarget)) {
      touchPinned = false;
      setInfoOpen(false);
    }
  });
  infoAnchor.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      touchPinned = false;
      setInfoOpen(false);
    }
  });

  // Touch screen support
  infoTrigger.addEventListener('pointerdown', event => {
    if (event.pointerType === 'touch' || event.pointerType === 'pen') {
      event.preventDefault();
      touchPinned = !touchPinned;
      setInfoOpen(touchPinned);
    }
  });
  document.addEventListener('pointerdown', event => {
    if (touchPinned && !infoAnchor.contains(event.target)) {
      touchPinned = false;
      setInfoOpen(false);
    }
  });

  // 2. Three-option Edge Filter ("Quan hệ văn bản", "Quan hệ ngữ nghĩa", "Cả hai") + Fixed Legend
  let currentFilterMode = EDGE_FILTER_MODES.BOTH;
  let enabled = getEnabledTypesForFilter(currentFilterMode);

  const filterBar = make('div', undefined, 'graph-filter-bar');
  const filterGroup = make('div', undefined, 'graph-filter-radios');
  filterGroup.setAttribute('role', 'radiogroup');
  filterGroup.setAttribute('aria-label', 'Bộ lọc loại cạnh quan hệ');

  const filterOptions = [
    {mode: EDGE_FILTER_MODES.DOCUMENT, label: 'Quan hệ văn bản'},
    {mode: EDGE_FILTER_MODES.SEMANTIC, label: 'Quan hệ ngữ nghĩa'},
    {mode: EDGE_FILTER_MODES.BOTH, label: 'Cả hai'},
  ];

  const filterButtons = new Map();
  for (const opt of filterOptions) {
    const btn = make('button', opt.label, 'graph-filter-option');
    btn.type = 'button';
    btn.setAttribute('role', 'radio');
    btn.setAttribute('aria-checked', String(opt.mode === currentFilterMode));
    btn.disabled = true;
    btn.addEventListener('click', () => {
      if (currentFilterMode === opt.mode) return;
      currentFilterMode = opt.mode;
      enabled = getEnabledTypesForFilter(currentFilterMode);
      for (const [m, el] of filterButtons.entries()) {
        el.setAttribute('aria-checked', String(m === currentFilterMode));
      }
      applyFilterUpdate();
    });
    filterButtons.set(opt.mode, btn);
    filterGroup.append(btn);
  }

  filterBar.append(filterGroup, infoAnchor);
  const legend = createLegendElement(make);
  filterPanel.append(filterBar, legend);

  // 3. Stage, Toolbar, Overlap Disambiguation & Selection Bar
  const toolbar = make('div', undefined, 'graph-overview-tools');
  const message = make('p', undefined, 'meta');
  message.setAttribute('role', 'status');
  const overlapPicker = make('div', undefined, 'graph-overlap-picker');
  overlapPicker.hidden = true;
  const stage = make('div', undefined, 'graph-overview-stage');
  const canvas = make('canvas', undefined, 'graph-overview-canvas');
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label', 'Sơ đồ toàn bộ đồ thị văn bản');
  const map = make('canvas', undefined, 'graph-minimap');
  map.setAttribute('aria-label', 'Bản đồ nhỏ của khung đang xem');
  const tooltip = make('div', '', 'graph-overview-tooltip');
  tooltip.hidden = true;
  stage.append(canvas, map, tooltip);

  const selected = make('div', undefined, 'graph-overview-selection');
  selected.setAttribute('aria-live', 'polite');

  const ctx = canvas.getContext('2d');
  const mapCtx = map.getContext('2d');

  let overviewModel = null;
  let renderer = null;
  let layout = null;
  let pending = null;
  let mapTransform = null;
  let width = 1, height = 1, dpr = 1, fitScale = 1;
  let scale = 1, x = 0, y = 0, frame = 0, idleTimer = 0;
  let active = null, pointer = null, detailed = false, hasFittedOnce = false;

  function button(label, action, css = 'secondary') {
    const control = make('button', label, css);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }

  function renderInfoPopover() {
    infoPopover.replaceChildren();
    if (!overviewModel) {
      infoPopover.append(make('p', 'Đang tải thông tin tổng quan đồ thị…', 'meta'));
      return;
    }
    const filtered = computeFilteredStats(overviewModel, enabled);

    infoPopover.append(make('h4', 'Tổng quan dữ liệu sơ đồ văn bản'));

    const table = make('table', undefined, 'graph-overview-table');
    const thead = make('thead');
    const headRow = make('tr');
    headRow.append(
      make('th', 'Chỉ số'),
      make('th', 'Dữ liệu đã nạp'),
      make('th', 'Đang hiển thị')
    );
    thead.append(headRow);
    table.append(thead);

    const tbody = make('tbody');
    function addRow(label, loadedText, visibleText, sub = false) {
      const tr = make('tr', undefined, sub ? 'sub-row' : '');
      tr.append(
        make('td', label),
        make('td', loadedText),
        make('td', visibleText)
      );
      tbody.append(tr);
    }

    addRow(
      'Tổng số văn bản / nút',
      number.format(overviewModel.totalNodes),
      number.format(filtered.visibleNodes)
    );
    addRow(
      'Tổng số cạnh',
      number.format(overviewModel.totalEdges),
      number.format(filtered.visibleEdges)
    );
    addRow(
      'Cạnh quan hệ văn bản',
      number.format(overviewModel.documentRelationCount),
      number.format(filtered.visibleDocumentEdges)
    );
    addRow(
      'Cạnh quan hệ ngữ nghĩa',
      overviewModel.semanticSummaryText,
      overviewModel.semanticLoaded
        ? number.format(filtered.visibleSemanticEdges)
        : 'Chưa nạp dữ liệu quan hệ ngữ nghĩa'
    );

    for (const type of DIRECT_RELATION_TYPES) {
      const loadedCount = overviewModel.byType.get(type) || 0;
      const visibleCount = filtered.visibleByType.get(type) || 0;
      addRow(
        '· ' + (RELATION_LABELS[type] || type),
        number.format(loadedCount),
        number.format(visibleCount),
        true
      );
    }
    table.append(tbody);
    infoPopover.append(table);

    if (!overviewModel.semanticLoaded) {
      infoPopover.append(
        make('p', 'Chưa nạp dữ liệu quan hệ ngữ nghĩa; chỉ số trên không khẳng định toàn kho không có quan hệ ngữ nghĩa.', 'meta')
      );
    }

    if (overviewModel.provenance.length) {
      const metaList = make('dl', undefined, 'graph-provenance-list');
      for (const item of overviewModel.provenance) {
        metaList.append(make('dt', item.label), make('dd', item.value));
      }
      infoPopover.append(metaList);
    } else {
      infoPopover.append(make('p', 'Nguồn/mốc dựng: Backend chưa trả trường snapshot riêng.', 'meta'));
    }
  }

  function updateSelection() {
    if (active === null || !overviewModel || !renderer) {
      selected.replaceChildren();
      return;
    }
    const node = overviewModel.nodes[active];
    const edges = renderer.incident[active].filter(edge => enabled.has(edge.type));
    const outgoing = edges.filter(edge => edge.from === active).length;
    selected.replaceChildren(
      make('strong', node.displayTitle),
      make('span', `${node.fullTextLabel} · ${number.format(outgoing)} cạnh đi · ${number.format(edges.length - outgoing)} cạnh đến`, 'meta'),
      button('Mở thông tin văn bản', () => openNodeDetail(node.id, getViewportState()), 'primary-compact'),
      button('Bỏ chọn', () => {
        active = null;
        overlapPicker.hidden = true;
        updateSelection();
        redraw();
      })
    );
  }

  function applyFilterUpdate() {
    if (!overviewModel || !renderer) return;
    const filtered = computeFilteredStats(overviewModel, enabled);
    let statusLine = `Đang hiện ${number.format(filtered.visibleNodes)} nút (giữ cả nút đứng riêng) · ${number.format(filtered.visibleEdges)} / ${number.format(overviewModel.totalEdges)} cạnh`;
    if (currentFilterMode === EDGE_FILTER_MODES.SEMANTIC && !overviewModel.semanticLoaded) {
      statusLine += ' · Chưa nạp dữ liệu quan hệ ngữ nghĩa';
    }
    message.textContent = statusLine;
    renderInfoPopover();
    updateSelection();
    redraw(true);
    if (onFilterChange) onFilterChange(enabled);
  }

  const zoomValue = make('output', '100%', 'graph-zoom-value');
  zoomValue.setAttribute('aria-label', 'Mức thu phóng');
  const panel = container.closest('.document-graph');
  const expand = button('Toàn màn hình', () => {
    setExpanded(!panel.classList.contains('graph-expanded'));
  });
  expand.setAttribute('aria-pressed', 'false');
  function setExpanded(expanded) {
    panel.classList.toggle('graph-expanded', expanded);
    expand.textContent = expanded ? 'Thoát toàn màn hình' : 'Toàn màn hình';
    expand.setAttribute('aria-pressed', String(expanded));
    resize();
    expand.focus();
  }
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && panel.classList.contains('graph-expanded')) setExpanded(false);
  });

  toolbar.append(
    button('Thu nhỏ', () => zoom(1 / 1.4)),
    zoomValue,
    button('Phóng to', () => zoom(1.4)),
    button('Vừa khung', fit),
    expand
  );

  container.append(
    toolbar,
    message,
    overlapPicker,
    stage,
    selected,
    make('p', 'Kéo để di chuyển, cuộn chuột để thu phóng. Bấm vào một nút để mở màn hình thông tin chi tiết văn bản.', 'meta')
  );

  function paint() {
    frame = 0;
    if (!renderer || container.hidden || !width || !height) return;
    const zoomRatio = scale / fitScale;
    renderer.draw({
      width,
      height,
      dpr,
      x,
      y,
      scale,
      enabled,
      active,
      detailed: detailed && zoomRatio >= 2.2,
      showLabels: detailed && zoomRatio >= 2.8,
    });
    if (mapCtx) {
      const mw = map.clientWidth, mh = map.clientHeight;
      if (mw > 0 && mh > 0) {
        mapTransform = renderer.drawMap(
          mw,
          mh,
          {left: -x / scale, top: -y / scale, width: width / scale, height: height / scale},
          dpr
        );
      }
    }
  }

  function redraw(interacting = false) {
    if (interacting) {
      detailed = false;
      clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        detailed = true;
        redraw();
      }, 140);
    }
    if (!frame) frame = requestAnimationFrame(paint);
  }

  function updateZoom() {
    zoomValue.textContent = percent.format(scale / fitScale);
  }

  function fit() {
    if (!renderer || !width || !height) return;
    fitScale = Math.min(width / renderer.worldWidth, height / renderer.worldHeight) * 0.96;
    scale = fitScale;
    x = (width - renderer.worldWidth * scale) / 2 - renderer.bounds.left * scale;
    y = (height - renderer.worldHeight * scale) / 2 - renderer.bounds.top * scale;
    hasFittedOnce = true;
    tooltip.hidden = true;
    updateZoom();
    redraw(true);
  }

  function resize() {
    if (container.hidden || !renderer) return;
    const nextW = canvas.clientWidth;
    const nextH = canvas.clientHeight;
    if (!nextW || !nextH) return;

    const resized = width !== nextW || height !== nextH;
    const prevFit = fitScale || 1;
    const centerX = (width / 2 - x) / scale;
    const centerY = (height / 2 - y) / scale;
    const ratio = scale / prevFit;

    width = nextW;
    height = nextH;
    dpr = Math.min(2, window.devicePixelRatio || 1);

    function buffer(surface, w, h) {
      const bw = Math.max(1, Math.round(w * dpr));
      const bh = Math.max(1, Math.round(h * dpr));
      if (surface.width !== bw) surface.width = bw;
      if (surface.height !== bh) surface.height = bh;
    }
    buffer(canvas, width, height);
    buffer(map, map.clientWidth, map.clientHeight);
    fitScale = Math.min(width / renderer.worldWidth, height / renderer.worldHeight) * 0.96;

    if (!hasFittedOnce) {
      fit();
    } else if (resized && ratio > 1.01) {
      scale = fitScale * ratio;
      x = width / 2 - centerX * scale;
      y = height / 2 - centerY * scale;
      updateZoom();
      redraw(true);
    } else if (resized) {
      fit();
    } else {
      redraw();
    }
  }

  function zoom(factor, aroundX = width / 2, aroundY = height / 2) {
    if (!renderer) return;
    const next = Math.min(Math.max(scale * factor, fitScale * 0.6), fitScale * 32);
    x = aroundX - (aroundX - x) * next / scale;
    y = aroundY - (aroundY - y) * next / scale;
    scale = next;
    tooltip.hidden = true;
    updateZoom();
    redraw(true);
  }

  function moveTo(px, py) {
    x = width / 2 - px * scale;
    y = height / 2 - py * scale;
    tooltip.hidden = true;
    redraw(true);
  }

  function select(index, center = false) {
    active = index;
    if (center && layout?.positions[index]) {
      scale = Math.max(scale, fitScale * 4);
      updateZoom();
      moveTo(...layout.positions[index]);
    }
    updateSelection();
    redraw();
  }

  function getViewportState() {
    return {x, y, scale, active};
  }

  function restoreViewportState(saved) {
    if (!saved || !renderer) return;
    x = saved.x;
    y = saved.y;
    scale = saved.scale;
    active = saved.active;
    updateZoom();
    updateSelection();
    redraw(true);
  }

  function showOverlapChoices(candidateIndices) {
    overlapPicker.replaceChildren();
    if (!candidateIndices || candidateIndices.length <= 1) {
      overlapPicker.hidden = true;
      return;
    }
    overlapPicker.hidden = false;
    overlapPicker.append(
      make('span', `Có ${candidateIndices.length} văn bản gần vị trí vừa bấm — chọn chính xác:`, 'meta')
    );
    for (const idx of candidateIndices.slice(0, 8)) {
      const node = overviewModel.nodes[idx];
      overlapPicker.append(
        button(node.displayTitle, () => {
          overlapPicker.hidden = true;
          select(idx);
          openNodeDetail(node.id, getViewportState());
        }, 'graph-node')
      );
    }
  }

  function load(forceReload = false) {
    if (overviewModel && !forceReload) {
      resize();
      return Promise.resolve(overviewModel);
    }
    if (!ctx) {
      message.textContent = 'Trình duyệt này chưa hỗ trợ Canvas.';
      if (onStateNotice) onStateNotice({state: 'error', error: 'Trình duyệt không hỗ trợ Canvas.'});
      return Promise.resolve(null);
    }
    if (pending) return pending;

    message.textContent = 'Đang tải toàn bộ đồ thị…';
    if (onStateNotice) onStateNotice({state: 'loading'});

    pending = request('/api/demo/document-graph/overview')
      .then(rawResult => {
        const model = normalizeOverviewPayload(rawResult);
        overviewModel = model;
        layout = arrange(model.nodes, model.edges);
        const geometry = edgeGeometry(layout.positions, model.edges);
        renderer = createGraphRenderer(ctx, mapCtx, layout, geometry, model.nodes);

        for (const btn of filterButtons.values()) btn.disabled = false;
        hasFittedOnce = false;
        resize();
        applyFilterUpdate();

        if (model.isEmpty) {
          if (onStateNotice) onStateNotice({state: 'empty', model});
        } else if (model.isPartial) {
          if (onStateNotice) onStateNotice({state: 'partial', model});
        } else {
          if (onStateNotice) onStateNotice({state: 'ready', model});
        }
        return model;
      })
      .catch(error => {
        message.textContent = '';
        renderInfoPopover();
        if (onStateNotice) onStateNotice({state: 'error', error: error.message});
        return null;
      })
      .finally(() => {
        pending = null;
      });

    return pending;
  }

  function hitAllAtEvent(event) {
    const rect = canvas.getBoundingClientRect();
    return renderer.hitAll(
      (event.clientX - rect.left - x) / scale,
      (event.clientY - rect.top - y) / scale,
      Math.max(10 / scale, 7)
    );
  }

  function showTooltip(event) {
    const index = hitAllAtEvent(event).nearest;
    tooltip.hidden = index === null;
    if (index === null) return;
    const node = overviewModel.nodes[index];
    const visibleIncident = renderer.incident[index].filter(e => enabled.has(e.type)).length;
    tooltip.textContent = `${node.displayTitle} · ${node.fullTextLabel} · ${number.format(visibleIncident)} cạnh đang hiện`;
    const box = stage.getBoundingClientRect();
    tooltip.style.left = Math.max(4, Math.min(event.clientX - box.left + 12, box.width - tooltip.offsetWidth - 5)) + 'px';
    tooltip.style.top = Math.max(4, event.clientY - box.top - 32) + 'px';
  }

  new ResizeObserver(resize).observe(canvas);

  canvas.addEventListener('wheel', event => {
    event.preventDefault();
    zoom(event.deltaY < 0 ? 1.2 : 1 / 1.2, event.offsetX, event.offsetY);
  }, {passive: false});

  canvas.addEventListener('pointerdown', event => {
    if (!renderer || !event.isPrimary || event.button !== 0) return;
    canvas.setPointerCapture(event.pointerId);
    tooltip.hidden = true;
    pointer = {id: event.pointerId, startX: event.clientX, startY: event.clientY, x, y, moved: false};
  });

  canvas.addEventListener('pointermove', event => {
    if (!renderer) return;
    if (!pointer) {
      if (event.pointerType === 'mouse') showTooltip(event);
      return;
    }
    if (pointer.id !== event.pointerId) return;
    const dx = event.clientX - pointer.startX;
    const dy = event.clientY - pointer.startY;
    if (Math.hypot(dx, dy) < 4 && !pointer.moved) return;
    pointer.moved = true;
    x = pointer.x + dx;
    y = pointer.y + dy;
    redraw(true);
  });

  canvas.addEventListener('pointerleave', () => {
    tooltip.hidden = true;
  });

  canvas.addEventListener('pointerup', event => {
    if (pointer?.id !== event.pointerId) return;
    if (!pointer.moved) {
      const {nearest, candidates} = hitAllAtEvent(event);
      if (nearest !== null) {
        const snapshotBeforeOpen = getViewportState();
        select(nearest);
        if (candidates.length > 1) {
          showOverlapChoices(candidates);
        } else {
          overlapPicker.hidden = true;
          openNodeDetail(overviewModel.nodes[nearest].id, snapshotBeforeOpen);
        }
      } else {
        overlapPicker.hidden = true;
      }
    }
    pointer = null;
  });

  canvas.addEventListener('lostpointercapture', () => {
    pointer = null;
  });

  canvas.addEventListener('keydown', event => {
    const keys = {ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowUp: [0, 40], ArrowDown: [0, -40]};
    if (!renderer) return;
    if (event.key in keys) {
      event.preventDefault();
      x += keys[event.key][0];
      y += keys[event.key][1];
      redraw(true);
    } else if (['+', '=', '-', '0'].includes(event.key)) {
      event.preventDefault();
      if (event.key === '0') fit();
      else zoom(event.key === '-' ? 1 / 1.4 : 1.4);
    } else if (event.key === 'Enter' && active !== null && overviewModel?.nodes[active]) {
      event.preventDefault();
      openNodeDetail(overviewModel.nodes[active].id, getViewportState());
    }
  });

  map.addEventListener('click', event => {
    if (!mapTransform) return;
    moveTo((event.offsetX - mapTransform.x) / mapTransform.scale, (event.offsetY - mapTransform.y) / mapTransform.scale);
  });

  return {
    load,
    resize,
    enabledRelations: () => [...enabled],
    getModel: () => overviewModel,
    getViewportState,
    restoreViewportState,
    async focus(id) {
      const model = await load();
      const index = model?.idToIndex?.get(id);
      if (index !== undefined) select(index, true);
    },
  };
}