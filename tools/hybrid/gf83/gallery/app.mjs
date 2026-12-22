import { applyPatch } from './patch.mjs';
import {
  AGENT_MODES,
  AGENTS_NOTE_RU,
  EXCEPTION_LABELS,
  FILTERS,
  FRAMING_MODES,
  METHODS,
  NOT_CHECKED_NOTE_RU,
  REFUSAL_CODES,
  REQUEST_NOTE_RU,
  RESEARCH_NOTE_RU,
  VIEW_SIDES,
  ZOOM_STEPS,
  escapeHtml,
  formatExceptionLabel,
  formatFieldRu,
  formatFlowPathsRu,
  formatRoofRu,
  formatStrictReasonRu,
  validateData,
} from './schema.mjs';
import {
  beatsPick,
  buildPreviewProject,
  buildStudioHref,
  createInitialState,
  filterHouses,
  formatHash,
  hasAgents,
  parseHash,
  pickDefaultSelection,
  resolveModePick,
  selectHouseState,
} from './state.mjs';
import { createSyncCameraController } from './viewport.mjs';

const el = (id) => document.getElementById(id);
let data = null;
let state = createInitialState();
const cameraCtrl = createSyncCameraController();

const EXC_SHORT = {
  none: '—',
  flow: 'водосток',
  trim: 'детали',
  both: 'оба',
};

function fmtNum(val, digits = 1) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—';
  return Number(val).toFixed(digits);
}

function fmtDelta(val, base) {
  if (!Number.isFinite(Number(val)) || !Number.isFinite(Number(base))) return '';
  const d = Number(val) - Number(base);
  if (Math.abs(d) < 0.05) return '';
  const sign = d > 0 ? '+' : '';
  return `${sign}${d.toFixed(1)}`;
}

function fmtOklab(facts) {
  const delta = facts?.delta;
  if (delta === null || delta === undefined || !Number.isFinite(Number(delta))) return 'без вставки';
  return Number(delta).toFixed(3);
}

function fmtBelt(facts) {
  if (!facts) return '—';
  if (facts.hasBelt === false) return 'не было';
  if (facts.belt === true) return 'сохранён';
  if (facts.belt === false) return 'утрачен';
  return '—';
}

function activeHouse() {
  return data.houses.find((h) => h.id === state.houseId) || data.houses[0];
}

function activeTrialIndex(house) {
  if (Number.isInteger(state.trialIdx) && state.trialIdx >= 0 && state.trialIdx < house.trials.length) {
    return state.trialIdx;
  }
  return resolveModePick(house, state.mode);
}

function syncHash() {
  if (!state.houseId) return;
  const hash = formatHash(state.houseId, state.mode);
  if (location.hash !== hash) history.replaceState(null, '', hash);
  const link = el('hashLink');
  link.href = hash;
  link.textContent = hash;
}

function renderSummary() {
  el('requestNote').textContent = REQUEST_NOTE_RU;
  el('researchNote').textContent = RESEARCH_NOTE_RU;
  el('notCheckedNote').textContent = NOT_CHECKED_NOTE_RU;
  const wrap = el('summaryPills');
  wrap.replaceChildren();
  for (const m of METHODS) {
    const s = data.summary?.[m.id];
    if (!s) continue;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `pill pill-btn${state.mode === m.id ? ' active' : ''}`;
    btn.textContent = `${m.short}: полных ${s.full}/${s.n} · S ${fmtNum(s.s, 1)} · A ${fmtNum(s.a, 1)}`;
    btn.onclick = () => {
      state = { ...state, mode: m.id, trialIdx: null };
      renderSummary();
      renderMethodBar();
      renderHouseList();
      renderStage();
    };
    wrap.append(btn);
  }
}

function renderMethodBar() {
  const bar = el('methodBar');
  bar.replaceChildren();
  for (const m of METHODS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `seg-btn${state.mode === m.id ? ' active' : ''}`;
    btn.dataset.method = m.id;
    btn.textContent = m.label;
    btn.onclick = () => {
      state = { ...state, mode: m.id, trialIdx: null };
      renderSummary();
      renderMethodBar();
      renderHouseList();
      renderStage();
    };
    bar.append(btn);
  }
}

