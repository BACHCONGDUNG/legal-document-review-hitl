// Small same-origin demo UI. All document text is rendered as text nodes, never HTML.
const $ = selector => document.querySelector(selector);
const STEPS = ['documents', 'diff', 'conclusion'];
const ANALYSIS_RESUME_KEY = 'hci.analysis.resume.v1';
const state = {
  v1: [],
  s: [],
  references: [],
  busy: false,
  reviewSaving: false,
  reportExporting: false,
  config: null,
  configFailed: false,
  report: null,
  lookup: null,
  activeStep: 'documents',
  hasAutoAdvancedToDiff: false,
  activeDiffTargetId: null,
  stepScroll: {documents: 0, diff: 0, conclusion: 0},
  returnToConclusion: null,
};
const labels = {SUCCESS: 'Hoàn thành', PARTIAL: 'Cần kiểm tra thêm', FAILED: 'Xử lý thất bại'};
const statusDetails = {
  SUCCESS: 'Các mục đã có thể hiển thị theo dữ liệu backend trả về.',
  PARTIAL: 'Một số mục hoặc căn cứ chưa đủ để kết luận; không đồng nghĩa không có thay đổi.',
  FAILED: 'Chưa tạo được mục phân tích dùng được; các chỉ dẫn đã nhận diện và lý do chưa xử lý được giữ bên dưới.'
};
const operations = {AMEND: 'Sửa đổi', ADD: 'Bổ sung', REPEAL: 'Bãi bỏ', UNRESOLVED: 'Chưa xác định thao tác'};
const groups = {TIME_QUANTITY:'Thời gian / số lượng', SUBJECT_OBJECT:'Chủ thể / đối tượng',
  RIGHTS_DUTIES_ACTIONS:'Quyền / nghĩa vụ', CONDITIONS_EXCEPTIONS:'Điều kiện / ngoại lệ',
  PROCEDURE_AUTHORITY:'Thủ tục / thẩm quyền', CONSEQUENCES_SANCTIONS:'Hậu quả / chế tài',
  DEFINITIONS_REFERENCES:'Định nghĩa / dẫn chiếu', SCOPE_EFFECT_TRANSITION:'Phạm vi / hiệu lực', WORDING_ONLY:'Chỉ đổi diễn đạt'};

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined && text !== null) result.textContent = String(text);
  if (className) result.className = className;
  return result;
}
function message(text = '', error = false) {
  const box = $('#form-message');
  box.textContent = text; box.className = `message${error ? ' error' : ''}`; box.hidden = !text;
}
function stepNotice(text = '', {warning = false, showBackToDocs = false} = {}) {
  const box = $('#step-notice');
  if (!box) return;
  box.replaceChildren();
  if (!text) {
    box.hidden = true;
    return;
  }
  box.className = `step-notice${warning ? ' warning' : ''}`;
  box.append(node('span', text));
  if (showBackToDocs) {
    const btn = node('button', 'Về bước Tài liệu để chọn V1', 'secondary compact-btn');
    btn.type = 'button';
    btn.addEventListener('click', () => {
      stepNotice('');
      setActiveStep('documents', {focusTab: true});
    });
    box.append(btn);
  }
  box.hidden = false;
}

function reportHasTextDiff(report) {
  return Boolean(report && Array.isArray(report.results) && report.results.some(r => r.text_diff !== null));
}

function getTargetProgress() {
  const targets = state.lookup?.targets || [];
  const total = targets.length;
  const withDiff = targets.filter(t => reportHasTextDiff(t.report)).length;
  const unresolvedCount = (state.lookup?.unresolved || state.lookup?.unresolved_amendments || []).length;
  return {total, withDiff, unresolvedCount};
}

function hasAnyTextDiff() {
  if (reportHasTextDiff(state.report)) return true;
  return (state.lookup?.targets || []).some(t => reportHasTextDiff(t.report));
}

function getStepStates() {
  const unlocked = hasAnyTextDiff();
  const {total, withDiff, unresolvedCount} = getTargetProgress();
  const hasLookup = Boolean(state.lookup);

  // Every target has a comparison; the stricter form also wants no unresolved instruction.
  const allTargetsHaveDiff = hasLookup ? (total > 0 && withDiff === total) : unlocked;
  const allTargetsCompared = allTargetsHaveDiff && (!hasLookup || unresolvedCount === 0);

  // Step 1: Tài liệu — being able to open the next step is not the same as having every
  // document ready, so a target still missing its V1 keeps step 1 unfinished. Instructions
  // that stay unresolved are a reading problem, not a missing document, and belong to
  // steps 2 and 3.
  const docsComplete = unlocked && allTargetsHaveDiff;
  const docsSub = hasLookup
    ? `${withDiff}/${total} đích đã đối chiếu`
    : (state.report ? 'Đã đối chiếu V1 – S' : 'Chuẩn bị S & chọn V1');

  // Step 2: Trước – sau — unlocked when >= 1 target has Text Diff; complete only when all targets & items resolved
  const allItemsHaveDiff = reportHasTextDiff(state.report)
    && (state.report.results || []).every(r => r.text_diff !== null);
  const diffComplete = unlocked && allTargetsCompared && allItemsHaveDiff;
  const diffSub = !unlocked
    ? 'Cần có Text Diff'
    : (hasLookup ? `${withDiff}/${total} đích có đối chiếu` : `${(state.report?.results || []).filter(r => r.text_diff !== null).length} vị trí đã đối chiếu`);

  // Step 3: Kết luận — unlocked when >= 1 target has Text Diff; complete only when status is SUCCESS & all targets compared
  const activeSummaryReport = state.lookup?.analysis_id ? state.lookup : state.report;
  const conclusionComplete = unlocked && allTargetsCompared && activeSummaryReport?.status === 'SUCCESS';
  const conclusionSub = !unlocked
    ? 'Cần có Text Diff'
    : (conclusionComplete ? 'Đã đủ căn cứ tổng hợp' : 'Cần người rà soát kiểm tra');

  return {
    documents: {unlocked: true, complete: docsComplete, sub: docsSub},
    diff: {unlocked, complete: diffComplete, sub: diffSub},
    conclusion: {unlocked, complete: conclusionComplete, sub: conclusionSub},
  };
}

function lockedStepReason() {
  if (state.lookup && (state.lookup.targets || []).length > 0) {
    return 'Chưa mở khóa bước này vì chưa có văn bản đích nào có kết quả đối chiếu chữ (Text Diff). Hãy chọn ứng viên hoặc bổ sung file V1 ở bước Tài liệu.';
  }
  if (state.s.length) {
    return 'Chưa mở khóa bước này vì chưa có dữ liệu đối chiếu chữ (Text Diff). Hãy bấm Tìm văn bản gốc (hoặc Bắt đầu đối chiếu) rồi xác nhận V1 ở bước Tài liệu.';
  }
  return 'Chưa mở khóa bước này vì chưa có dữ liệu đối chiếu chữ (Text Diff). Hãy nộp văn bản S và chọn V1 ở bước Tài liệu.';
}

function updateStepUI() {
  const states = getStepStates();
  if (!states[state.activeStep]?.unlocked) {
    state.activeStep = 'documents';
  }
  const active = state.activeStep;

  for (const step of STEPS) {
    const tab = document.getElementById(`step-tab-${step}`);
    const stateBadge = document.getElementById(`step-state-${step}`);
    const subEl = document.getElementById(`step-sub-${step}`);
    const info = states[step];
    const isSelected = active === step;

    if (tab) {
      tab.setAttribute('aria-selected', String(isSelected));
      tab.setAttribute('aria-disabled', String(!info.unlocked));
      tab.classList.toggle('active', isSelected);
      tab.classList.toggle('completed', info.complete);
      tab.classList.toggle('locked', !info.unlocked);
      tab.tabIndex = isSelected ? 0 : -1;
    }
    if (stateBadge) {
      if (isSelected) {
        stateBadge.textContent = info.complete ? '▸ Đang xem · ✓' : '▸ Đang xem';
      } else if (!info.unlocked) {
        stateBadge.textContent = '🔒 Chưa mở';
      } else if (info.complete) {
        stateBadge.textContent = '✓ Đã xong';
      } else {
        stateBadge.textContent = 'Chưa xong';
      }
    }
    if (subEl) {
      subEl.textContent = info.sub;
    }
  }

  const stepDocsPanel = $('#step-documents');
  const lookupRoot = $('#target-lookup');
  const lookupDocsPanel = $('#target-lookup-docs');
  const conclusionPanel = $('#step-conclusion');
  const resultsPanel = $('#results');

  if (stepDocsPanel) {
    stepDocsPanel.hidden = active !== 'documents';
    stepDocsPanel.setAttribute('aria-hidden', String(active !== 'documents'));
  }
  if (lookupDocsPanel) {
    lookupDocsPanel.hidden = active !== 'documents' || !state.lookup;
  }
  if (conclusionPanel) {
    conclusionPanel.hidden = active !== 'conclusion';
    conclusionPanel.setAttribute('aria-hidden', String(active !== 'conclusion'));
  }
  if (lookupRoot) {
    // The conclusion panel is a sibling now, so this block only carries the target list.
    lookupRoot.hidden = !(Boolean(state.lookup) && active === 'documents');
  }
  if (resultsPanel) {
    const showDiff = active === 'diff' && states.diff.unlocked;
    resultsPanel.hidden = !showDiff;
    resultsPanel.setAttribute('aria-hidden', String(!showDiff));
  }
}

function rememberAnalysis() {
  if (!state.lookup?.analysis_id) return;
  try {
    sessionStorage.setItem(ANALYSIS_RESUME_KEY, JSON.stringify({
      analysisId: state.lookup.analysis_id,
      step: state.activeStep,
      targetId: state.activeDiffTargetId,
      scroll: {...state.stepScroll, [state.activeStep]: window.scrollY}
    }));
  } catch { /* Browser storage may be unavailable; normal analysis remains usable. */ }
}

function forgetAnalysis() {
  try { sessionStorage.removeItem(ANALYSIS_RESUME_KEY); } catch { /* Storage may be blocked. */ }
}

window.addEventListener('pagehide', rememberAnalysis);

function setActiveStep(nextStep, {focusTab = false, preserveScroll = true, restoreY = null} = {}) {
  if (!STEPS.includes(nextStep)) return;
  const states = getStepStates();
  if (!states[nextStep]?.unlocked) {
    stepNotice(lockedStepReason(), {warning: true, showBackToDocs: state.activeStep !== 'documents'});
    if (focusTab) {
      const tab = document.getElementById(`step-tab-${nextStep}`);
      if (tab) tab.focus();
    }
    return;
  }
  if (preserveScroll && state.activeStep !== nextStep) {
    state.stepScroll[state.activeStep] = window.scrollY;
  }
  state.activeStep = nextStep;
  updateStepUI();
  if (focusTab) {
    const tab = document.getElementById(`step-tab-${nextStep}`);
    if (tab) tab.focus();
  }
  if (restoreY !== null) {
    window.scrollTo({top: restoreY, behavior: 'auto'});
  } else if (preserveScroll) {
    window.scrollTo({top: state.stepScroll[nextStep] || 0, behavior: 'auto'});
  }
  rememberAnalysis();
}

function bindStepBarEvents() {
  const bar = $('#analysis-step-bar');
  if (!bar) return;
  const tabs = STEPS.map(s => document.getElementById(`step-tab-${s}`)).filter(Boolean);

  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const targetStep = tab.dataset.step;
      if (targetStep !== state.activeStep) stepNotice('');
      setActiveStep(targetStep);
    });
  });

  bar.addEventListener('keydown', event => {
    const currentIdx = tabs.findIndex(t => t === document.activeElement);
    if (currentIdx === -1) return;
    let nextIdx = currentIdx;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      nextIdx = (currentIdx + 1) % tabs.length;
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      nextIdx = (currentIdx - 1 + tabs.length) % tabs.length;
    } else if (event.key === 'Home') {
      nextIdx = 0;
    } else if (event.key === 'End') {
      nextIdx = tabs.length - 1;
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      const targetStep = tabs[currentIdx].dataset.step;
      if (targetStep !== state.activeStep) stepNotice('');
      setActiveStep(targetStep, {focusTab: true});
      return;
    } else {
      return;
    }
    event.preventDefault();
    tabs.forEach((t, i) => { t.tabIndex = i === nextIdx ? 0 : -1; });
    tabs[nextIdx].focus();
  });
}

