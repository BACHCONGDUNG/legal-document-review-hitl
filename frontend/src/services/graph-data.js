// Data reading, validation, and normalization layer for the document graph UI.
// Strictly decoupled from Canvas/DOM rendering and free of hardcoded counts or case IDs.

export const DIRECT_RELATION_TYPES = ['AMENDS', 'SUPPLEMENTS', 'REPEALS', 'CITES', 'BASIS'];
export const SEMANTIC_RELATION_TYPE = 'SEMANTIC';
export const ALL_RELATION_TYPES = [...DIRECT_RELATION_TYPES, SEMANTIC_RELATION_TYPE];

export const RELATION_LABELS = {
  AMENDS: 'Sửa đổi',
  SUPPLEMENTS: 'Bổ sung',
  REPEALS: 'Bãi bỏ',
  CITES: 'Dẫn chiếu',
  BASIS: 'Căn cứ',
  SEMANTIC: 'Quan hệ ngữ nghĩa',
};

export const FULL_TEXT_STATUS_LABELS = {
  AVAILABLE: 'Có toàn văn',
  MISSING_FULL_TEXT: 'Thiếu toàn văn',
  READ_ERROR: 'Lỗi đọc toàn văn',
};

export const EDGE_FILTER_MODES = {
  DOCUMENT: 'document',
  SEMANTIC: 'semantic',
  BOTH: 'both',
};

const STANDARD_ATTRIBUTE_FIELDS = [
  {keys: ['document_type', 'loai_van_ban', 'type'], label: 'Loại văn bản'},
  {keys: ['issuing_body', 'co_quan_ban_hanh', 'issuer'], label: 'Cơ quan ban hành'},
  {keys: ['document_date', 'issued_date', 'ngay_ban_hanh'], label: 'Ngày ban hành'},
  {keys: ['effective_date', 'ngay_hieu_luc'], label: 'Ngày có hiệu lực'},
  {keys: ['validity_status', 'legal_status', 'tinh_trang_hieu_luc'], label: 'Tình trạng hiệu lực (theo metadata)'},
  {keys: ['signer', 'nguoi_ky'], label: 'Người ký'},
];

const EXTRA_ATTRIBUTE_LABELS = {
  field: 'Lĩnh vực',
  domain: 'Lĩnh vực',
  linh_vuc: 'Lĩnh vực',
  version_note: 'Ghi chú phiên bản',
  gazette_number: 'Số công báo',
  gazette_date: 'Ngày công báo',
};

export function getNodeDisplayTitle(node) {
  if (!node) return 'Chưa có dữ liệu';
  return node.number || node.number_raw || node.title || node.id || 'Chưa có dữ liệu';
}

export function getFullTextStatusLabel(status) {
  return FULL_TEXT_STATUS_LABELS[status] || 'Chưa xác định trạng thái toàn văn';
}

export function describeEdgeDirection(relation, isOutgoing, peerLabel) {
  const target = peerLabel || 'văn bản liền kề';
  // A semantic edge only links two provisions by meaning; it has no direction.
  if (relation === 'SEMANTIC') return `Liên kết ngữ nghĩa ↔ ${target}`;
  if (isOutgoing) {
    switch (relation) {
      case 'AMENDS':
        return `Văn bản này sửa đổi → ${target}`;
      case 'SUPPLEMENTS':
        return `Văn bản này bổ sung → ${target}`;
      case 'REPEALS':
        return `Văn bản này bãi bỏ → ${target}`;
      case 'CITES':
        return `Văn bản này dẫn chiếu → ${target}`;
      case 'BASIS':
        return `Văn bản này lấy ${target} làm căn cứ`;
      default:
        return `Văn bản này (${RELATION_LABELS[relation] || relation}) → ${target}`;
    }
  }
  switch (relation) {
    case 'AMENDS':
      return `${target} sửa đổi → văn bản này`;
    case 'SUPPLEMENTS':
      return `${target} bổ sung → văn bản này`;
    case 'REPEALS':
      return `${target} bãi bỏ → văn bản này`;
    case 'CITES':
      return `${target} dẫn chiếu → văn bản này`;
    case 'BASIS':
      return `${target} dùng văn bản này làm căn cứ`;
    default:
      return `${target} (${RELATION_LABELS[relation] || relation}) → văn bản này`;
  }
}

function normalizeEvidenceList(rawEvidence) {
  if (!Array.isArray(rawEvidence)) return [];
  return rawEvidence
    .filter(Boolean)
    .map(item => ({
      document_id: item.document_id || '',
      source_refs: Array.isArray(item.source_refs) ? item.source_refs : [],
      quote: item.quote || '',
      path: item.path || item.relative_path || '',
      article: item.article || '',
      clause: item.clause || '',
      point: item.point || '',
    }));
}