function renderFilterChips() {
  const wrap = el('filterChips');
  wrap.replaceChildren();
  for (const f of FILTERS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `chip${state.filter === f.id ? ' active' : ''}`;
    btn.dataset.filter = f.id;
    btn.textContent = f.label;
    btn.onclick = () => {
      state = { ...state, filter: f.id };
      renderFilterChips();
      renderHouseList();
    };
    wrap.append(btn);
  }
}

function renderHouseList() {
  const filtered = filterHouses(data, { filter: state.filter, query: state.query });
  el('houseCount').textContent = `Показано: ${filtered.length} из ${data.houses.length}`;
  const list = el('houseList');
  list.replaceChildren();

  for (const h of filtered) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `house-item${h.id === state.houseId ? ' active' : ''}`;
    btn.dataset.houseId = h.id;
    const pickIdx = resolveModePick(h, state.mode);
    const tr = h.trials?.[pickIdx];
    const sVal = tr?.ok && Number.isFinite(Number(tr.s)) ? Number(tr.s) : null;
    const beats = state.mode !== 'strict' && beatsPick(h, state.mode, 'strict');
    const cls = beats || (sVal !== null && sVal >= 99.9)
      ? 'badge-win'
      : sVal !== null && sVal > 0
        ? 'badge-warn'
        : 'badge-tie';
    const tag = beats ? `↑ S ${fmtNum(sVal, 0)}` : `S ${fmtNum(sVal, 0)}`;
    btn.innerHTML = `<strong>${escapeHtml(h.id)}</strong><span class="badge ${cls}">${escapeHtml(tag)}</span>`;
    btn.onclick = () => {
      state = selectHouseState(state, h);
      renderSummary();
      renderMethodBar();
      renderHouseList();
      renderStage();
    };
    list.append(btn);
  }
}

function renderMetrics(container, trial, baseTrial) {
  if (!trial || !trial.ok) {
    container.innerHTML = '<div class="metric"><span>Состояние</span><strong>Отказ (показан исходник)</strong></div>';
    return;
  }
  const sDelta = baseTrial ? fmtDelta(trial.s, baseTrial.s) : '';
  const aDelta = baseTrial ? fmtDelta(trial.a, baseTrial.a) : '';
  const living = trial.signals?.living;
  const garden = trial.signals?.garden || '—';
  const roof = formatRoofRu(trial.facts?.roof);
  const oklab = fmtOklab(trial.facts);
  const belt = fmtBelt(trial.facts);
  container.innerHTML = `
    <div class="metric"><span>S (просьба)</span><strong>${fmtNum(trial.s, 1)}</strong>${sDelta ? `<small>${sDelta} п.п.</small>` : ''}</div>
    <div class="metric"><span>A (диагностики)</span><strong>${fmtNum(trial.a, 1)}</strong>${aDelta ? `<small>${aDelta} п.п.</small>` : ''}</div>
    <div class="metric"><span>Гостиная, лк</span><strong>${Number.isFinite(Number(living)) ? Math.round(Number(living)) : '—'}</strong></div>
    <div class="metric"><span>Сад</span><strong>${escapeHtml(garden)}</strong></div>
    <div class="metric"><span>Крыша</span><strong>${escapeHtml(roof)}</strong></div>
    <div class="metric"><span>OKLab / Пояс</span><strong>${escapeHtml(oklab)}</strong><small>пояс: ${escapeHtml(belt)}</small></div>
  `;
}