function setBusy(busy) {
  state.busy = busy;
  $('#compare-form').querySelectorAll('button,input,select').forEach(el => {el.disabled = busy;});
  const lookupOnly = state.config?.target_lookup_enabled && !state.v1.length;
  $('#submit-button').disabled = busy || !state.config || !state.s.length || (!lookupOnly && !state.v1.length);
  $('#submit-button').textContent = lookupOnly ? 'Tìm văn bản gốc' : 'Bắt đầu đối chiếu';
  document.querySelectorAll('#target-lookup [data-lookup-action]').forEach(el => {el.disabled = busy;});
  $('#processing').hidden = !busy;
  $('#compare-form').setAttribute('aria-busy', String(busy));
  syncReviewActions();
}
function clearReport() {
  state.report = null;
  state.activeDiffTargetId = null;
  state.returnToConclusion = null;
  $('#results').hidden = true;
  updateStepUI();
}
function size(bytes) {return `${(bytes / 1024).toFixed(1)} KB`;}
function renderFiles() {
  for (const [role, id] of [['v1','v1-list'],['s','s-list'],['references','references-list']]) {
    const list = document.getElementById(id); list.replaceChildren();
    state[role].forEach((file, index) => {
      const row = node('li'); row.append(node('span', file.name, 'file-name'), node('span',size(file.size),'file-size'));
      const remove = node('button', '×', 'remove'); remove.type = 'button';
      remove.setAttribute('aria-label',`Bỏ file ${file.name}`); remove.disabled = state.busy;
      remove.addEventListener('click', () => {
        state[role].splice(index,1);
        if (role !== 'references') resetLookup();
        renderFiles();
      });
      row.append(remove); list.append(row);
    });
    if (role === 's' && !state.s.length && state.lookup?.analysis_id) {
      const row = node('li');
      row.append(node('span', state.lookup.amendment_document?.filename || 'Văn bản S của phiên đã lưu', 'file-name'),
        node('span', 'Đã khôi phục báo cáo · Chọn lại S để đối chiếu thêm', 'source'));
      const remove = node('button', '×', 'remove');
      remove.type = 'button';
      remove.disabled = state.busy;
      remove.setAttribute('aria-label', 'Bỏ phiên phân tích đã khôi phục');
      remove.addEventListener('click', () => {resetLookup(); renderFiles(); message();});
      row.append(remove); list.append(row);
    }
  }
  setBusy(state.busy);
}
function validateFiles(selection) {
  if (!state.config && state.configFailed) throw new Error('Chưa lấy được cấu hình từ máy chủ. Hãy tải lại trang.');
  const all = [...selection.v1,...selection.s,...selection.references];
  if (state.config && selection.references.length > state.config.max_reference_files) throw new Error(`Chỉ nhận tối đa ${state.config.max_reference_files} tài liệu tham chiếu.`);
  let total = 0;
  for (const file of all) {
    if (!/\.(docx|pdf)$/i.test(file.name)) throw new Error(`File ${file.name}: chỉ nhận DOCX hoặc PDF có lớp chữ.`);
    if (!file.size) throw new Error(`File ${file.name} đang rỗng.`);
    if (state.config && file.size > state.config.max_file_bytes) throw new Error(`File ${file.name} vượt giới hạn ${Math.round(state.config.max_file_bytes/1048576)} MB.`);
    total += file.size;
  }
  if (state.config && total > state.config.max_total_bytes) throw new Error('Tổng dung lượng các file vượt giới hạn cho phép.');
}
async function choose(role, files) {
  if (state.busy) return;
  const incoming = Array.from(files);
  if (!incoming.length) return;
  if (role !== 'references' && incoming.length !== 1) {message('Mỗi ô V1 hoặc S chỉ nhận một file.',true); return;}
  const next = {...state, [role]: role === 'references' ? [...state.references] : incoming};
  if (role === 'references') {
    for (const file of incoming) if (!next.references.some(f => f.name === file.name && f.size === file.size && f.lastModified === file.lastModified)) next.references.push(file);
  }
  try {
    validateFiles(next);
    // A restored report has the hash of S but no browser File. Reattaching
    // the exact same file lets the user continue without losing completed V1s.
    if (role === 's' && !state.s.length && state.lookup?.analysis_id
        && state.lookup.amendment_document?.content_sha256 && globalThis.crypto?.subtle) {
      setBusy(true);
      try {
        const hash = await crypto.subtle.digest('SHA-256', await incoming[0].arrayBuffer());
        const digest = Array.from(new Uint8Array(hash), value => value.toString(16).padStart(2, '0')).join('');
        if (digest === state.lookup.amendment_document.content_sha256) {
          state.s = incoming;
          renderFiles();
          message('Đã nạp lại đúng S của phiên trước. Có thể tiếp tục chọn hoặc bổ sung V1.');
          return;
        }
      } finally { setBusy(false); }
    }
    state[role] = next[role];
    if (role !== 'references') resetLookup();
    message(state.report ? 'Đầu vào đã đổi; báo cáo bên dưới thuộc lượt trước.' : '');
    renderFiles();
  }
  catch (error) {message(error.message, true);}
}
for (const [id, role] of [['v1-file','v1'],['s-file','s'],['reference-files','references']]) {
  document.getElementById(id).addEventListener('change', event => {choose(role,event.target.files); event.target.value = '';});
}
document.querySelectorAll('.upload-slot').forEach(slot => {
  const drop = slot.querySelector('.dropzone');
  for (const type of ['dragenter','dragover']) drop.addEventListener(type,event => {event.preventDefault(); if (!state.busy) drop.classList.add('dragover');});
  drop.addEventListener('dragleave',()=>drop.classList.remove('dragover'));
  drop.addEventListener('drop',event=>{event.preventDefault();drop.classList.remove('dragover');choose(slot.dataset.role,event.dataTransfer.files);});
});

function sourceLabel(evidence, identities) {
  const file = identities[evidence.document_id]?.filename || evidence.document_id;
  return `${file} · ${evidence.document_id} · ${(evidence.source_refs || []).join(', ')}`;
}
function addIssue(container, issue, error = false) {
  const box = node('div', undefined, `report-issue${error ? ' error' : ''}`);
  box.append(node('strong',issue.message || issue.code || 'Chưa xử lý được.'));
  const metadata = [issue.stage, issue.code].filter(Boolean).join(' · ');
  if (metadata) box.append(node('div',metadata,'source'));
  container.append(box);
}
function reviewReason(value) {
  return value || 'Cần kiểm tra thêm theo dữ liệu backend trả về.';
}
function renderEvidence(container, evidence, identities) {
  if (!evidence) return;
  const block = node('div',undefined,'evidence');
  block.append(node('div',sourceLabel(evidence,identities),'source'),node('p',evidence.quote || ''));
  container.append(block);
}
function renderEvidenceDetails(container, title, evidence, identities) {
  if (!evidence?.length) return;
  const details = node('details');
  details.append(node('summary',`${title} · ${evidence.length} nguồn`));
  evidence.forEach(item => renderEvidence(details,item,identities));
  container.append(details);
}
function renderReview(container, needsReview, reason) {
  if (!needsReview) return;
  container.append(node('span','Cần kiểm tra','badge warning'),node('p',reviewReason(reason),'review-reason'));
}
function pane(title, text, changes, side) {
  const box = node('div',undefined,'text-pane'); box.append(node('div',title,'pane-title'));
  const content = node('pre',undefined,'text-content');
  const characters = Array.from(text || '');
  let cursor = 0;
  for (const [index, change] of (changes || []).entries()) {
    const start = change[`${side}_start`], end = change[`${side}_end`];
    if (!Number.isInteger(start) || !Number.isInteger(end) || start < cursor || end > characters.length) continue;
    content.append(document.createTextNode(characters.slice(cursor,start).join('')));
    if (end > start) {
      const highlight = node('mark',characters.slice(start,end).join(''),side === 'old' ? 'old-mark' : 'new-mark');
      highlight.title = `Vùng thay đổi ${index + 1}`;
      content.append(highlight);
    }
    cursor = end;
  }
  content.append(document.createTextNode(characters.slice(cursor).join('')));
  box.append(content); return box;
}

const impactLevels = {LOW: 'Thấp', MEDIUM: 'Trung bình', HIGH: 'Cao', CRITICAL: 'Nghiêm trọng'};
const proposedImpact = {LIMITED_PROCEDURE: 'Trung bình', SUBSTANTIAL_CHANGE: 'Cao', CORE_REVERSAL: 'Nghiêm trọng'};
const unknownImpact = 'Mức tác động · Chưa xác định';

function semanticExplanation(text) {
  const marker = 'Giải thích đề xuất:';
  const start = text.indexOf(marker);
  return start >= 0 ? text.slice(start + marker.length).trim() : text;
}

function regionRanges(indices) {
  const ranges = [];
  for (const index of indices) {
    const number = index + 1;
    const last = ranges.at(-1);
    if (last && number === last[1] + 1) last[1] = number;
    else ranges.push([number, number]);
  }
  return ranges.map(([first, last]) => first === last ? first : `${first}–${last}`).join(', ');
}

function renderItem(result, warnings, identities, index) {
  const item = result.amendment;
  const semantic = result.semantic_diff;
  const changes = semantic?.changes || [];
  const coverage = semantic?.coverage;
  const scores = new Map((result.scoring || []).map(entry => [entry.change_id, entry]));
  const modelResult = warnings.find(w => w.amendment_id === item.amendment_id
    && ['LLM_LIVE_RESULT', 'LLM_MOCK_RESULT'].includes(w.code));
  const card = node('article', undefined, 'result-card');
  if (item.amendment_id) card.dataset.amendmentId = item.amendment_id;
  if (item.target_locator) card.dataset.targetLocator = item.target_locator;

  const header = node('div', undefined, 'item-header');
  header.append(node('h3', `${String(index+1).padStart(2,'0')} · ${item.target_locator || 'Chưa xác định đích'}`));
  const badges = node('div');
  badges.append(node('span', operations[item.operation] || item.operation, 'badge'));
  if (item.applicability === 'OTHER_DOCUMENT') badges.append(node('span', 'Văn bản khác', 'badge warning'));
  else if (item.applicability === 'UNRESOLVED') badges.append(node('span', 'Đích chưa rõ', 'badge error'));
  const needsReview = item.needs_review || semantic?.needs_review
    || [...scores.values()].some(score => score.needs_review)
    || Boolean(coverage?.unexplained_indices?.length);
  if (needsReview) badges.append(node('span', 'Cần kiểm tra', 'badge warning'));
  header.append(badges);
  card.append(header);

  if (result.text_diff !== null) {
    const diff = node('div', undefined, 'diff-grid');
    diff.append(
      pane('V1 · Nội dung trước sửa đổi',
        item.before_text ?? 'Chưa có quy định này trong V1.', item.before_text === null ? [] : result.text_diff.changes, 'old'),
      pane(item.after_basis === 'DERIVED' ? 'Sau sửa đổi · Suy ra từ chỉ dẫn'
        : 'S · Nội dung thay thế trích nguyên văn',
        item.after_text ?? 'Nội dung bị bãi bỏ.', item.after_text === null ? [] : result.text_diff.changes, 'new')
    );
    card.append(diff);
  }

  const conclusion = node('section', undefined, 'item-conclusion');
  conclusion.append(node('h4', 'Kết luận và mức tác động'));
  if (result.text_diff === null) {
    const reason = item.applicability === 'OTHER_DOCUMENT' ? 'Chỉ dẫn thuộc văn bản đích khác.'
      : (item.review_reason || 'Chưa đủ căn cứ để đối chiếu nội dung trước và sau.');
    if (item.applicability !== 'OTHER_DOCUMENT') conclusion.append(node('strong', 'Điểm cần rà soát'));
    conclusion.append(node('p', reason, 'review-reason'));
  } else {
    if (modelResult) conclusion.append(node('span', modelResult.code === 'LLM_MOCK_RESULT' ? 'LLM mô phỏng' : 'Đề xuất từ LLM', 'badge warning'));
    const remaining = coverage?.unexplained_indices || [];
    const total = result.text_diff.changes.length;
    if (coverage && total) {
      conclusion.append(node('p', `LLM đã đối chiếu đầy đủ ${total - remaining.length}/${total} vùng thay đổi.`, 'source'));
    }
    const wording = new Set((coverage?.points || []).map(point => point.wording_details).filter(Boolean));
    if (wording.size && changes.some(change => change.aspects?.length)) {
      const note = node('div', undefined, 'semantic-aspect');
      note.append(node('strong', 'Thay đổi cách trình bày'));
      for (const explanation of wording) note.append(node('p', explanation));
      conclusion.append(note);
    }
    if (remaining.length) {
      const pending = node('div', undefined, 'conclusion-review');
      pending.append(node('strong', 'Điểm cần rà soát'));
      const questions = new Map((coverage.region_reviews || []).map(review => [review.index, review.question]));
      const regionsByQuestion = new Map();
      for (const index of remaining) {
        const question = questions.get(index) ||
          'Đối chiếu vùng này trong bản cũ và bản mới để xác định thay đổi và chủ thể chịu tác động.';
        if (!regionsByQuestion.has(question)) regionsByQuestion.set(question, []);
        regionsByQuestion.get(question).push(index);
      }
      for (const [question, indices] of regionsByQuestion) {
        const entry = node('div', undefined, 'conclusion-region');
        entry.append(node('p', `Vùng thay đổi ${regionRanges(indices)}`, 'source'),
          node('p', question, 'review-reason'));
        pending.append(entry);
      }
      conclusion.append(pending);
    }
    const localOnly = Boolean(remaining.length && !coverage.points.length);
    const visibleChanges = localOnly ? changes.filter(change => change.is_meaningful_change != null) : changes;
    if (!visibleChanges.length && !remaining.length) conclusion.append(node('p', total
      ? 'Chưa đủ căn cứ kết luận thay đổi ý nghĩa.' : 'Hai đoạn đối chiếu trùng khớp.'));
    for (const change of visibleChanges) {
      const block = node('div', undefined, 'semantic-change');
      const meaning = localOnly ? 'Kết quả từ quy tắc cục bộ'
        : remaining.length ? 'Nhận định về phần đã đối chiếu'
        : change.is_meaningful_change === null ? 'Chưa xác định thay đổi ý nghĩa'
        : change.is_meaningful_change ? 'Có thay đổi ý nghĩa' : 'Không thay đổi ý nghĩa';
      block.append(node('strong', meaning));
      if (change.aspects?.length) {
        for (const aspect of change.aspects) {
          const group = groups[aspect.field_group] || aspect.field_group;
          const explanation = semanticExplanation(aspect.interpretation || '');
          const aspectBox = node('div', undefined, 'semantic-aspect');
          if (group) aspectBox.append(node('strong', group));
          if (explanation) aspectBox.append(node('p', explanation));
          aspectBox.append(node('p', `Ai chịu tác động · ${aspect.affected_party || 'Chưa xác định từ trích đoạn'}`));
          const proposal = proposedImpact[aspect.impact_rule];
          if (proposal) {
            aspectBox.append(node('p', `Mức tác động LLM đề xuất · ${proposal}`));
            if (aspect.impact_reason) aspectBox.append(node('p', aspect.impact_reason, 'review-reason'));
          }
          if (aspect.review_reason && aspect.affected_party !== undefined
            && (!aspect.impact_rule || aspect.impact_rule === 'CORE_REVERSAL')) {
            aspectBox.append(node('p', aspect.review_reason, 'review-reason'));
          }
          block.append(aspectBox);
        }
      } else if (wording.size) {
        for (const explanation of wording) block.append(node('p', explanation));
      } else if (change.diff_details) {
        block.append(node('p', semanticExplanation(change.diff_details)));
      }
      const score = scores.get(change.change_id);
      if (score && !remaining.length) {
        const scoreBox = node('div', undefined, 'score-entry');
        const legacyModelScore = modelResult && score.significance && score.significance !== 'LOW'
          && score.basis !== 'RUBRIC_RULE';
        const level = legacyModelScore ? null : impactLevels[score.significance];
        scoreBox.append(node('strong', level ? `Mức tác động · ${level}` : unknownImpact));
        if (legacyModelScore) scoreBox.append(node('p', 'Cần đối chiếu lại để xác định mức theo tiêu chí của dự án.'));
        else if (score.reason) scoreBox.append(node('p', score.reason));
        block.append(scoreBox);
      }
      conclusion.append(block);
    }
    if (remaining.length || (total && !(result.scoring || []).length)) {
      conclusion.append(node('p', unknownImpact, 'review-reason'));
    }
  }
  card.append(conclusion);

  // The report retains the full source, diagnostic codes and review reasons.
  // Show one expandable evidence area, with each exact source quoted once.
  const all = [item.instruction, ...(item.evidence || []), ...(item.context?.evidence || []),
    ...changes.flatMap(change => [...(change.evidence || []), ...(change.aspects || []).flatMap(aspect => aspect.evidence || [])]),
    ...(item.effect_info || []).flatMap(effect => effect.evidence || [])].filter(Boolean);
  const unique = [...new Map(all.map(e => [JSON.stringify([e.document_id, e.source_refs, e.quote]), e])).values()];
  const details = node('details', undefined, 'item-evidence');
  details.append(node('summary', `Bằng chứng · ${unique.length} nguồn`));
  if (needsReview) {
    const reasons = new Set([item.review_reason, semantic?.review_reason,
      ...(result.scoring || []).map(score => score.review_reason)].filter(Boolean));
    if (reasons.size) {
      const review = node('details');
      review.append(node('summary', 'Lưu ý khi rà soát'));
      for (const reason of reasons) review.append(node('p', reason, 'review-reason'));
      details.append(review);
    }
  }
  unique.forEach(evidence => renderEvidence(details, evidence, identities));
  card.append(details);
  return card;
}