function extractSourceLabel(rawNode) {
  if (!rawNode) return null;
  if (typeof rawNode.source === 'string' && rawNode.source.trim()) return rawNode.source.trim();
  if (rawNode.source && typeof rawNode.source === 'object') {
    return rawNode.source.path || rawNode.source.dataset || rawNode.source.name || null;
  }
  return rawNode.source_path || rawNode.path || null;
}

export function normalizeNode(rawNode, fallbackNode = null) {
  const merged = {...(fallbackNode || {}), ...(rawNode || {})};
  const id = merged.id || '';
  const number = merged.number || merged.number_raw || null;
  const title = merged.title || null;
  const fullTextStatus = merged.full_text_status || null;
  const sourceLabel = extractSourceLabel(merged);

  const rawAttrs = {
    ...(merged.metadata && typeof merged.metadata === 'object' ? merged.metadata : {}),
    ...(merged.attributes && typeof merged.attributes === 'object' ? merged.attributes : {}),
  };
  const evidenceMap = (merged.attribute_evidence && typeof merged.attribute_evidence === 'object')
    ? merged.attribute_evidence
    : {};

  const consumedKeys = new Set([
    'id', 'number', 'number_raw', 'title', 'full_text_status', 'source', 'source_path',
    'path', 'attributes', 'metadata', 'attribute_evidence',
  ]);

  const attributes = [];
  for (const field of STANDARD_ATTRIBUTE_FIELDS) {
    let foundKey = null;
    let rawVal = null;
    for (const k of field.keys) {
      consumedKeys.add(k);
      const candidate = merged[k] !== undefined ? merged[k] : rawAttrs[k];
      if (candidate !== undefined && candidate !== null && String(candidate).trim() !== '') {
        foundKey = k;
        rawVal = candidate;
        break;
      }
    }
    const attrObj = rawVal && typeof rawVal === 'object' && !Array.isArray(rawVal) ? rawVal : null;
    const displayValue = attrObj ? (attrObj.value ?? null) : rawVal;
    const hasValue = displayValue !== undefined && displayValue !== null && String(displayValue).trim() !== '';
    const evidence = normalizeEvidenceList(
      attrObj?.evidence || (foundKey ? evidenceMap[foundKey] : null)
    );
    attributes.push({
      key: foundKey || field.keys[0],
      label: field.label,
      value: hasValue ? String(displayValue) : null,
      missing: !hasValue,
      evidence,
    });
  }

  for (const [key, val] of Object.entries(rawAttrs)) {
    if (consumedKeys.has(key)) continue;
    const attrObj = val && typeof val === 'object' && !Array.isArray(val) ? val : null;
    const displayValue = attrObj ? (attrObj.value ?? null) : val;
    const hasValue = displayValue !== undefined && displayValue !== null && String(displayValue).trim() !== '';
    const evidence = normalizeEvidenceList(attrObj?.evidence || evidenceMap[key]);
    attributes.push({
      key,
      label: EXTRA_ATTRIBUTE_LABELS[key] || key,
      value: hasValue ? String(displayValue) : null,
      missing: !hasValue,
      evidence,
    });
  }

  return {
    id,
    number,
    number_raw: merged.number_raw || null,
    title,
    displayTitle: getNodeDisplayTitle(merged),
    full_text_status: fullTextStatus,
    fullTextLabel: getFullTextStatusLabel(fullTextStatus),
    hasFullText: fullTextStatus === 'AVAILABLE',
    sourceLabel,
    rawSource: merged.source || null,
    attributes,
    hasAnyAttribute: attributes.some(attr => !attr.missing),
  };
}

function extractProvenance(raw) {
  if (!raw || typeof raw !== 'object') return [];
  const entries = [];
  const source = raw.data_source || raw.catalog_source || raw.source || raw.corpus_source;
  if (source) {
    entries.push({
      label: 'Nguồn dữ liệu',
      value: typeof source === 'string' ? source : (source.name || source.path || JSON.stringify(source)),
    });
  }
  const snapshot = raw.snapshot_id || raw.snapshot || raw.graph_version || raw.version;
  if (snapshot) {
    entries.push({
      label: 'Phiên bản / Snapshot',
      value: typeof snapshot === 'string' ? snapshot : (snapshot.id || snapshot.name || JSON.stringify(snapshot)),
    });
  }
  const builtAt = raw.built_at || raw.generated_at || raw.created_at || raw.updated_at;
  if (builtAt) {
    entries.push({
      label: 'Mốc dựng dữ liệu',
      value: String(builtAt),
    });
  }
  return entries;
}