function renderAgents(house, shownTrialIdx) {
  const panel = el('agentsPanel');
  if (!hasAgents(house)) {
    panel.hidden = true;
    return;
  }
  panel.hidden = false;
  el('agentsNote').textContent = AGENTS_NOTE_RU;
  const currentTab = AGENT_MODES.some((m) => m.id === state.mode) ? state.mode : 'team';

  const tabs = el('agentTabs');
  tabs.replaceChildren();
  for (const m of AGENT_MODES) {
    const arr = house.agents?.[m.id];
    if (!Array.isArray(arr) || arr.length === 0) continue;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `seg-btn${state.mode === m.id ? ' active' : ''}`;
    btn.dataset.agentMode = m.id;
    btn.textContent = m.label;
    btn.onclick = () => {
      state = { ...state, mode: m.id, trialIdx: null };
      renderSummary();
      renderMethodBar();
      renderStage();
    };
    tabs.append(btn);
  }

  const stepsWrap = el('agentSteps');
  stepsWrap.replaceChildren();
  const steps = house.agents?.[currentTab] || [];
  for (const st of steps) {
    const tr = house.trials?.[st.trial];
    const btn = document.createElement('button');
    btn.type = 'button';
    const isRefusal = tr && !tr.ok;
    btn.className = `agent-step${st.trial === shownTrialIdx ? ' active' : ''}${isRefusal ? ' is-refusal' : ''}`;
    const badgeCls = isRefusal ? 'badge-refusal' : 'badge-win';
    const badgeText = isRefusal ? 'Отказ' : `S ${fmtNum(tr?.s, 0)} · A ${fmtNum(tr?.a, 0)}`;
    btn.innerHTML = `
      <div class="agent-step-top">
        <strong>${escapeHtml(st.role || 'Агент')}</strong>
        <span class="badge ${badgeCls}">${escapeHtml(badgeText)}</span>
      </div>
      <div class="agent-step-label">${escapeHtml(st.label || `Проба #${st.trial}`)}</div>
    `;
    btn.onclick = () => {
      state = { ...state, trialIdx: st.trial };
      renderStage();
    };
    stepsWrap.append(btn);
  }
}

function renderExceptionAndRules(trial) {
  const excBox = el('exceptionBox');
  const excKey = trial?.exception || 'none';
  const excLabel = formatExceptionLabel(excKey, Boolean(trial?.ok));
  const ev = trial?.evidence || {};
  const parts = [`<div class="ev-card${excKey !== 'none' ? ' is-exc' : ''}"><strong>${escapeHtml(excLabel)}</strong>`];
  if (ev.note) parts.push(`<div>${escapeHtml(ev.note)}</div>`);
  const strictReasonRu = formatStrictReasonRu(trial?.strictReason);
  if (strictReasonRu) parts.push(`<div>Причина старого допуска: ${escapeHtml(strictReasonRu)}</div>`);
  if (ev.flow) {
    const fl = ev.flow;
    const pathCount = Array.isArray(fl.paths) ? fl.paths.length : 0;
    const lowCount = Array.isArray(fl.lowWalls) ? fl.lowWalls.length : 0;
    const missCount = Array.isArray(fl.missingWalls) ? fl.missingWalls.length : 0;
    parts.push(
      `<div>Водосток: ${fl.ok ? 'путь подтверждён' : escapeHtml(fl.reason || 'отказ')} · выпусков ${fl.outlets ?? 0} · путей ${pathCount} · нижних стен ${lowCount} · без пути ${missCount}</div>`
    );
    const pathsRu = formatFlowPathsRu(fl.paths);
    if (pathsRu) {
      parts.push(`<div>Принимающие стены: ${escapeHtml(pathsRu)}</div>`);
    }
  }
  if (Array.isArray(ev.lost) && ev.lost.length > 0) {
    parts.push(`<div>Исчезнувшие коды деталей: ${escapeHtml(ev.lost.join(', '))}</div>`);
  }
  parts.push('</div>');
  excBox.innerHTML = parts.join('');

  const rulesBox = el('rulesBox');
  const rules = Array.isArray(trial?.rules) ? trial.rules : [];
  if (rules.length === 0) {
    rulesBox.innerHTML = '<div class="ev-card">Для этой пробы список проверок пуст (отказ до оценки).</div>';
    return;
  }
  rulesBox.innerHTML = rules
    .map(
      (r) => `<div class="rule-row"><span>${escapeHtml(r.label)}</span><span class="badge ${r.pass ? 'badge-win' : 'badge-refusal'}">${r.pass ? 'Да' : 'Нет'}</span></div>`
    )
    .join('');
}

function renderIssues(trial) {
  const box = el('issuesBox');
  const issues = Array.isArray(trial?.issues) ? trial.issues : [];
  if (issues.length > 0) {
    box.innerHTML = issues
      .map((msg) => `<div class="issue-card${trial?.ok ? ' is-info' : ''}">${escapeHtml(msg)}</div>`)
      .join('');
    return;
  }
  if (trial && !trial.ok) {
    box.innerHTML = `<div class="issue-card">Отказ: ${escapeHtml(trial.reason || 'вариант не допущен')}</div>`;
    return;
  }
  box.innerHTML = '<div class="issue-card is-info">По этой пробе замечаний в журнале нет.</div>';
}

function renderTrialsTable(house, shownIdx) {
  const body = el('trialsBody');
  body.replaceChildren();
  house.trials.forEach((tr, idx) => {
    const row = document.createElement('tr');
    row.className = `${idx === shownIdx ? 'is-active ' : ''}${tr.ok ? '' : 'is-refusal'}`.trim();
    const fieldsText = Array.isArray(tr.fields) && tr.fields.length > 0
      ? tr.fields.map(formatFieldRu).join(', ')
      : '—';
    const excText = EXC_SHORT[tr.exception] || '—';
    const statusBadge = tr.ok
      ? '<span class="badge badge-win">Допущена</span>'
      : '<span class="badge badge-refusal">Отказ</span>';
    row.innerHTML = `
      <td>${idx}</td>
      <td>${escapeHtml(tr.label)}</td>
      <td>${statusBadge}</td>
      <td>${escapeHtml(excText)}</td>
      <td>${fmtNum(tr.s, 1)}</td>
      <td>${fmtNum(tr.a, 1)}</td>
      <td>${escapeHtml(fieldsText)}</td>
    `;
    row.onclick = () => {
      state = { ...state, trialIdx: idx };
      renderStage();
    };
    body.append(row);
  });
}

function renderStage() {
  const house = activeHouse();
  if (!house) return;
  syncHash();

  const baseTrial = house.trials[0] || null;
  const shownIdx = activeTrialIndex(house);
  const trial = house.trials[shownIdx] || baseTrial;
  const isOk = Boolean(trial?.ok);
  const hasPatch = isOk && trial?.patch;
  const afterProject = hasPatch ? applyPatch(house.project, trial.patch) : house.project;

  const afterCard = el('card-after');
  const afterBadge = el('afterBadge');
  const notice = el('statusNotice');
  el('afterTitle').textContent = trial?.label || 'Выбранный вариант';

  if (!isOk) {
    afterBadge.className = 'badge badge-refusal';
    afterBadge.textContent = 'Отказ · показан исходник';
    afterCard.className = 'vp-card is-refusal';
    notice.hidden = false;
    notice.className = 'status-notice is-refusal';
    notice.textContent = `Проба #${shownIdx} отклонена (${trial?.reason || 'не прошла проверку'}). На правой сцене показан исходный проект.`;
  } else if (shownIdx === 0) {
    afterBadge.className = 'badge badge-tie';
    afterBadge.textContent = 'Исходник';
    afterCard.className = 'vp-card';
    notice.hidden = false;
    notice.className = 'status-notice';
    notice.textContent = 'Показан исходный проект без изменений.';
  } else if (trial.exception && trial.exception !== 'none') {
    afterBadge.className = 'badge badge-warn';
    afterBadge.textContent = `Допущена · ${EXC_SHORT[trial.exception] || 'исключение'}`;
    afterCard.className = 'vp-card is-ok';
    notice.hidden = false;
    notice.className = 'status-notice is-ok';
    notice.textContent = EXCEPTION_LABELS[trial.exception] || 'Применено экспериментальное исключение.';
  } else {
    afterBadge.className = 'badge badge-win';
    afterBadge.textContent = 'Допущена';
    afterCard.className = 'vp-card is-ok';
    notice.hidden = true;
  }

  renderMetrics(el('beforeMetrics'), baseTrial, null);
  renderMetrics(el('afterMetrics'), trial, baseTrial);
  el('beforeStudio').href = buildStudioHref(house.project);
  el('afterStudio').href = buildStudioHref(afterProject);

  const beforePreview = buildPreviewProject(house.project, state.framing, state.zoomScale);
  const afterPreview = buildPreviewProject(afterProject, state.framing, state.zoomScale);
  const beforeKey = `${house.id}:base:${state.framing}:${state.zoomScale}`;
  const afterKey = hasPatch
    ? `${house.id}:t${shownIdx}:${state.framing}:${state.zoomScale}`
    : beforeKey;

  cameraCtrl.mountSlot('before', el('card-before').querySelector('.vp-stage'), beforeKey, beforePreview);
  cameraCtrl.mountSlot('after', el('card-after').querySelector('.vp-stage'), afterKey, afterPreview);

  renderAgents(house, shownIdx);
  renderExceptionAndRules(trial);
  renderIssues(trial);
  renderTrialsTable(house, shownIdx);
}