function renderDiffReturnBar() {
  const bar = $('#diff-return-bar');
  if (!bar) return;
  bar.replaceChildren();
  if (!state.returnToConclusion) {
    bar.hidden = true;
    return;
  }
  bar.hidden = false;
  bar.append(node('span', `Đang xem bằng chứng dẫn từ Kết luận${state.returnToConclusion.label ? `: ${state.returnToConclusion.label}` : ''}.`));
  const backBtn = node('button', '← Quay lại Kết luận', 'secondary compact-btn');
  backBtn.type = 'button';
  backBtn.addEventListener('click', () => {
    const savedY = state.returnToConclusion?.scrollY ?? state.stepScroll.conclusion ?? 0;
    state.returnToConclusion = null;
    renderDiffReturnBar();
    setActiveStep('conclusion', {focusTab: true, preserveScroll: false, restoreY: savedY});
  });
  bar.append(backBtn);
}

function renderDiffTargetSwitcher() {
  const bar = $('#diff-target-bar');
  if (!bar) return;
  bar.replaceChildren();
  const targets = state.lookup?.targets || [];
  if (!targets.length) {
    bar.hidden = true;
    return;
  }
  bar.hidden = false;
  const {total, withDiff} = getTargetProgress();
  const header = node('div', undefined, 'target-switcher-head');
  header.append(
    node('strong', 'Chọn văn bản đích để xem Trước – sau:'),
    node('span', `Tiến độ: ${withDiff}/${total} đích đã có đối chiếu`, 'badge progress-badge')
  );
  bar.append(header);

  const list = node('div', undefined, 'target-switcher-list');
  for (const target of targets) {
    const hasDiff = reportHasTextDiff(target.report);
    const isSelected = state.activeDiffTargetId === target.target_id;
    const tag = hasDiff ? 'Đã đối chiếu' : (target.error ? 'Lỗi V1' : 'Chưa có V1');
    const btn = node('button', `${target.document_number} (${tag})`, `target-chip${isSelected ? ' active' : ''}`);
    btn.type = 'button';
    btn.setAttribute('aria-pressed', String(isSelected));
    btn.addEventListener('click', () => {
      state.activeDiffTargetId = target.target_id;
      if (target.report) {
        renderReport(target.report, {autoSwitch: false, targetId: target.target_id});
      } else {
        renderEmptyTargetDiff(target);
      }
    });
    list.append(btn);
  }
  bar.append(list);
}

function renderEmptyTargetDiff(target) {
  state.activeDiffTargetId = target.target_id;
  state.report = null;
  renderDiffReturnBar();
  renderDiffTargetSwitcher();
  const meta = $('#report-meta'); meta.replaceChildren();
  meta.append(node('span', target.error ? 'Lỗi đối chiếu ở đích này' : 'Chưa đối chiếu đích này', `badge ${target.error ? 'error' : 'warning'}`));
  meta.append(node('p', `Văn bản đích: ${target.document_number}`, 'meta'));
  $('#report-summary').replaceChildren();
  const issues = $('#report-issues'); issues.replaceChildren();
  if (target.error) {
    addIssue(issues, {message: target.error.message || target.error, code: 'TARGET_V1_ERROR'}, true);
  } else {
    addIssue(issues, {message: 'Đích này chưa được xác nhận hoặc bổ sung V1. Các đích đã đối chiếu khác vẫn được giữ nguyên.', code: 'MISSING_V1'});
  }
  const back = node('button', 'Quay lại Tài liệu để chọn / bổ sung V1', 'secondary');
  back.type = 'button';
  back.addEventListener('click', () => setActiveStep('documents', {focusTab: true}));
  issues.append(back);
  const items = $('#report-items'); items.replaceChildren();
  sourceInstructions(items, target.instructions || []);
  updateStepUI();
  rememberAnalysis();
}

function renderReport(report, {autoSwitch = false, targetId = null} = {}) {
  state.report = report;
  if (targetId) {
    state.activeDiffTargetId = targetId;
  } else if (state.lookup?.targets?.length) {
    const matched = state.lookup.targets.find(t => t.report?.comparison_id === report.comparison_id);
    if (matched) state.activeDiffTargetId = matched.target_id;
  }
  renderDiffReturnBar();
  renderDiffTargetSwitcher();

  const identities = Object.fromEntries([report.base_document,report.amendment_document,...(report.reference_documents||[])].filter(Boolean).map(d=>[d.document_id,d]));
  const meta = $('#report-meta'); meta.replaceChildren();
  meta.append(node('span',labels[report.status] || report.status,`badge ${report.status === 'FAILED' ? 'error' : 'warning'}`));
  meta.append(node('p',statusDetails[report.status] || 'Trạng thái do backend trả về.','status-description'));
  meta.append(node('p',`V1: ${report.base_document?.filename || ''} · S: ${report.amendment_document?.filename || ''}`,'meta'));
  meta.append(node('p',`Mã đối chiếu: ${report.comparison_id}`,'source'));
  const results = report.results || [], summary = $('#report-summary'); summary.replaceChildren();
  // Keep the position in S as each card's number, so a card reads the same in every target.
  const indexed = results.map((result, index) => ({result, index}));
  const inScope = indexed.filter(({result}) => !isOtherDocument(result));
  const otherDocument = indexed.filter(({result}) => isOtherDocument(result));
  // Statistics cover only the target being viewed: an instruction that S addresses to
  // another document is not a failed comparison here.
  for (const [value,label] of [[inScope.length,'Chỉ dẫn thuộc đích này'],
    [inScope.filter(({result})=>result.text_diff !== null).length,'Mục đã so sánh chữ'],
    [inScope.filter(({result})=>result.text_diff === null).length,'Mục chưa phân tích được'],
    [otherDocument.length,'Chỉ dẫn thuộc đích khác']]) {
    const stat = node('div',undefined,'stat'); stat.append(node('strong',value),node('span',label)); summary.append(stat);
  }
  const semanticWarnings = new Map((report.warnings || [])
    .filter(w => w.amendment_id && w.stage === 'semantic' && w.code.startsWith('LLM_'))
    .map(w => [w.amendment_id, w.code]));
  if (semanticWarnings.size) {
    const changed = inScope.filter(({result}) => result.text_diff?.changes?.length);
    const completed = changed.filter(({result}) => ['LLM_LIVE_RESULT','LLM_MOCK_RESULT']
      .includes(semanticWarnings.get(result.amendment.amendment_id)) && result.semantic_diff?.coverage?.points?.length > 0);
    const full = completed.filter(({result}) => result.semantic_diff?.coverage?.unexplained_indices?.length === 0);
    const skipped = new Set(['LLM_BUDGET_EXHAUSTED','LLM_CONFIG_MISSING','LLM_NEEDS_SOURCE',
      'LLM_DERIVED_UNSUPPORTED','LLM_INPUT_LIMIT']);
    const processed = changed.filter(({result}) => {
      const code = semanticWarnings.get(result.amendment.amendment_id);
      return code && !skipped.has(code);
    });
    const detail = node('section', undefined, 'report-issue');
    detail.setAttribute('aria-label', 'Độ bao phủ phân tích LLM');
    const mode = [...semanticWarnings.values()].includes('LLM_MOCK_RESULT') ? ' (mô phỏng)' : '';
    detail.append(node('strong', `Phân tích LLM${mode}: ${processed.length}/${changed.length} mục có thay đổi chữ đã xử lý`),
      node('p', `Phủ đủ vùng thay đổi: ${full.length} · Phủ một phần: ${completed.length - full.length} · Chưa có giải thích đạt kiểm tra nguồn: ${changed.length - completed.length}`, 'meta'),
      node('p', 'Số liệu phản ánh độ bao phủ trích dẫn Text Diff. Nhận định ngữ nghĩa vẫn cần người rà soát kiểm tra.', 'source'));
    meta.append(detail);
  }
  const issues = $('#report-issues'); issues.replaceChildren();
  for (const error of report.errors || []) addIssue(issues,error,true);
  const parserWarnings = (report.warnings || []).filter(w=>!w.amendment_id && w.stage === 'parser');
  for (const warning of report.warnings || []) if (!warning.amendment_id && warning.stage !== 'parser') addIssue(issues,warning);
  if (parserWarnings.length) {
    const details = node('details');
    details.append(node('summary',`${parserWarnings.length} cảnh báo đọc tài liệu · mở để kiểm tra giới hạn nguồn`));
    const grouped = new Map();
    for (const warning of parserWarnings) {
      const key = `${warning.code}:${warning.message}`;
      if (grouped.has(key)) grouped.get(key).count++;
      else grouped.set(key,{...warning,count:1});
    }
    for (const warning of grouped.values()) addIssue(details,{...warning,message:warning.count > 1 ? `${warning.message} (${warning.count} lần)` : warning.message});
    issues.append(details);
  }
  const items = $('#report-items'); items.replaceChildren();
  if (!results.length) addIssue(items,{message:'Chưa tạo được mục phân tích. Hãy xem lỗi/cảnh báo phía trên; kết quả này không có nghĩa là văn bản không thay đổi.'});
  else if (!inScope.length) addIssue(items,{message:'Không có chỉ dẫn nào của S áp dụng cho đích này. Các chỉ dẫn đã ghi nhận đều thuộc văn bản đích khác, xem mục thu gọn bên dưới.'});
  inScope.forEach(({result,index})=>items.append(renderItem(result,report.warnings || [],identities,index)));
  const viewedTarget = state.lookup ? state.activeDiffTargetId : null;
  const unresolvedHere = [], unresolvedElsewhere = [];
  for (const item of state.lookup?.unresolved_amendments || []) {
    // An entry with an operation is already a card: above for this target, in the folded
    // block below for another one. Only entries without a card are listed separately.
    if (!item.target_id) unresolvedHere.push(item);
    else if (item.amendment_id) continue;
    else if (item.target_id === viewedTarget) unresolvedHere.push(item);
    else unresolvedElsewhere.push(item);
  }
  if (otherDocument.length || unresolvedElsewhere.length) {
    items.append(renderOtherDocumentBlock(otherDocument, unresolvedElsewhere, report.warnings || [], identities, viewedTarget));
  }

  // S-level instructions with no target yet stay visible in every target for review.
  if (unresolvedHere.length) {
    const unresolvedWrap = node('details', undefined, 'unresolved-s-block');
    unresolvedWrap.open = true;
    unresolvedWrap.append(node('summary', `${unresolvedHere.length} chỉ dẫn trong S chưa xác định được đích hoặc chưa đối chiếu được (giữ nguyên cùng lý do)`));
    for (const item of unresolvedHere) {
      const box = node('div', undefined, 'report-issue');
      const label = [item.target_id, item.target_locator].filter(Boolean).join(' · ');
      if (label) box.append(node('strong', label));
      box.append(node('p', item.detail || item.reason || 'Chưa phân giải được chỉ dẫn.', 'review-reason'));
      if (item.instruction) appendInstructionSource(box, item.instruction);
      unresolvedWrap.append(box);
    }
    items.append(unresolvedWrap);
  }

  // Build Step 3 conclusion if we are in single-pair V1+S mode (no state.lookup)
  if (!state.lookup) {
    renderSinglePairConclusion(report);
  }

  updateStepUI();
  if (autoSwitch && !state.hasAutoAdvancedToDiff && hasAnyTextDiff()) {
    state.hasAutoAdvancedToDiff = true;
    stepNotice('Đã có kết quả đối chiếu đầu tiên — tự động chuyển sang bước Trước – sau. Bạn có thể quay lại Tài liệu để đối chiếu thêm các đích khác.');
    setActiveStep('diff', {preserveScroll: true, restoreY: 0});
  }
  rememberAnalysis();
}

function isOtherDocument(result) {
  return result?.amendment?.applicability === 'OTHER_DOCUMENT';
}