export function resolveSemanticStatusMeta(rawStatusInput, semanticRelationCount, semanticReview = []) {
  const normalized = String(rawStatusInput || '').trim().toUpperCase();
  const fmt = new Intl.NumberFormat('vi-VN');
  const formattedCount = fmt.format(semanticRelationCount);

  let status;
  if (['PILOT', 'PILOT_DATA', 'SAMPLE'].includes(normalized)) {
    status = 'PILOT';
  } else if (normalized === 'CORPUS_RULES') {
    status = 'CORPUS_RULES';
  } else if (['REVIEW_REQUIRED', 'NEEDS_REVIEW', 'PENDING_REVIEW'].includes(normalized)) {
    status = 'REVIEW_REQUIRED';
  } else if (['LOADED', 'AVAILABLE', 'READY', 'INDEXED'].includes(normalized)) {
    status = 'LOADED';
  } else if (['UNLOADED', 'NOT_LOADED', 'NONE', 'MISSING'].includes(normalized)) {
    status = 'UNLOADED';
  } else if (Array.isArray(semanticReview) && semanticReview.length > 0) {
    status = 'REVIEW_REQUIRED';
  } else if (semanticRelationCount > 0) {
    status = 'LOADED';
  } else {
    status = 'UNLOADED';
  }

  switch (status) {
    case 'PILOT':
      return {
        semanticDataStatus: 'PILOT',
        semanticLoaded: true,
        semanticStatusTag: 'dữ liệu pilot',
        semanticSummaryText: `${formattedCount} — dữ liệu pilot`,
      };
    case 'CORPUS_RULES':
      return {
        semanticDataStatus: 'CORPUS_RULES',
        semanticLoaded: true,
        semanticStatusTag: 'quy tắc trên kho',
        semanticSummaryText: `${formattedCount} — quy tắc trên kho`,
      };
    case 'REVIEW_REQUIRED':
      return {
        semanticDataStatus: 'REVIEW_REQUIRED',
        semanticLoaded: true,
        semanticStatusTag: 'cần rà soát',
        semanticSummaryText: `${formattedCount} — cần rà soát`,
      };
    case 'LOADED':
      return {
        semanticDataStatus: 'LOADED',
        semanticLoaded: true,
        semanticStatusTag: 'đã nạp',
        semanticSummaryText: `${formattedCount} — đã nạp`,
      };
    default:
      return {
        semanticDataStatus: 'UNLOADED',
        semanticLoaded: false,
        semanticStatusTag: 'chưa nạp',
        semanticSummaryText: 'Chưa nạp',
      };
  }
}

export function normalizeOverviewPayload(raw) {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Dữ liệu tổng quan đồ thị không hợp lệ.');
  }
  const rawNodes = Array.isArray(raw.nodes) ? raw.nodes : [];
  const nodes = rawNodes.map(n => normalizeNode(n));
  const idToIndex = new Map(nodes.map((n, idx) => [n.id, idx]));

  const rawEdges = Array.isArray(raw.edges) ? raw.edges : [];
  const normalizedEdges = [];
  for (const edge of rawEdges) {
    if (Array.isArray(edge) && edge.length >= 3) {
      const [from, to, type] = edge;
      if (Number.isInteger(from) && Number.isInteger(to) && from >= 0 && to >= 0 && from < nodes.length && to < nodes.length) {
        normalizedEdges.push([from, to, String(type)]);
      }
    } else if (edge && typeof edge === 'object') {
      const from = Number.isInteger(edge.from) ? edge.from : idToIndex.get(edge.source_id);
      const to = Number.isInteger(edge.to) ? edge.to : idToIndex.get(edge.target_id);
      const type = String(edge.type || edge.relation || '');
      if (Number.isInteger(from) && Number.isInteger(to) && type) {
        normalizedEdges.push([from, to, type]);
      }
    }
  }

  const byType = new Map(ALL_RELATION_TYPES.map(t => [t, 0]));
  let documentRelationCount = 0;
  let semanticRelationCount = 0;

  for (const [, , type] of normalizedEdges) {
    byType.set(type, (byType.get(type) || 0) + 1);
    if (type === SEMANTIC_RELATION_TYPE) {
      semanticRelationCount += 1;
    } else {
      documentRelationCount += 1;
    }
  }

  const semanticReview = Array.isArray(raw.semantic_review) ? raw.semantic_review : [];
  const semanticMeta = resolveSemanticStatusMeta(
    raw.semantic_data_status ?? raw.semantic_status,
    semanticRelationCount,
    semanticReview
  );

  const missingFullTextCount = nodes.filter(n => n.full_text_status !== 'AVAILABLE').length;
  const nodesWithoutAttributes = nodes.filter(n => !n.hasAnyAttribute).length;
  const partialReasons = [];
  if (nodes.length > 0 && missingFullTextCount > 0) {
    partialReasons.push(`${new Intl.NumberFormat('vi-VN').format(missingFullTextCount)}/${new Intl.NumberFormat('vi-VN').format(nodes.length)} văn bản chưa có toàn văn`);
  }
  if (!semanticMeta.semanticLoaded) {
    partialReasons.push('chưa nạp dữ liệu quan hệ ngữ nghĩa');
  } else if (semanticMeta.semanticDataStatus === 'PILOT') {
    partialReasons.push('quan hệ ngữ nghĩa đang dùng dữ liệu pilot');
  } else if (semanticMeta.semanticDataStatus === 'REVIEW_REQUIRED') {
    partialReasons.push('quan hệ ngữ nghĩa cần rà soát');
  }
  if (nodes.length > 0 && nodesWithoutAttributes === nodes.length) {
    partialReasons.push('chưa có metadata thuộc tính chi tiết của văn bản');
  }

  return {
    nodes,
    edges: normalizedEdges,
    idToIndex,
    totalNodes: nodes.length,
    totalEdges: normalizedEdges.length,
    documentRelationCount,
    semanticRelationCount,
    ...semanticMeta,
    semanticReview,
    byType,
    provenance: extractProvenance(raw),
    isEmpty: nodes.length === 0,
    isPartial: nodes.length > 0 && partialReasons.length > 0,
    partialReasons,
  };
}