function stepZoom(delta) {
  const curIdx = ZOOM_STEPS.findIndex((z) => Math.abs(z - state.zoomScale) < 0.01);
  const baseIdx = curIdx === -1 ? 1 : curIdx;
  const nextIdx = Math.max(0, Math.min(ZOOM_STEPS.length - 1, baseIdx + delta));
  state = { ...state, zoomScale: ZOOM_STEPS[nextIdx] };
  el('zoomLabel').textContent = `${Math.round(state.zoomScale * 100)}%`;
  renderStage();
}

function wireControls() {
  el('searchInput').oninput = (e) => {
    state = { ...state, query: e.target.value };
    renderHouseList();
  };
  for (const sideId of Object.keys(VIEW_SIDES)) {
    el(`side-${sideId}`).onclick = () => {
      state = { ...state, side: sideId };
      for (const id of Object.keys(VIEW_SIDES)) {
        el(`side-${id}`).classList.toggle('active', id === sideId);
      }
      cameraCtrl.setSide(sideId);
    };
  }
  el('resetCamera').onclick = () => {
    state = { ...state, side: 'street', zoomScale: 1.0 };
    el('side-street').classList.add('active');
    el('side-garden').classList.remove('active');
    el('zoomLabel').textContent = '100%';
    cameraCtrl.setSide('street');
    renderStage();
  };
  for (const frameId of Object.keys(FRAMING_MODES)) {
    el(`frame-${frameId}`).onclick = () => {
      state = { ...state, framing: frameId };
      for (const id of Object.keys(FRAMING_MODES)) {
        el(`frame-${id}`).classList.toggle('active', id === frameId);
      }
      renderStage();
    };
  }
  el('zoomOut').onclick = () => stepZoom(-1);
  el('zoomIn').onclick = () => stepZoom(1);
  window.addEventListener('hashchange', () => {
    if (!data) return;
    const parsed = parseHash(location.hash, data);
    if (!parsed) return;
    const targetHouse = data.houses.find((h) => h.id === parsed.houseId);
    const next = targetHouse ? selectHouseState({ ...state, mode: parsed.mode }, targetHouse) : { ...state, ...parsed, trialIdx: null };
    state = next;
    renderSummary();
    renderMethodBar();
    renderHouseList();
    renderStage();
  });
}

async function boot() {
  wireControls();
  try {
    const resp = await fetch('data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    data = validateData(await resp.json());
    const parsed = parseHash(location.hash, data);
    const def = pickDefaultSelection(data);
    state = { ...state, ...(parsed || def), trialIdx: null };
    renderSummary();
    renderMethodBar();
    renderFilterChips();
    renderHouseList();
    renderStage();
  } catch (err) {
    el('errorBanner').hidden = false;
    el('errorBanner').textContent = `${REFUSAL_CODES.load_failed} (${err.message})`;
  }
}

boot();