// Instructions S addresses to another document, folded away from the target being viewed.
// Their cards keep their operation ids, so a jump from the conclusion can still open them.
function renderOtherDocumentBlock(results, unresolved, warnings, identities, viewedTarget) {
  const block = node('details', undefined, 'other-target-block');
  const total = results.length + unresolved.length;
  block.append(node('summary', `${total} chỉ dẫn thuộc văn bản đích khác · không tính là lỗi đối chiếu của đích này`));
  block.append(node('p', 'S có các chỉ dẫn sửa văn bản khác với V1 đang xem'
    + (viewedTarget ? ` (${viewedTarget})` : '')
    + '. Chúng được đối chiếu khi chọn đúng văn bản đích đó ở thanh chọn đích phía trên, nên ở đây chỉ được liệt kê để tra cứu.',
    'review-reason'));
  // The linker stores document numbers in lower case; match targets regardless of case.
  const sameNumber = (a, b) => String(a || '').toLowerCase() === String(b || '').toLowerCase();
  const groups = new Map();
  const groupOf = name => {
    const target = name ? (state.lookup?.targets || []).find(t => sameNumber(t.target_id, name) || sameNumber(t.document_number, name)) : null;
    const key = String(target?.document_number || name || 'Văn bản khác chưa rõ số hiệu');
    if (!groups.has(key.toLowerCase())) groups.set(key.toLowerCase(), {name: key, target, results: [], unresolved: []});
    return groups.get(key.toLowerCase());
  };
  for (const entry of results) groupOf(entry.result.amendment.target_document).results.push(entry);
  for (const item of unresolved) groupOf(item.target_id).unresolved.push(item);
  for (const group of groups.values()) {
    const {name, target} = group;
    const section = node('section', undefined, 'other-target-group');
    section.append(node('h4', `${name} · ${group.results.length + group.unresolved.length} chỉ dẫn`));
    if (target) {
      const open = node('button', `Xem đối chiếu của ${target.document_number} →`, 'secondary compact-btn');
      open.type = 'button';
      open.addEventListener('click', () => {
        state.activeDiffTargetId = target.target_id;
        if (target.report) renderReport(target.report, {autoSwitch: false, targetId: target.target_id});
        else renderEmptyTargetDiff(target);
      });
      section.append(open);
    }
    group.results.forEach(({result, index}) => section.append(renderItem(result, warnings, identities, index)));
    for (const item of group.unresolved) {
      const box = node('div', undefined, 'report-issue');
      const label = [item.target_id, item.target_locator].filter(Boolean).join(' · ');
      if (label) box.append(node('strong', label));
      box.append(node('p', item.detail || item.reason || 'Chưa phân giải được chỉ dẫn.', 'review-reason'));
      if (item.instruction) appendInstructionSource(box, item.instruction);
      section.append(box);
    }
    block.append(section);
  }
  return block;
}

function showReport(report, {withContext = true, autoSwitch = false, targetId = null} = {}) {
  message();
  renderReport(report, {autoSwitch, targetId});
  window.dispatchEvent(withContext ? new CustomEvent('hci:report', {detail:{comparison_id:report.comparison_id}})
    : new Event('hci:clear-report'));
}

function jumpToDiffEvidence({targetId = null, targetNumber = null, amendmentId = null, locator = null, label = ''} = {}) {
  const targets = state.lookup?.targets || [];
  let chosenTarget = null;
  if (targets.length) {
    chosenTarget = targets.find(t => (targetId && t.target_id === targetId) || (targetNumber && t.document_number === targetNumber))
      || targets.find(t => reportHasTextDiff(t.report))
      || targets[0];
  }
  state.returnToConclusion = {
    scrollY: window.scrollY,
    label: label || [targetNumber || targetId, locator].filter(Boolean).join(' · '),
  };
  if (chosenTarget) {
    state.activeDiffTargetId = chosenTarget.target_id;
    if (chosenTarget.report) {
      renderReport(chosenTarget.report, {autoSwitch: false, targetId: chosenTarget.target_id});
    } else {
      renderEmptyTargetDiff(chosenTarget);
    }
  } else {
    renderDiffReturnBar();
  }
  setActiveStep('diff', {focusTab: true, preserveScroll: false});

  const cards = Array.from(document.querySelectorAll('#report-items article.result-card'));
  cards.forEach(c => c.classList.remove('jump-highlight'));
  let matchCard = null;
  if (amendmentId) {
    matchCard = cards.find(c => c.dataset.amendmentId === amendmentId);
  }
  const wanted = locatorKey(locator);
  if (!matchCard && wanted) {
    matchCard = cards.find(c => locatorKey(c.dataset.targetLocator) === wanted);
  }
  if (matchCard) {
    // A card folded under "thuộc văn bản đích khác" must be opened before it can be shown.
    for (let folded = matchCard.closest('details'); folded; folded = folded.parentElement?.closest('details')) {
      folded.open = true;
    }
    matchCard.classList.add('jump-highlight');
    matchCard.scrollIntoView({behavior: 'smooth', block: 'center'});
    return;
  }
  // Never fall back to the first card: that would show evidence of another operation
  // as if it belonged to this statement.
  stepNotice('Chưa xác định được thao tác tương ứng với nhận định này trong bước Trước – sau'
    + (label ? ` (${label})` : '') + '. Hãy tự đối chiếu trong danh sách bên dưới.', {warning: true});
}

// Read a provision address written in either order into one comparable key, so
// "điểm a khoản 1 Điều 6" and "Điều 6 / khoản 1 / điểm a" compare equal.
function locatorKey(text) {
  const source = String(text || '');
  const article = /Điều\s+(\d+[a-zđ]?)/i.exec(source)?.[1];
  if (!article) return '';
  const clause = /khoản\s+(\d+[a-zđ]?)/i.exec(source)?.[1] || '';
  const point = /điểm\s+(\d+\.\d+|[a-zđ]\d*)\b/i.exec(source)?.[1] || '';
  return [article, clause, point].join('/').toLowerCase();
}

function makeJumpToDiffButton(opts) {
  const btn = node('button', 'Xem đối chiếu trước – sau →', 'secondary compact-btn jump-diff-btn');
  btn.type = 'button';
  btn.addEventListener('click', () => jumpToDiffEvidence(opts));
  return btn;
}

async function requestJson(path, options) {
  const response = await fetch(path, options);
  let payload;
  try {payload = JSON.parse(await response.text());}
  catch {throw new Error(`Lỗi máy chủ (HTTP ${response.status}): phản hồi không phải JSON.`);}
  if (response.ok || (payload?.comparison_id && Array.isArray(payload.results))) return payload;
  const detail = payload?.detail;
  const explanation = Array.isArray(detail) ? 'Thiếu hoặc sai file bắt buộc.'
    : typeof detail === 'string' ? detail : [detail?.code, detail?.message].filter(Boolean).join(': ');
  throw new Error(`HTTP ${response.status}: ${explanation || 'Máy chủ chưa trả được kết quả.'}`);
}

async function comparisonRequest(path, options) {
  if (!state.config?.semantic_progress_enabled || !globalThis.crypto?.randomUUID) {
    return requestJson(path, options);
  }
  const token = crypto.randomUUID().replaceAll('-', '');
  const processing = $('#processing');
  const initialText = ' Đang đọc và phân tích tài liệu. Vui lòng chờ…';
  let stopped = false, timer;
  const poll = async () => {
    if (stopped || options.signal.aborted) return;
    try {
      const response = await fetch(`/api/demo/semantic-progress/${token}`, {signal: options.signal});
      if (response.ok && !stopped) {
        const status = await response.json();
        if (status.phase === 'SEMANTIC' && !stopped) {
          processing.lastChild.textContent = ` LLM: ${status.finished}/${status.scheduled} mục đã xử lý · ${status.eligible} mục đủ điều kiện · ${status.verified} có giải thích kèm trích dẫn khớp nguồn · `
            + (status.retry_total ? ` Đang thử lại ${status.retried}/${status.retry_total} mục.` : '');
        }
      }
    } catch { /* The comparison response remains authoritative. */ }
    if (!stopped && !options.signal.aborted) timer = setTimeout(poll, 1000);
  };
  try {
    const pending = requestJson(path, {...options, headers: {'X-HCI-Progress-ID': token}});
    timer = setTimeout(poll, 1000);
    return await pending;
  } finally {
    stopped = true;
    clearTimeout(timer);
    processing.lastChild.textContent = initialText;
  }
}

async function compareFiles(base, signal) {
  validateFiles({...state,v1:[base]});
  const data = new FormData();
  data.append('doc_v1',base);
  data.append('doc_s',state.s[0]);
  for (const file of state.references) data.append('reference_files',file);
  const report = await comparisonRequest('/api/compare',{method:'POST',body:data,signal});
  if (!report?.comparison_id || !Array.isArray(report.results)) throw new Error('Máy chủ chưa trả báo cáo đối chiếu.');
  return report;
}

async function runRequest(work) {
  message(state.report ? 'Đang xử lý lượt mới. Kết quả lượt trước vẫn giữ cho đến khi cập nhật.' : '');
  setBusy(true);
  const controller = new AbortController();
  const timer = setTimeout(()=>controller.abort(),(state.config.deadline_seconds+30)*1000);
  try { await work(controller.signal); }
  catch(error) {
    message(error.name === 'AbortError' ? 'Hết thời gian chờ. Máy chủ có thể vẫn đang kết thúc xử lý.'
      : error.message === 'Failed to fetch' ? 'Lỗi kết nối. Kiểm tra dịch vụ rồi thử lại.' : error.message,true);
  } finally {clearTimeout(timer); setBusy(false);}
}

function resetLookup() {
  forgetAnalysis();
  state.lookup = null;
  state.hasAutoAdvancedToDiff = false;
  state.activeDiffTargetId = null;
  state.returnToConclusion = null;
  const sOverview = $('#step1-s-overview');
  if (sOverview) { sOverview.replaceChildren(); sOverview.hidden = true; }
  const docsPanel = $('#target-lookup-docs');
  if (docsPanel) { docsPanel.replaceChildren(); docsPanel.hidden = true; }
  const conclusionPanel = $('#step-conclusion');
  if (conclusionPanel) { conclusionPanel.replaceChildren(); conclusionPanel.hidden = true; }
  const panel = $('#target-lookup');
  if (panel) panel.hidden = true;
  clearReport();
}

function appendInstructionSource(parent, source) {
  parent.append(node('p',source.source_refs.join(', '),'source'),node('blockquote',source.quote));
  if (source.scope_quote) {
    parent.append(node('p',['Câu dẫn xác định đích',source.scope_ref].filter(Boolean).join(' · '),'source'),
      node('blockquote',source.scope_quote));
  }
  if (source.prior_amendment_numbers?.length) {
    parent.append(node('p','Văn bản sửa đổi trung gian · ' + source.prior_amendment_numbers.join(', '),'source'));
  }
}

function sourceInstructions(parent, instructions) {
  const details = node('details');
  details.append(node('summary',`Chỉ dẫn trong S (${instructions.length})`));
  for (const source of instructions) appendInstructionSource(details, source);
  parent.append(details);
}

function selectTargetAction(text, action) {
  const actionButton = node('button',text,'secondary');
  actionButton.type = 'button';
  actionButton.dataset.lookupAction = '';
  actionButton.addEventListener('click',action);
  return actionButton;
}

function provisionLabel(provision) {
  const {article, clause, point} = provision;
  return [point && `điểm ${point}`, clause && `khoản ${clause}`, article && `Điều ${article}`]
    .filter(Boolean).join(' ');
}

function appendProvisionSource(parent, title, evidence) {
  const details = node('details',undefined,'evidence');
  details.append(node('summary',title),node('p',[
    evidence.document_number || evidence.document_id, provisionLabel(evidence),
    evidence.source_refs.join(', '), evidence.version_sha256 && `SHA-256 ${evidence.version_sha256}`
  ].filter(Boolean).join(' · '),'source'));
  const text = evidence.source_text || evidence.quote;
  const quote = evidence.semantic_role?.value || evidence.quote;
  const location = evidence.source_text && evidence.start != null
    ? (evidence.semantic_role?.start ?? evidence.start) : 0;
  const chars = Array.from(text);
  const length = Array.from(quote).length;
  const excerpt = node('blockquote');
  if (chars.slice(location, location + length).join('') === quote) {
    excerpt.append(document.createTextNode(chars.slice(0,location).join('')),node('mark',quote),
      document.createTextNode(chars.slice(location + length).join('')));
  } else {
    excerpt.textContent = text;
  }
  details.append(excerpt);
  parent.append(details);
}

function scopeLine(report) {
  const scope = report.scope_check;
  if (!scope) return node('p','Phạm vi dân sự: chưa kiểm tra.','source');
  const label = scope.status === 'IN_SCOPE'
    ? 'Phạm vi dân sự: có căn cứ trong kho.' : 'Phạm vi dân sự: cần rà soát.';
  return node('p', label + ' ' + scope.reason,
    scope.status === 'IN_SCOPE' && !scope.targets_needing_review ? 'source' : 'review-reason');
}

function appendScopeDetails(parent, report) {
  const scope = report.scope_check;
  const rows = scope ? [...scope.targets, ...scope.unresolved] : [];
  if (!rows.length) return;
  const details = node('details');
  details.append(node('summary','Phạm vi theo từng đích (' + rows.length + ')'));
  for (const limit of scope.limits || []) details.append(node('p',limit,'source'));
  for (const row of rows) {
    const name = row.document_number
      || (row.mentioned_numbers?.length ? row.mentioned_numbers.join(', ') : 'Chưa rõ số hiệu');
    details.append(node('p',(row.status === 'IN_SCOPE' ? 'Trong phạm vi · ' : 'Cần rà soát · ') + name,
      row.status === 'IN_SCOPE' ? 'source' : 'review-reason'));
    details.append(node('p',row.reason,'source'));
    if (row.catalog?.title) details.append(node('p',row.catalog.title,'source'));
    if (row.missing_v1) details.append(node('p','Kho chưa có DOCX của đích này.','review-reason'));
    if (row.instruction_refs?.length) {
      details.append(node('p','Chỉ dẫn trong S · ' + row.instruction_refs.join(', '),'source'));
    }
    if (row.instruction_quote) details.append(node('blockquote',row.instruction_quote));
  }
  parent.append(details);
}