export function getEnabledTypesForFilter(filterMode) {
  if (filterMode === EDGE_FILTER_MODES.DOCUMENT) return new Set(DIRECT_RELATION_TYPES);
  if (filterMode === EDGE_FILTER_MODES.SEMANTIC) return new Set([SEMANTIC_RELATION_TYPE]);
  return new Set(ALL_RELATION_TYPES);
}

export function computeFilteredStats(overviewModel, enabledTypes) {
  if (!overviewModel) {
    return {
      visibleNodes: 0,
      visibleEdges: 0,
      visibleDocumentEdges: 0,
      visibleSemanticEdges: 0,
      visibleByType: new Map(ALL_RELATION_TYPES.map(t => [t, 0])),
    };
  }
  const visibleByType = new Map(ALL_RELATION_TYPES.map(t => [t, 0]));
  let visibleEdges = 0;
  let visibleDocumentEdges = 0;
  let visibleSemanticEdges = 0;

  for (const [, , type] of overviewModel.edges) {
    if (!enabledTypes.has(type)) continue;
    visibleEdges += 1;
    visibleByType.set(type, (visibleByType.get(type) || 0) + 1);
    if (type === SEMANTIC_RELATION_TYPE) visibleSemanticEdges += 1;
    else visibleDocumentEdges += 1;
  }

  return {
    // Nodes remain visible regardless of edge filter, including isolated nodes.
    visibleNodes: overviewModel.totalNodes,
    visibleEdges,
    visibleDocumentEdges,
    visibleSemanticEdges,
    visibleByType,
  };
}

export function normalizeNodeDetailPayload(raw, fallbackNode = null) {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Không đọc được dữ liệu chi tiết văn bản.');
  }
  const node = raw.node ? normalizeNode(raw.node, fallbackNode) : (fallbackNode ? normalizeNode(fallbackNode) : null);
  const neighbors = Array.isArray(raw.neighbors) ? raw.neighbors.map(n => normalizeNode(n)) : [];
  const neighborMap = new Map(neighbors.map(n => [n.id, n]));

  const edges = (Array.isArray(raw.edges) ? raw.edges : []).map(edge => {
    const isOutgoing = node ? edge.source_id === node.id : true;
    const peerId = isOutgoing ? edge.target_id : edge.source_id;
    const peer = neighborMap.get(peerId) || normalizeNode({id: peerId});
    const relation = String(edge.relation || '');
    const isSemantic = relation === SEMANTIC_RELATION_TYPE;
    return {
      ...edge,
      relation,
      isSemantic,
      isOutgoing,
      peerId,
      peer,
      relationLabel: RELATION_LABELS[relation] || relation,
      directionLabel: isSemantic ? '↔ Hai chiều' : isOutgoing ? 'Đi →' : '← Đến',
      directionDescription: describeEdgeDirection(relation, isOutgoing, peer.displayTitle),
      evidence: normalizeEvidenceList(edge.evidence),
      scope: Array.isArray(edge.scope) ? edge.scope : [],
    };
  });

  return {
    node,
    neighbors,
    neighborMap,
    edges,
    total: Number.isFinite(raw.total) ? raw.total : edges.length,
    offset: Number.isFinite(raw.offset) ? raw.offset : 0,
    limit: Number.isFinite(raw.limit) ? raw.limit : 50,
    nodeCount: Number.isFinite(raw.node_count) ? raw.node_count : null,
    edgeCount: Number.isFinite(raw.edge_count) ? raw.edge_count : null,
    semanticReview: Array.isArray(raw.semantic_review) ? raw.semantic_review : [],
  };
}