function versionLine(report) {
  const check = report.version_check;
  if (!check) return node('p','Lịch sử bản trong kho: chưa dựng được chuỗi (chưa có đồ thị kho).','source');
  if (check.status === 'NOT_RUN') return node('p','Lịch sử bản trong kho: ' + check.reason,'source');
  const label = check.status === 'CURRENT_AT_S'
    ? 'Lịch sử bản trong kho: chưa thấy sửa đổi nào trước mốc thời điểm.'
    : 'Lịch sử bản trong kho: cần rà soát.';
  return node('p', label + ' ' + check.reason,
    check.status === 'CURRENT_AT_S' ? 'source' : 'review-reason');
}

function appendVersionDetails(parent, report) {
  const check = report.version_check;
  if (!check || !check.targets?.length) return;
  const statusText = {
    CURRENT_AT_S: 'Chưa thấy sửa đổi trước mốc',
    AMENDED_BEFORE_S: 'Đã bị sửa đổi, bổ sung trước mốc',
    REPEALED_BEFORE_S: 'Đã bị bãi bỏ trước mốc',
    NEEDS_REVIEW: 'Cần rà soát'
  };
  const details = node('details');
  details.append(node('summary','Lịch sử bản trong kho theo từng đích (' + check.targets.length + ')'));
  if (check.subject_note) details.append(node('p',check.subject_note,'review-reason'));
  if (check.amendment_date) {
    details.append(node('p','Mốc thời điểm: ' + check.amendment_date + ' · ' + check.amendment_date_label,'source'));
    details.append(node('p','Ngày ban hành của S: ' + (check.amendment_document_date || 'chưa đọc được')
      + ' · Ngày S có hiệu lực: ' + (check.amendment_effective_date || 'chưa đọc được'),'source'));
    if (check.amendment_date_note) details.append(node('p',check.amendment_date_note,'source'));
    const basis = check.amendment_date_evidence;
    if (basis?.quote) {
      details.append(node('p','Căn cứ mốc · ' + (basis.source_refs || []).join(', '),'source'),
        node('blockquote',basis.quote));
    }
  }
  if (check.amendment_identified === false) {
    details.append(node('p','Chưa đọc được số hiệu của S nên chưa loại trừ được chính S khỏi chuỗi.','review-reason'));
  }
  for (const limit of check.limits || []) details.append(node('p',limit,'source'));
  for (const row of check.targets) {
    details.append(node('p',(statusText[row.status] || row.status) + ' · ' + row.document_number,
      row.status === 'CURRENT_AT_S' ? 'source' : 'review-reason'));
    details.append(node('p',row.reason,'source'));
    if (row.effective_date) details.append(node('p','Bản trong kho có hiệu lực từ ' + row.effective_date,'source'));
    appendAmendmentRows(details, 'Có hiệu lực trước mốc', row.amendments_before);
    appendAmendmentRows(details, 'Có hiệu lực đúng mốc', row.amendments_same_day);
    appendAmendmentRows(details, 'Có hiệu lực sau mốc', row.amendments_after);
    appendAmendmentRows(details, 'Chưa đọc được ngày có hiệu lực', row.amendments_undated);
  }
  parent.append(details);
}

function appendAmendmentRows(parent, title, rows) {
  if (!rows?.length) return;
  const group = node('details');
  group.append(node('summary',title + ' (' + rows.length + ')'));
  for (const row of rows) {
    group.append(node('p',[row.effective_date || 'chưa rõ ngày', row.document_number, row.relation_label]
      .filter(Boolean).join(' · ')));
    if (row.title) group.append(node('p',row.title,'source'));
    for (const instruction of row.instructions || []) {
      const where = instruction.scope?.length ? ' · ' + instruction.scope.join(', ') : '';
      group.append(node('p',instruction.relation_label + where + ' · '
        + (instruction.evidence?.source_refs || []).join(', '),'source'));
      if (instruction.evidence?.quote) group.append(node('blockquote',instruction.evidence.quote));
    }
  }
  parent.append(group);
}

function renderStep1SOverview(report) {
  const container = $('#step1-s-overview');
  if (!container) return;
  container.replaceChildren();
  if (!report) {
    container.hidden = true;
    return;
  }
  container.hidden = false;
  const card = node('section', null, 'result-card s-overview-card');
  const {total, withDiff, unresolvedCount} = getTargetProgress();
  const head = node('div', undefined, 'item-header');
  head.append(
    node('h3', 'Thông tin văn bản S & phạm vi chuẩn bị'),
    node('span', `Tiến độ: ${withDiff}/${total} đích đã có đối chiếu`, 'badge progress-badge')
  );
  card.append(head);
  if (report.amendment_document?.filename) {
    card.append(node('p', `Văn bản S: ${report.amendment_document.filename}${report.amendment_document.content_sha256 ? ' · SHA-256 ' + report.amendment_document.content_sha256 : ''}`, 'source'));
  }
  if (report.analysis_id) {
    card.append(node('p', `Mã phiên phân tích S: ${report.analysis_id}`, 'source'));
  }
  const candCount = report.lookup_catalog?.candidate_count ?? report.coverage?.catalog_candidates;
  if (candCount !== undefined) {
    card.append(node('p', `${candCount} ứng viên trong danh mục tại lúc tìm đích · ${unresolvedCount} chỉ dẫn chưa xác định đích duy nhất`, 'source'));
  }
  card.append(scopeLine(report), versionLine(report));
  appendScopeDetails(card, report);
  appendVersionDetails(card, report);
  container.append(card);
}

function claimedImpact(statement, report) {
  const rows = report?.indirect_impacts || [];
  if (statement.impact_id) return rows.find(impact => impact.id === statement.impact_id) || null;
  const matches = rows.filter(impact =>
    impact.instruction_id === statement.instruction_id && impact.target_id === statement.target_id
    && (!statement.amendment_id || impact.amendment_id === statement.amendment_id));
  return matches.length === 1 ? matches[0] : null;
}

function renderIndirectConclusion(summary, conclusion, report) {
  if (!conclusion) return;
  const section = node('section',null,'result-card indirect-conclusion');
  section.append(node('h4','Kết luận tác động gián tiếp cấp S'));
  if (conclusion.mode === 'LLM_MOCK' || conclusion.mode === 'LLM_HTTP_SIMULATED') {
    section.append(node('span', conclusion.mode === 'LLM_MOCK' ? 'LLM mock' : 'HTTP giả lập', 'badge warning'));
  } else if (conclusion.mode === 'LLM_LIVE') {
    section.append(node('span', 'LLM thật', 'badge'));
  }
  if (conclusion.state === 'ERROR' || conclusion.issue) {
    addIssue(section, {
      message: `Trạng thái lỗi mô hình khi tổng hợp kết luận (${conclusion.issue || conclusion.state}). Các nhận định quy tắc bên dưới vẫn được giữ.`,
      code: conclusion.issue || 'CONCLUSION_ERROR'
    }, true);
  }
  for (const statement of conclusion.statements) {
    const stmtBox = node('div', undefined, 'conclusion-statement');
    stmtBox.append(node('p',statement.text));
    if (statement.simulated_s) stmtBox.append(node('span','S mô phỏng','badge warning'));
    const claimed = claimedImpact(statement, report);
    if ((statement.impact_basis ?? claimed?.impact_basis) === 'CITATION_SECTION_MEANING_CHANGED') {
      stmtBox.append(node('span','Dẫn chiếu mức Chương/Mục · tin cậy thấp hơn','badge warning'));
    }
    const firstEv = (statement.evidence || [])[0];
    const targetMatch = (report?.targets || []).find(t =>
      (statement.target_id && t.target_id === statement.target_id)
      || (firstEv?.document_id && (t.target_id === firstEv.document_id || t.document_number === firstEv.document_id))
    );
    const actionsRow = node('div', undefined, 'conclusion-actions');
    actionsRow.append(makeJumpToDiffButton({
      targetId: targetMatch?.target_id || statement.target_id || null,
      targetNumber: targetMatch?.document_number || firstEv?.document_id || null,
      amendmentId: claimed?.amendment_id || statement.amendment_id || null,
      locator: claimed?.target_locator || firstEv?.locator || null,
      label: firstEv?.locator || statement.text.slice(0, 48),
    }));
    stmtBox.append(actionsRow);

    const details = node('details');
    details.append(node('summary','Mở bằng chứng kết luận'));
    for (const source of statement.evidence) {
      details.append(node('p',[source.purpose, source.document_id, source.locator, source.source_ref].join(' · '),'source'),
        node('blockquote',source.quote));
    }
    stmtBox.append(details);
    section.append(stmtBox);
  }
  if (!conclusion.statements.length) {
    const emptyMsg = conclusion.state === 'ERROR'
      ? 'Lỗi mô hình: chưa tạo được nhận định tổng hợp cấp S. Hãy kiểm tra phần kết quả quy tắc bên dưới.'
      : (conclusion.review_count
        ? 'Thiếu căn cứ để tổng hợp nhận định cấp S; các mục cần rà soát được liệt kê bên dưới.'
        : 'Chưa có nhận định đủ căn cứ để tổng hợp trong phạm vi đã xét (không đồng nghĩa văn bản không có tác động).');
    section.append(node('p', emptyMsg, 'review-reason'));
  }
  if (conclusion.statements.length < conclusion.verified_claim_count) {
    section.append(node('p',conclusion.statements.length + '/' + conclusion.verified_claim_count
      + ' nhận định đã kiểm xuất hiện trong kết luận.','source'));
  }
  if (conclusion.review_count) section.append(node('p',
    conclusion.review_count + ' nhận định cần rà soát trong kết quả quy tắc.','review-reason'));
  if (conclusion.state === 'FALLBACK') section.append(node('p','Hiển thị các nhận định đã kiểm chứng từ backend.','source'));
  summary.append(section);
}

function renderIndirectImpacts(summary, report, impacts) {
  const group = node('section');
  group.append(node('h4',impacts.every(impact => impact.reference_only)
    ? 'Căn cứ đối chiếu' : 'Tác động gián tiếp · Kết quả quy tắc'));
  for (const limit of report.indirect_summary?.limits || []) group.append(node('p',limit,'source'));
  const statusText = {
    POTENTIALLY_AFFECTED: 'Có khả năng bị ảnh hưởng',
    NO_IMPACT_SHOWN: 'Chưa thấy tác động trong phạm vi đã xét',
    NEEDS_REVIEW: 'Quy tắc yêu cầu rà soát'
  };
  const pointLabels = {
    DIRECT_CHANGE: 'S thay đổi nội dung gì ở V1',
    B_USAGE: 'B sử dụng nội dung đó ra sao',
    B_REFERENCE: 'Căn cứ đối chiếu · Quy định xác định mốc',
    RULE_BASIS: 'Căn cứ xét rà soát'
  };
  const reviewReasons = {
    INDIRECT_INSUFFICIENT_EVIDENCE: 'Thiếu căn cứ: chưa đủ bằng chứng để diễn giải. Kết quả quy tắc vẫn được giữ.',
    INDIRECT_LLM_SOURCE_REJECTED: 'Phản hồi LLM không khớp nguồn đã cấp. Kết quả quy tắc vẫn được giữ.',
    INDIRECT_CANDIDATE_DISAGREEMENT: 'Nhận định của LLM cần rà soát vì khác kết quả kiểm tra hoặc quy tắc.',
    INDIRECT_LLM_UNAVAILABLE: 'Chưa có LLM để diễn giải. Kết quả quy tắc vẫn được giữ.',
    LLM_PROVIDER_ERROR: 'Lỗi mô hình / nhà cung cấp LLM khi diễn giải. Kết quả quy tắc vẫn được giữ.'
  };
  for (const impact of impacts) {
    const card = node('section',null,'result-card indirect-impact');
    const related = impact.related_provision;
    const explanation = impact.explanation;
    const sources = new Map(impact.evidence.map(source => [source.id,source]));
    function appendSources(parent, title, values) {
      if (!values.length) return;
      const details = node('details');
      details.append(node('summary',title));
      for (const source of values) {
        const side = source.purpose.split('_')[0];
        const name = side === 'B' ? related?.number : impact.target_id;
        const prefix = source.purpose === 'B_REFERENCE' ? 'B · Căn cứ đối chiếu' : side;
        details.append(node('p',prefix + ' · ' + (side === 'S' ? report.amendment_document.filename : name)
          + ' · ' + source.locator + ' · ' + source.source_ref,'source'),
          node('blockquote',source.quote));
      }
      parent.append(details);
    }
    card.append(node('h5',related ? related.number + ' · ' + related.locator : 'Chưa xác định quy định liên quan'),
      node('p',statusText[impact.status] || impact.status),
      node('p',impact.reason),
      node('p',[impact.target_id,impact.instruction_id].filter(Boolean).join(' · '),'source'));
    if (impact.simulated_s) card.append(node('p','S mô phỏng','review-reason'));
    if (explanation.mode === 'LLM_MOCK' || explanation.mode === 'LLM_HTTP_SIMULATED') {
      card.append(node('p','LLM mô phỏng','source'));
    }
    const targetMatch = (report?.targets || []).find(t => t.target_id === impact.target_id || t.document_number === impact.target_id);
    const directEv = impact.evidence.find(s => s.purpose && s.purpose.startsWith('V1')) || impact.evidence[0];
    card.append(makeJumpToDiffButton({
      targetId: targetMatch?.target_id || impact.target_id || null,
      targetNumber: targetMatch?.document_number || impact.target_id || null,
      amendmentId: impact.amendment_id || null,
      locator: impact.target_locator || directEv?.locator || null,
      label: related ? `${related.number} · ${related.locator}` : (impact.target_id || ''),
    }));

    if (explanation.state === 'NEEDS_REVIEW' || explanation.state === 'ERROR') {
      renderReview(card,true,reviewReasons[explanation.issue] ||
        'Lượt gọi LLM chưa tạo được lời giải thích. Kết quả quy tắc vẫn được giữ.');
      appendSources(card,'Mở nguồn hiện có',impact.evidence);
      if (related?.quote && !impact.evidence.some(source=>source.purpose === 'B_USAGE' || source.purpose === 'B_REFERENCE')) {
        const source = node('details');
        source.append(node('summary','Mở đoạn nguồn B đã xét'),
          node('p',related.locator + ' · ' + related.source_ref,'source'),node('blockquote',related.quote));
        card.append(source);
      }
    }
    for (const point of explanation.points) {
      card.append(node('h6',pointLabels[point.kind]),node('p',point.text));
      appendSources(card,'Mở bằng chứng · ' + pointLabels[point.kind],
        point.evidence_ids.map(id=>sources.get(id)).filter(Boolean));
    }
    for (const limit of impact.limits || []) card.append(node('p',limit,'source'));
    group.append(card);
  }
  summary.append(group);
}

const impactLines = {
  POTENTIALLY_AFFECTED:'Quy tắc cho thấy quy định liên quan có thể bị ảnh hưởng. Cần người rà soát xác nhận.',
  NEEDS_REVIEW:'Thiếu căn cứ: quy tắc chưa đủ bằng chứng để kết luận tác động. Cần người rà soát.',
  NOT_ASSESSED:'Tác động pháp lý chưa được đánh giá vì loại quan hệ này chưa có quy tắc đánh giá.',
};

function renderIndirectReview(parent, report) {
  const section = node('section',undefined,'impact-review');
  const analysisState = report.coverage.indirect_analysis;
  const items = (report.indirect_impacts || []).filter(impact => impact.relation_status);
  section.append(node('h4','Quy định liên quan cần rà soát'));
  if (analysisState === 'NOT_RUN') {
    section.append(node('p','Trạng thái chưa phân tích quan hệ: chưa có dữ liệu đồ thị quan hệ gắn với bản V1 đang dùng nên chưa rà soát quy định liên quan (không đồng nghĩa không có tác động).','review-reason'));
  } else if (!report.indirect_impacts?.length) {
    section.append(node('p','Không có nhận định trong phạm vi đã xét. Chưa tìm thấy quy định có đủ bằng chứng trong phạm vi đã đối chiếu (không đồng nghĩa văn bản không có tác động pháp lý).'));
  }
  if (analysisState === 'PARTIAL') {
    section.append(node('p','Thiếu căn cứ / phạm vi rà soát chưa đầy đủ: một số đích hoặc cạnh quan hệ chưa được đối chiếu hết.','review-reason'));
  }
  if (analysisState === 'COMPLETE' || analysisState === 'PARTIAL') {
    section.append(node('p','Phạm vi đã xét: các cạnh quan hệ đã kiểm chứng trong kho đã nạp'
      + (report.coverage.indirect_snapshot_ids?.length
         ? ' (mã bản chụp ' + report.coverage.indirect_snapshot_ids.join(', ') + ')' : '')
      + ', không phải toàn bộ kho văn bản dân sự.','review-reason'));
  }
  for (const warning of report.warnings.filter(issue => issue.code === 'INDIRECT_ANALYSIS_LIMIT')) {
    section.append(node('p',warning.message,'review-reason'));
  }
  for (const item of items) {
    const related = item.related_provision;
    const card = node('article',undefined,'result-card');
    card.append(node('h5',`${related.document_number || related.document_id} · ${provisionLabel(related)}`),
      node('span','Cần rà soát','badge warning'),
      node('p',item.citation_scope === 'SECTION' ? 'Dẫn chiếu cấp Chương/Mục'
        : item.relation_type === 'CITES' ? 'Dẫn chiếu trực tiếp' : 'Quan hệ ngữ nghĩa','meta'),
      node('p',item.reason),node('p',impactLines[item.impact_status] || impactLines.NOT_ASSESSED,'review-reason'));

    const targetMatch = (report?.targets || []).find(t =>
      t.document_number === item.changed_provision?.document_number
      || t.target_id === item.changed_provision?.document_id
    );
    card.append(makeJumpToDiffButton({
      targetId: targetMatch?.target_id || null,
      targetNumber: item.changed_provision?.document_number || null,
      amendmentId: item.amendment_id || null,
      locator: item.target_locator || provisionLabel(item.changed_provision || {}),
      label: `${related.document_number || related.document_id} · ${provisionLabel(related)}`,
    }));

    const instruction = node('details');
    instruction.append(node('summary','Xem chỉ dẫn sửa đổi và câu dẫn'),
      node('p',`${item.amendment_source.filename} · ${item.amendment_source.version_id}`,'source'));
    appendInstructionSource(instruction,item.instruction);
    for (const evidence of item.after_evidence) renderEvidence(instruction,evidence,{s:item.amendment_source});
    card.append(instruction);
    appendProvisionSource(card,'Xem vị trí bị sửa trong V1',item.changed_provision);
    const comparison = node('details');
    comparison.append(node('summary','So sánh trước và sau'),
      pane('Trước sửa đổi',item.before_text,item.text_diff.changes,'old'),
      pane('Sau sửa đổi',item.after_text,item.text_diff.changes,'new'));
    card.append(comparison);
    appendProvisionSource(card,'Xem đoạn V1 được quy định liên quan sử dụng',item.dependency);
    appendProvisionSource(card,'Xem vị trí và đoạn nguồn của quy định liên quan',related);
    for (const evidence of item.context_evidence) {
      appendProvisionSource(card,'Xem điều kiện áp dụng',evidence);
    }
    if (item.explanation?.state === 'EXPLAINED') {
      const explanation = node('details');
      explanation.append(node('summary','Diễn giải từ bằng chứng'));
      const sources = new Map(item.evidence.map(source => [source.id,source]));
      for (const point of item.explanation.points) {
        explanation.append(node('p',point.text));
        for (const id of point.evidence_ids) {
          const evidence = sources.get(id);
          if (evidence) appendProvisionSource(explanation,evidence.locator,
            {...evidence, source_refs:[evidence.source_ref]});
        }
      }
      card.append(explanation);
    }
    section.append(card);
  }
  parent.append(section);
}

function renderSinglePairConclusion(report) {
  const panel = $('#step-conclusion');
  if (!panel) return;
  panel.replaceChildren();
  const comparedPositions = (report.results || []).filter(r => r.text_diff !== null).length;
  const unresolvedPositions = (report.results || []).filter(r => r.text_diff === null).length;
  const card = node('section', null, 'result-card');
  card.append(
    node('h3', 'Kết luận & kiểm tra đối chiếu trực tiếp V1 – S'),
    node('p', `V1: ${report.base_document?.filename || ''} · S: ${report.amendment_document?.filename || ''}`, 'source'),
    node('p', `Tổng kết số liệu đã xác định: ${comparedPositions} vị trí đã đối chiếu chữ · 1 văn bản đích trực tiếp · ${unresolvedPositions} vị trí chưa đối chiếu được.`, 'meta'),
    node('p', 'Trạng thái chưa phân tích quan hệ: chế độ đối chiếu trực tiếp một cặp V1 – S chưa chạy rà soát tác động gián tiếp trên đồ thị kho (không đồng nghĩa văn bản không có tác động).', 'review-reason')
  );
  card.append(makeJumpToDiffButton({label: 'Quay lại đối chiếu V1 – S'}));
  card.append(selectTargetAction('Tải báo cáo JSON ↓', () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json;charset=utf-8'}));
    const link = node('a');
    link.href = url;
    link.download = `hci-${report.comparison_id}.json`;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }));
  panel.append(card);
}

const reviewStates = ['PENDING', 'AGREE', 'REJECT'];
const reviewLabels = {PENDING: 'Chưa có kết luận', AGREE: 'Đồng ý', REJECT: 'Từ chối'};
const reviewMarks = {PENDING: '', AGREE: '✓', REJECT: '×'};

function paintReviewDecision(button, status) {
  button.dataset.reviewState = status;
  button.textContent = reviewMarks[status];
  button.title = reviewLabels[status];
  button.setAttribute('aria-label', `Ý kiến người dùng: ${reviewLabels[status]}. Bấm để đổi.`);
}

function reviewActionsBlocked() {
  return state.busy || state.reviewSaving || state.reportExporting;
}

function syncReviewActions() {
  document.querySelectorAll('.claim-review-toggle, .review-report-download').forEach(button => {
    button.disabled = reviewActionsBlocked();
  });
}

function reviewControl(claim, report) {
  const button = node('button', '', 'claim-review-toggle');
  button.type = 'button';
  button.dataset.claimId = claim.claim_id;
  button.disabled = reviewActionsBlocked();
  paintReviewDecision(button, report.review_decisions?.[claim.claim_id] || 'PENDING');
  const error = node('p', '', 'review-reason');
  error.setAttribute('role', 'status');
  error.hidden = true;
  button.addEventListener('click', async () => {
    if (reviewActionsBlocked() || state.lookup?.analysis_id !== report.analysis_id) return;
    const target = report.targets.find(t => t.target_id === claim.target_id);
    const comparisonId = target?.report?.comparison_id;
    if (!comparisonId) return;
    const matching = () => Array.from(document.querySelectorAll('.claim-review-toggle'))
      .filter(el => el.dataset.claimId === claim.claim_id);
    const status = reviewStates[(reviewStates.indexOf(button.dataset.reviewState) + 1) % reviewStates.length];
    state.reviewSaving = true;
    syncReviewActions();
    error.hidden = true;
    try {
      const response = await requestJson(`/api/demo/analyses/${encodeURIComponent(report.analysis_id)}/review-decisions`, {
        method: 'PATCH', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({claim_id: claim.claim_id, comparison_id: comparisonId, status})
      });
      const current = state.lookup?.targets?.find(t => t.target_id === claim.target_id);
      if (state.lookup?.analysis_id === report.analysis_id && current?.report?.comparison_id === comparisonId) {
        const decisions = {...state.lookup.review_decisions};
        const savedStatus = response.review_decisions[claim.claim_id] || 'PENDING';
        if (savedStatus === 'PENDING') delete decisions[claim.claim_id];
        else decisions[claim.claim_id] = savedStatus;
        state.lookup.review_decisions = decisions;
        report.review_decisions = decisions;
        matching().forEach(el => paintReviewDecision(el, savedStatus));
      }
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    } finally {
      state.reviewSaving = false;
      syncReviewActions();
    }
  });
  return {button, error};
}

function renderDirectSummary(container, direct, report) {
  if (!direct) return;
  const block = node('section', null, 'direct-s-conclusion');
  block.append(node('h3', 'Kết luận thay đổi trực tiếp của S'));
  const stats = direct.statistics;
  block.append(node('p', `S đã được đối chiếu với ${stats.targets_with_diff}/${stats.target_count} văn bản đích. Có ${stats.changed} vị trí thay đổi trong ${stats.compared} vị trí đã đối chiếu.`, 'meta'));
  const incomplete = stats.semantic_partial + stats.semantic_unexplained + stats.rule_only;
  if (stats.unresolved_instructions || stats.targets_with_diff < stats.target_count || incomplete) {
    block.append(node('p', `Kết luận hiện tại phản ánh phần đã đối chiếu. Còn ${stats.unresolved_instructions} chỉ dẫn chưa xử lý và ${incomplete} vị trí chưa có giải thích LLM đầy đủ.`, 'review-reason'));
  }
  const operationText = Object.entries(stats.operations || {}).map(([key, count]) => `${operations[key] || key}: ${count}`);
  const groupText = Object.entries(stats.groups || {}).sort((a,b) => b[1] - a[1]).map(([key, count]) => `${groups[key] || key}: ${count}`);
  const levelText = Object.entries(stats.levels || {}).map(([key, count]) => `${impactLevels[key] || 'Chưa xác định'}: ${count}`);
  const renderStatements = (parent, result) => {
    if (!result?.statements?.length) {
      parent.append(node('p', 'Chưa có nhận định đủ nguồn để tổng hợp.', 'review-reason'));
      return;
    }
    const source = result.state === 'SUMMARIZED' ? 'LLM lựa chọn từ các nhận định bước 2'
      : result.state === 'FALLBACK' ? 'Tổng hợp cục bộ do không thể dùng LLM' : 'Tổng hợp cục bộ';
    const candidateNote = result.candidate_count != null && result.candidate_count < result.claim_count
      ? ` · ${result.candidate_count} ứng viên từ kết luận từng đích` : '';
    parent.append(node('p', `${source} · ${result.statements.length}/${result.claim_count} nhận định đủ điều kiện${candidateNote}`, 'source'));
    for (const claim of result.statements) {
      const entry = node('div', null, 'semantic-aspect');
      const heading = node('div', null, 'claim-review-heading');
      const review = reviewControl(claim, report);
      heading.append(node('strong', [claim.target_id, claim.locator, groups[claim.group] || claim.group].filter(Boolean).join(' · ')), review.button);
      entry.append(heading, node('p', claim.text), review.error);
      if (claim.affected_party) entry.append(node('p', `Chủ thể: ${claim.affected_party}`));
      if (claim.significance) entry.append(node('p', `Mức tác động theo rubric: ${impactLevels[claim.significance]}`));
      else if (proposedImpact[claim.proposed_impact]) entry.append(node('p', `Mức tác động LLM đề xuất: ${proposedImpact[claim.proposed_impact]}`));
      if (claim.needs_review) entry.append(node('p', 'Cần rà soát', 'review-reason'));
      entry.append(makeJumpToDiffButton({targetId: claim.target_id, amendmentId: claim.amendment_id,
        locator: claim.locator, label: `${claim.target_id} · ${claim.locator}`}));
      parent.append(entry);
    }
  };
  block.append(node('h4', 'Kết luận chung về S'));
  renderStatements(block, direct.conclusion);
  block.append(node('h4', 'Kết luận theo từng văn bản đích'));
  for (const target of direct.targets || []) {
    const detail = node('details');
    detail.append(node('summary', `${target.target_id} · ${target.statistics.compared} vị trí đã đối chiếu`));
    renderStatements(detail, target);
    block.append(detail);
  }
  if (direct.pending_targets?.length) {
    const pending = node('details');
    pending.append(node('summary', `${direct.pending_targets.length} văn bản đích chưa có kết quả`));
    for (const target of direct.pending_targets) pending.append(node('p', `${target.target_id} · ${target.reason || 'Cần chọn hoặc bổ sung V1'}`));
    block.append(pending);
  }
  const details = node('details', null, 'direct-conclusion-statistics');
  details.append(node('summary', 'Số liệu và độ bao phủ phân tích'),
    node('p', `LLM đầy đủ: ${stats.semantic_full} · Một phần: ${stats.semantic_partial} · Chỉ quy tắc: ${stats.rule_only} · Chưa giải thích: ${stats.semantic_unexplained}`),
    node('p', `${stats.needs_review} vị trí cần người rà soát.`));
  if (operationText.length) details.append(node('p', 'Thao tác — ' + operationText.join(' · ')));
  if (groupText.length) details.append(node('p', 'Nhóm thay đổi (số vị trí) — ' + groupText.join(' · ')));
  if (levelText.length) details.append(node('p', 'Mức tác động theo rubric — ' + levelText.join(' · ')));
  block.append(details);
  container.append(block);
}

function renderAnalysisSummary(panel, report) {
  panel.replaceChildren();
  const summary = node('section',null,'result-card');
  const comparedPositions = (report.targets || []).reduce(
    (acc, t) => acc + ((t.report?.results || []).filter(r => r.text_diff !== null).length),
    0
  );
  const unresolvedCount = (report.unresolved_amendments || []).length;
  const isPartialCoverage = report.coverage.targets_with_diff < report.coverage.target_count
    || unresolvedCount > 0
    || report.coverage.indirect_analysis !== 'COMPLETE';

  summary.append(
    node('h3','Báo cáo tổng hợp văn bản S'),
    node('p',report.amendment_document.filename,'source'),
    node('p',(labels[report.status] || report.status) + ' · ' + report.coverage.targets_with_diff
      + '/' + report.coverage.target_count + ' đích có kết quả so sánh')
  );
  if (isPartialCoverage) {
    summary.append(node('p','Lưu ý phạm vi: kết quả hiện tại mới phản ánh các đích và phạm vi đã đối chiếu được; không diễn đạt kết quả một phần thành đã phân tích hết toàn bộ S.','review-reason'));
  }
  if (report.direct_conclusion) renderDirectSummary(summary, report.direct_conclusion, report);
  else summary.append(node('p', `${comparedPositions} vị trí đã đối chiếu chữ.`,'meta'));
  const modeText = state.config?.semantic_mode
    ? ({LLM_LIVE: 'LLM thật', LLM_MOCK: 'LLM mô phỏng (mock)', LLM_CONFIG_MISSING: 'Thiếu cấu hình LLM', LOCAL_BASELINE: 'Quy tắc cục bộ'}[state.config.semantic_mode] || state.config.semantic_mode)
    : 'Quy tắc cục bộ';
  summary.append(
    node('p',`Chế độ mô hình: ${modeText}` + (report.coverage.indirect_snapshot_ids?.length ? ` · Mã bản chụp: ${report.coverage.indirect_snapshot_ids.join(', ')}` : ''),'source'),
    node('p',(report.lookup_catalog?.candidate_count ?? report.coverage.catalog_candidates)
      + ' ứng viên trong danh mục tại lúc tìm đích','source'),
    node('p','Truy xuất ngữ cảnh: ' + ({
      NOT_RUN: 'chưa chạy', PARTIAL: 'mới có ở một phần các đích', COMPLETE: 'đã có kết quả ở tất cả đích'
    }[report.coverage.retrieval] || 'chưa rõ') + '.','source'),
    scopeLine(report),
    versionLine(report)
  );
  appendScopeDetails(summary, report);
  appendVersionDetails(summary, report);
  renderIndirectConclusion(summary, report.indirect_conclusion, report);
  renderIndirectReview(summary, report);
  const otherAssessments = (report.indirect_impacts || []).filter(impact => !impact.relation_status);
  if (otherAssessments.length || report.indirect_references?.length) {
    renderIndirectImpacts(summary, report, [...otherAssessments, ...(report.indirect_references || [])]);
  }
  if (report.unresolved_amendments.length) {
    const pending = node('details');
    pending.append(node('summary',report.unresolved_amendments.length + ' chỉ dẫn cần rà soát'));
    for (const item of report.unresolved_amendments) {
      const label = [item.target_id,item.target_locator].filter(Boolean).join(' · ');
      if (label) pending.append(node('p',label,'source'));
      pending.append(node('p',item.detail,'review-reason'));
      appendInstructionSource(pending, item.instruction);
    }
    summary.append(pending);
  }
  if (report.effect_info.length) {
    const effects = node('details');
    effects.append(node('summary','Hiệu lực và chuyển tiếp của S'));
    for (const effect of report.effect_info) {
      effects.append(node('p',effect.applies_to,'source'),node('blockquote',effect.text));
      renderReview(effects,effect.needs_review,effect.review_reason);
    }
    summary.append(effects);
  }
  const docxDownload = selectTargetAction('Tải báo cáo cấp S (DOCX)', async () => {
    if (reviewActionsBlocked()) return;
    state.reportExporting = true;
    syncReviewActions();
    try {
      const response = await fetch(`/api/demo/analyses/${encodeURIComponent(report.analysis_id)}/report.docx`);
      if (!response.ok) throw new Error(`Không tải được báo cáo DOCX (HTTP ${response.status}).`);
      const url = URL.createObjectURL(await response.blob());
      const link = node('a');
      link.href = url;
      link.download = `bao-cao-s-${report.analysis_id}.docx`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      summary.append(node('p', err.message, 'review-reason'));
    } finally {
      state.reportExporting = false;
      syncReviewActions();
    }
  });
  docxDownload.classList.add('review-report-download');
  docxDownload.disabled = reviewActionsBlocked();
  summary.append(docxDownload);
  const jsonDownload = selectTargetAction('Tải báo cáo cấp S (JSON)',()=>{
    if (reviewActionsBlocked()) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    const link = node('a');
    link.href = url;
    link.download = 'bao-cao-s-' + report.analysis_id + '.json';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  jsonDownload.classList.add('review-report-download');
  jsonDownload.disabled = reviewActionsBlocked();
  summary.append(jsonDownload);
  panel.append(summary);
}

function renderTargetContext(target) {
  const retrieval = target.retrieval;
  const panel = node('details',undefined,'target-context');
  panel.append(node('summary','Ngữ cảnh và đoạn nguồn của đích này'));
  if (!retrieval?.retrieval_attempted) {
    panel.append(node('p','Chưa truy xuất được ngữ cảnh. Báo cáo trước–sau vẫn có thể xem.'));
  } else {
    const items = retrieval.items || [];
    panel.append(node('p','Trạng thái truy xuất: ' + retrieval.state));
    if (retrieval.index_scope === 'SELECTED_DOCX_BLOCKS_ONLY') panel.append(node('p','Nguồn khớp snapshot; độ liên quan chưa được đánh giá, ngữ cảnh chỉ gồm các đoạn đã chọn.','review-reason'));
    if (!items.some(item => item.evidence.length)) {
      panel.append(node('p','Chưa có đoạn nguồn truy xuất đã xác minh.'));
    }
    for (const item of items) {
      if (item.general_context) panel.append(node('p',item.general_context));
      renderEvidenceDetails(panel,'Nguồn · ' + item.amendment_id,item.evidence,target.source_bindings);
      for (const binding of item.corpus_source_bindings || []) {
        const check = node('button','Xác minh nguồn trong kho');check.type='button';
        const verification = node('div');
        check.addEventListener('click',async()=>{
          verification.replaceChildren();
          try {
            const response = await fetch('/api/demo/corpus/evidence/' + encodeURIComponent(binding.evidence_id));
            const data = await response.json();
            if (!response.ok) throw new Error(data.detail?.message || 'Không xác minh được nguồn.');
            verification.append(node('p',data.document_id + ' · ' + data.relative_path),
              node('p','SHA-256: ' + data.version),node('blockquote',data.quote));
          } catch (error) { verification.append(node('p',error.message,'review-reason')); }
        });
        const source = node('details');
        source.append(node('summary','Nguồn trong kho · ' + binding.corpus_document_id + ' · ' + binding.source_refs.join(', ')),check,verification);
        panel.append(source);
      }
      for (const issue of item.issues) addIssue(panel,issue);
    }
  }
  for (const reason of retrieval?.issues || []) {
    panel.append(node('p',reason,'source'));
  }
  return panel;
}

async function openCandidatePreview(target, candidate, trigger) {
  if (state.busy) return;
  const dialog = node('dialog', null, 'candidate-preview');
  const header = node('header', null, 'candidate-preview-header');
  const title = node('h2', `${target.document_number} · ${candidate.filename}`);
  title.id = 'candidate-preview-title';
  dialog.setAttribute('aria-labelledby', title.id);
  const actions = node('div', null, 'candidate-preview-actions');
  const use = node('button', 'Dùng phiên bản này', 'primary');
  use.type = 'button'; use.disabled = true;
  const close = node('button', '×', 'candidate-preview-close');
  close.type = 'button'; close.setAttribute('aria-label', 'Đóng xem văn bản');
  actions.append(use, close); header.append(title, actions);
  const content = node('div', null, 'candidate-preview-content');
  content.setAttribute('aria-label', 'Nội dung văn bản trong kho');
  content.tabIndex = 0;
  content.append(node('p', 'Đang tải văn bản…', 'source'));
  dialog.append(header, content); document.body.append(dialog);
  const controller = new AbortController();
  let confirming = false;
  dialog.addEventListener('close', () => {
    controller.abort(); dialog.remove();
    if (!confirming && trigger?.isConnected) trigger.focus();
  }, {once: true});
  close.addEventListener('click', () => dialog.close());
  use.addEventListener('click', () => {
    confirming = true; dialog.close();
    runRequest(signal => compareTarget(target, candidate, null, signal));
  });
  dialog.showModal();
  close.focus();
  try {
    const preview = await requestJson(`/api/demo/targets/candidates/${encodeURIComponent(candidate.id)}/preview`, {signal: controller.signal});
    if (!dialog.open) return;
    if (preview.preview_available === false) {
      content.replaceChildren(node('p', preview.message || 'Không đọc được nội dung xem trước.', 'review-reason'));
      // The preview endpoint verified the candidate bytes; comparison verifies them again.
      use.disabled = false;
      return;
    }
    content.replaceChildren(node('p', 'Nội dung trích từ bản gốc trong kho, bao gồm đoạn văn và bảng chữ.', 'source'));
    for (const block of preview.blocks) {
      if (block.kind === 'TABLE') content.append(node('pre', block.text, 'candidate-preview-table'));
      else content.append(node('p', block.text, 'candidate-preview-paragraph'));
    }
    if (preview.warnings?.length) {
      const warnings = node('details');
      warnings.append(node('summary', 'Lưu ý khi đọc văn bản'));
      for (const warning of preview.warnings) warnings.append(node('p', warning.message));
      content.append(warnings);
    }
    content.scrollTop = 0; use.disabled = false;
  } catch (err) {
    if (dialog.open) content.replaceChildren(node('p', err.message, 'review-reason'));
  }
}
function renderTargets() {
  const rootPanel = $('#target-lookup');
  const docsPanel = $('#target-lookup-docs');
  const conclusionPanel = $('#step-conclusion');
  if (!rootPanel || !docsPanel || !conclusionPanel) return;

  const {total, withDiff} = getTargetProgress();
  const docsHead = node('div', undefined, 'section-head');
  const titleWrap = node('div');
  titleWrap.append(
    node('p', 'ĐỐI CHIẾU TỪNG VĂN BẢN ĐÍCH', 'eyebrow'),
    node('h3', 'Văn bản đích tìm được từ S')
  );
  docsHead.append(
    titleWrap,
    node('span', `Tiến độ: ${withDiff}/${total} đích đã có đối chiếu`, 'badge progress-badge')
  );
  docsPanel.replaceChildren(docsHead);

  const scoped = Boolean(state.lookup.analysis_id);
  if (scoped) {
    renderStep1SOverview(state.lookup);
    renderAnalysisSummary(conclusionPanel, state.lookup);
  } else {
    conclusionPanel.replaceChildren();
  }

  for (const target of state.lookup.targets) {
    const card = node('section',null,'result-card');
    card.append(node('h4',target.document_number));
    const lookupStatus = target.lookup_status || target.status;
    const status = target.report ? `Đã có báo cáo · ${labels[target.report.status] || target.report.status}`
      : target.cited_issuer_status === 'UNVERIFIED' ? 'Cần làm rõ cơ quan ban hành của văn bản đích.'
      : lookupStatus === 'AUTO_MATCH' ? 'Đã tìm thấy bản gốc của ca demo đã kiểm chứng.'
      : lookupStatus === 'NEEDS_V1' ? 'Kho chưa có V1 cho đích này. Hãy bổ sung file nếu có.'
      : target.candidates.length > 1 ? 'Có nhiều ứng viên V1. Hãy chọn bản phù hợp với chỉ dẫn của S.'
      : 'Có bản ứng viên. Hãy xác nhận đúng phiên bản trước khi đối chiếu (không tự chọn tự động).';
    card.append(node('p',status));
    if (target.selection_reason) card.append(node('p', target.selection_reason, 'source selection-reason'));
    if (target.error) card.append(node('p',target.error.message || target.error,'report-issue error'));
    sourceInstructions(card,target.instructions);
    if (target.report) {
      const selected = target.source_bindings?.v1;
      if (selected && target.selection) {
        const selection = node('details');
        selection.append(node('summary','V1 đã dùng · ' + selected.filename),
          node('p',target.selection.reason),
          node('p','SHA-256 ' + selected.content_sha256,'source'),
          node('p',target.selection.review_reason || 'Cần xác nhận phiên bản pháp lý của V1.','review-reason'));
        if (target.selection.validation_catalog) {
          selection.append(node('p','Danh mục kiểm tra V1 · ' + target.selection.validation_catalog.snapshot_id,'source'));
        }
        const copy = target.selection.corpus_copy;
        if (copy) {
          const copyLabels = {
            MATCHES_CORPUS_COPY: 'Khớp bản trong kho (chưa đồng nghĩa đã xác minh đúng phiên bản ngay trước S)',
            DIFFERENT_FROM_CORPUS_COPY: 'Khác bản trong kho',
            NOT_IN_CORPUS: 'Không có trong kho'
          };
          selection.append(node('p','Đối chiếu với bản trong kho · ' + (copyLabels[copy.status] || copy.status),
            copy.status === 'MATCHES_CORPUS_COPY' ? 'source' : 'review-reason'),
            node('p',copy.reason,'source'));
        }
        card.append(selection);
      }
      card.append(selectTargetAction('Xem báo cáo đích này',()=>{
        showReport(target.report,{withContext:!scoped, autoSwitch:false, targetId:target.target_id});
        setActiveStep('diff', {focusTab: true});
      }));
      if (scoped) card.append(renderTargetContext(target));
    }
    for (const candidate of target.candidates) {
      const row = node('div',null,'report-issue');
      if (typeof candidate.index_snapshot_match === 'boolean') {
        row.dataset.indexSnapshotMatch = String(candidate.index_snapshot_match);
        row.append(node('p',candidate.index_snapshot_match
          ? 'Khớp bản chụp trong chỉ mục mẫu; chưa xác minh phiên bản lịch sử ngay trước S.'
          : 'Khác bản chụp chỉ mục mẫu; vẫn có thể đối chiếu trước–sau.','source'));
      } else {
        row.append(node('p','Khớp bản trong kho không đồng nghĩa đã xác minh đúng phiên bản ngay trước S; cần xác nhận trước khi đối chiếu.','source'));
      }
      row.append(node('strong',candidate.filename),
        node('p',[candidate.issuing_body,candidate.document_date,candidate.version_note,candidate.source].filter(Boolean).join(' · '),'source'),
        selectTargetAction('Kiểm tra văn bản', event=>openCandidatePreview(target,candidate,event.currentTarget)));
      card.append(row);
    }
    if (scoped || lookupStatus !== 'AUTO_MATCH') {
      const upload = node('input');
      upload.type = 'file';
      upload.accept = '.docx,.pdf';
      upload.dataset.lookupAction = '';
      upload.setAttribute('aria-label',`Bổ sung V1 cho ${target.document_number}`);
      upload.addEventListener('change',()=>{
        const file = upload.files[0];
        if (file) runRequest(signal=>compareTarget(target,null,file,signal));
      });
      const label = lookupStatus === 'NEEDS_V1'
        ? `Bổ sung V1 cho ${target.document_number}`
        : `Nộp V1 khác cho ${target.document_number}`;
      const uploadLabel = node('label',label,'secondary file-button');
      uploadLabel.append(upload);
      card.append(uploadLabel);
    }
    docsPanel.append(card);
  }
  if (!scoped && state.lookup.unresolved.length) {
    const group = node('section',null,'result-card');
    group.append(node('h4','Chỉ dẫn chưa xác định được một đích duy nhất'),
                 node('p','Hãy kiểm tra số hiệu trong các chỉ dẫn bên dưới. Có thể dùng chế độ cung cấp V1 thủ công để đối chiếu một đích.'));
    sourceInstructions(group,state.lookup.unresolved.map(entry=>entry.instruction));
    docsPanel.append(group);
  }
  if (!state.lookup.targets.length && !(state.lookup.unresolved || state.lookup.unresolved_amendments).length) {
    docsPanel.append(node('p','Chưa nhận diện được chỉ dẫn thuộc mẫu hỗ trợ. Có thể bổ sung V1 thủ công để kiểm tra tiếp.'));
  }
  renderDiffTargetSwitcher();
  updateStepUI();
  setBusy(state.busy);
  rememberAnalysis();
}

async function compareTarget(target, candidate, file, signal) {
  if (!state.s.length) {
    message('Hãy chọn lại đúng file S của phiên đã khôi phục trước khi đối chiếu thêm V1.', true);
    return;
  }
  target.error = '';
  try {
    let base = file;
    if (candidate) {
      const response = await fetch(`/api/demo/targets/candidates/${encodeURIComponent(candidate.id)}`,{signal});
      if (!response.ok) {
        const payload = await response.json().catch(()=>null);
        throw new Error(payload?.detail?.message || 'Không tải được V1 đã chọn từ kho.');
      }
      base = new File([await response.blob()],candidate.filename);
    }
    validateFiles({...state,v1:[base]});
    if (state.lookup.analysis_id) {
      const data = new FormData();
      data.append('doc_v1',base);
      data.append('doc_s',state.s[0]);
      if (candidate) data.append('candidate_id',candidate.id);
      for (const reference of state.references) data.append('reference_files',reference);
      const path = '/api/demo/analyses/' + encodeURIComponent(state.lookup.analysis_id)
        + '/targets/' + encodeURIComponent(target.target_id);
      const nextLookup = await comparisonRequest(path,{method:'POST',body:data,signal});
      // Preserve prior target reports if any target wasn't returned or had an error
      if (state.lookup?.targets && Array.isArray(nextLookup?.targets)) {
        const prevById = new Map(state.lookup.targets.map(t => [t.target_id, t]));
        nextLookup.targets = nextLookup.targets.map(t => {
          const prev = prevById.get(t.target_id);
          if (!t.report && prev?.report) return {...t, report: prev.report, selection: t.selection || prev.selection, source_bindings: t.source_bindings || prev.source_bindings};
          return t;
        });
      }
      state.lookup = nextLookup;
      const updated = state.lookup.targets.find(entry=>entry.target_id === target.target_id);
      if (updated?.report && !updated.error) {
        showReport(updated.report,{withContext:false, autoSwitch:true, targetId:updated.target_id});
      } else if (updated?.error) {
        target.error = updated.error;
      }
      return;
    }
    const validation = new FormData();
    validation.append('doc_v1',base);
    validation.append('document_number',target.document_number);
    await requestJson('/api/demo/targets/verify-v1',{method:'POST',body:validation,signal});
    target.report = await compareFiles(base,signal);
    showReport(target.report, {autoSwitch:true, targetId:target.target_id});
  } catch(error) {
    target.error = error.name === 'AbortError' ? 'Hết thời gian chờ ở đích này.' : error.message;
  } finally {
    renderTargets();
  }
}

async function findTargets(signal) {
  const data = new FormData();
  data.append('doc_s',state.s[0]);
  const endpoint = state.config.s_analysis_enabled ? '/api/demo/analyses' : '/api/demo/targets';
  state.lookup = await requestJson(endpoint,{method:'POST',body:data,signal});
  state.hasAutoAdvancedToDiff = false;
  state.activeDiffTargetId = null;
  state.returnToConclusion = null;
  clearReport();
  window.dispatchEvent(new Event('hci:clear-report'));
  message();
  stepNotice('');
  setActiveStep('documents', {preserveScroll: false});
  renderTargets();
  for (const target of state.lookup.targets) {
    // Only auto-run verified demo fixture (AUTO_MATCH); never auto-select regular single catalog candidates
    if (target.status === 'AUTO_MATCH' && target.candidates.length === 1 && !signal.aborted) {
      await compareTarget(target,target.candidates[0],null,signal);
    }
  }
}

$('#compare-form').addEventListener('submit', event => {
  event.preventDefault();
  if (state.busy) return;
  try {
    validateFiles(state);
    if (!state.s.length || (!state.config.target_lookup_enabled && !state.v1.length)) {
      throw new Error(state.config.target_lookup_enabled ? 'Cần chọn S.' : 'Cần chọn đủ V1 và S.');
    }
  } catch(error) {message(error.message,true); return;}
  if (state.v1.length) {
    state.hasAutoAdvancedToDiff = false;
    runRequest(async signal=>showReport(await compareFiles(state.v1[0],signal), {autoSwitch:true}));
  }
  else runRequest(findTargets);
});

$('#load-sample').addEventListener('click',async()=>{
  if (!state.config?.sample_picker_enabled) return;
  const sample = state.config?.samples.find(s=>s.id === $('#sample-select').value);
  if (!sample || state.busy) {message('Hãy chọn một bộ dữ liệu mẫu trước.'); return;}
  setBusy(true); message(); stepNotice('');
  try {
    const roles = state.config.target_lookup_enabled ? ['s'] : ['v1','s'];
    const files = await Promise.all(roles.map(async role=>{
      const response = await fetch(`/api/demo/files/${encodeURIComponent(sample.id)}/${role}`);
      if (!response.ok) throw new Error('Không tải được bộ dữ liệu trong data/raw.');
      return new File([await response.blob()],sample[role],{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
    }));
    const next = state.config.target_lookup_enabled ? {v1:[],s:files,references:[]}
      : {v1:[files[0]],s:[files[1]],references:[]};
    validateFiles(next);
    resetLookup();
    Object.assign(state,next); renderFiles();
    message(state.config.target_lookup_enabled ? 'Đã nạp S mẫu. Bấm Tìm văn bản gốc để tiếp tục.'
      : 'Đã nạp V1 và S từ data/raw. Đây là tài liệu trong repo; chưa xác minh hiệu lực hiện tại.');
  } catch(error) {message(error.message,true);} finally {setBusy(false);}
});
$('#download-json').addEventListener('click',()=>{
  if (!state.report) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(state.report,null,2)],{type:'application/json;charset=utf-8'}));
  const anchor = node('a'); anchor.href = url; anchor.download = `hci-${state.report.comparison_id}.json`;
  document.body.append(anchor); anchor.click(); anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
});

async function restoreAnalysis() {
  if (!state.config?.s_analysis_enabled) return;
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem(ANALYSIS_RESUME_KEY) || 'null'); }
  catch { return; }
  if (!saved || !/^[0-9a-f]{32}$/.test(saved.analysisId || '')) return;
  setBusy(true);
  try {
    const path = '/api/demo/analyses/' + encodeURIComponent(saved.analysisId);
    const deadline = Date.now() + (state.config.deadline_seconds + 30) * 1000;
    let response = await fetch(path, {cache: 'no-store'});
    while (response.status === 409 && Date.now() < deadline) {
      message('Phiên trước đang xử lý. Đang chờ kết quả từ máy chủ…');
      await new Promise(resolve => setTimeout(resolve, 2000));
      response = await fetch(path, {cache: 'no-store'});
    }
    if (response.status === 404) {
      forgetAnalysis();
      message('Phiên phân tích trước đã hết hạn hoặc máy chủ vừa khởi động lại. Hãy nộp lại S.');
      return;
    }
    if (!response.ok) throw new Error('Chưa tải được phiên phân tích trước. Hãy tải lại trang để thử lại.');
    const report = await response.json();
    if (report.analysis_id !== saved.analysisId || !Array.isArray(report.targets)) {
      throw new Error('Báo cáo trả về không khớp phiên đã lưu.');
    }
    state.lookup = report;
    state.hasAutoAdvancedToDiff = hasAnyTextDiff();
    const target = report.targets.find(t => t.target_id === saved.targetId)
      || report.targets.find(t => reportHasTextDiff(t.report))
      || report.targets.find(t => t.report);
    for (const step of STEPS) {
      const offset = saved.scroll?.[step];
      state.stepScroll[step] = Number.isFinite(offset) && offset >= 0 ? offset : 0;
    }
    renderTargets();
    if (target?.report) renderReport(target.report, {targetId: target.target_id});
    else if (target) renderEmptyTargetDiff(target);
    const step = STEPS.includes(saved.step) && getStepStates()[saved.step].unlocked ? saved.step : 'documents';
    setActiveStep(step, {preserveScroll: false, restoreY: state.stepScroll[step]});
    message('Đã khôi phục kết quả phiên trước. Chọn lại file S nếu cần tiếp tục đối chiếu.');
  } catch (error) {
    message(error.message || 'Chưa khôi phục được phiên trước.', true);
  } finally {
    setBusy(false);
    renderFiles();
  }
}

bindStepBarEvents();
updateStepUI();

try {
  const response = await fetch('/api/demo/config');
  if (!response.ok) throw new Error('Không lấy được cấu hình demo.');
  state.config = await response.json();
  try {
    validateFiles(state);
  } catch (validationError) {
    state.v1 = [];
    state.s = [];
    state.references = [];
    message(validationError.message, true);
  }
  if (state.config.target_lookup_enabled) {
    $('.intro p:last-child').textContent = 'Nộp S để tìm văn bản đích. Bạn có thể chọn bản ứng viên hoặc bổ sung V1 nếu kho thiếu.';
    $('#upload-title').closest('.section-head').querySelector('.small-label').textContent = 'Bắt đầu bằng văn bản sửa đổi S';
    const base = $('[data-role="v1"]');
    const grid = $('.upload-grid');
    grid.prepend($('[data-role="s"]'));
    base.hidden = true;
    const toggle = selectTargetAction('Tôi có sẵn V1',()=>{
      base.hidden = !base.hidden;
      toggle.textContent = base.hidden ? 'Tôi có sẵn V1' : 'Bỏ chọn V1 thủ công';
      if (base.hidden) {state.v1 = []; resetLookup(); renderFiles();}
    });
    grid.after(toggle);
  }
  if (state.config.sample_picker_enabled) {
    const select = $('#sample-select');
    for (const sample of state.config.samples) {
      const option = node('option',sample.label);
      option.value = sample.id;
      select.append(option);
    }
    select.closest('.sample-row').hidden = false;
  }
  $('#limits').textContent = `Tối đa ${Math.round(state.config.max_file_bytes/1048576)} MB/file · ${state.config.max_reference_files} file tham chiếu`;
  renderFiles();
  await restoreAnalysis();
} catch(error) {state.configFailed = true; message('Không kết nối được API demo. Hãy chạy backend.demo:app rồi tải lại trang.',true);}
