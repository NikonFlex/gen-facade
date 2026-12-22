import {
  FRAMING_MODES,
  METHOD_HINTS,
  REFUSAL_CODES,
  SCORE_EXPLANATION_RU,
  STEP_OUTCOMES,
  TASK_STATEMENT_RU,
  VIEW_SIDES,
  ZOOM_STEPS,
  classifyStepOutcome,
  validateData,
} from './schema.mjs';
import {
  LOAD_STATES,
  buildPreviewProject,
  buildStudioHref,
  createInitialState,
  describeBlindComparison,
  formatHash,
  listMethodIds,
  parseHash,
  pickDefaultSelection,
  resolveStepState,
  summarizeRun,
  transitionLoad,
} from './state.mjs';
import { renderTrajectorySvg } from './trajectory.mjs';
import { createSyncCameraController } from './viewport.mjs';
import { renderWindowDiffs } from './windiff.mjs';

const el = (id) => document.getElementById(id);
let data = null;
let state = createInitialState();
const cameraCtrl = createSyncCameraController();

function fmtNum(val, digits = 1) {
  if (val === null || val === undefined || !Number.isFinite(val)) return '—';
  return Number(val).toFixed(digits);
}

function fmtSigned(val, digits = 1, unit = '') {
  if (val === null || val === undefined || !Number.isFinite(val)) return '—';
  const sign = val > 0 ? '+' : '';
  return `${sign}${Number(val).toFixed(digits)}${unit}`;
}

function methodInfo(methodId) {
  const found = data.methods.find((m) => m.id === methodId);
  return found || { id: methodId, label: methodId, mean: 0, improved: 0 };
}

function activeHouse() {
  return data.houses.find((h) => h.id === state.houseId) || data.houses[0];
}

function outcomeBadge(outcome) {
  if (outcome === STEP_OUTCOMES.ACCEPTED) return { text: 'Принято', cls: 'badge-win' };
  if (outcome === STEP_OUTCOMES.REFUSED) return { text: 'Отказ проверки', cls: 'badge-refusal' };
  if (outcome === STEP_OUTCOMES.REJECTED) return { text: 'Не улучшило', cls: 'badge-warn' };
  return { text: 'Исходник', cls: 'badge-tie' };
}

function syncUrlHash() {
  if (!state.houseId) return;
  const hash = formatHash(state.houseId, state.methodId, state.step);
  if (location.hash !== hash) history.replaceState(null, '', hash);
  const link = el('hashLink');
  link.href = hash;
  link.textContent = hash;
}

function renderSummary() {
  el('taskStatement').textContent =
    `${TASK_STATEMENT_RU}. Шаги показывают запись прогона; правки и баллы даны относительно исходного дома.`;
  el('summaryText').textContent = data.summary;
  el('scoreExplain').textContent = SCORE_EXPLANATION_RU;

  const pills = el('heroPills');
  pills.replaceChildren();
  const countPill = document.createElement('span');
  countPill.className = 'pill pill-muted';
  countPill.textContent = `Домов: ${data.houses.length}`;
  pills.append(countPill);

  for (const m of data.methods) {
    const p = document.createElement('span');
    p.className = m.id === state.methodId ? 'pill' : 'pill pill-muted';
    p.textContent = `${m.label}: ${fmtNum(m.mean, 2)}`;
    pills.append(p);
  }

  const maxMean = Math.max(1, ...data.methods.map((m) => Math.abs(m.mean)));
  const board = el('methodBoard');
  board.replaceChildren();
  for (const m of data.methods) {
    const row = document.createElement('div');
    row.className = `method-row${m.id === state.methodId ? ' is-active' : ''}`;
    const pct = Math.max(0, Math.min(100, (Math.max(0, m.mean) / maxMean) * 100));
    row.innerHTML = `
      <div>${m.label}</div>
      <div class="method-bar"><div class="method-fill" style="width:${pct.toFixed(1)}%"></div></div>
      <div class="method-score">${fmtNum(m.mean, 2)}</div>
      <div class="method-imp">улучш.: ${m.improved}/${data.houses.length}</div>
    `;
    board.append(row);
  }
}

function renderMethodBar() {
  const bar = el('methodBar');
  bar.replaceChildren();
  for (const id of listMethodIds(data)) {
    const m = methodInfo(id);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `seg-btn${state.methodId === id ? ' active' : ''}`;
    btn.dataset.method = id;
    btn.textContent = m.label;
    btn.onclick = () => selectMethod(id);
    bar.append(btn);
  }
}

function renderHouseList() {
  const q = state.query.trim().toLowerCase();
  const filtered = data.houses.filter((h) => {
    if (!q) return true;
    return `${h.id} ${h.title}`.toLowerCase().includes(q);
  });
  el('houseCount').textContent = `Показано: ${filtered.length} из ${data.houses.length}`;

  const list = el('houseList');
  list.replaceChildren();
  for (const h of filtered) {
    const run = summarizeRun(h, state.methodId);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `house-item${h.id === state.houseId ? ' active' : ''}`;
    btn.dataset.houseId = h.id;
    const scoreBadge = run.finalScore > 1e-6
      ? `<span class="badge badge-win">+${fmtNum(run.finalScore, 1)}</span>`
      : '<span class="badge badge-tie">0.0</span>';
    const refBadge = run.refusedCount > 0 ? `<span class="badge badge-refusal">отк. ${run.refusedCount}</span>` : '';
    btn.innerHTML = `
      <div class="house-top"><strong>${h.id}</strong>${scoreBadge}</div>
      <div class="house-sub">${h.title}</div>
      <div class="house-nums">
        <span>принято: <b>${run.acceptedCount}</b>/${run.stepsCount}</span>
        ${refBadge}
      </div>
    `;
    btn.onclick = () => selectHouse(h.id);
    list.append(btn);
  }
}

function renderMetrics(container, lux, rays, score, base) {
  const dLux = base ? lux - base.lux : null;
  const dRays = base ? rays - base.rays : null;
  const dScore = base ? score - base.score : null;
  container.innerHTML = `
    <div class="metric"><span>Балл (0…100)</span><strong>${fmtNum(score, 2)}</strong><small>${base ? fmtSigned(dScore, 2) : 'старт'}</small></div>
    <div class="metric"><span>Свет гостиной</span><strong>${fmtNum(lux, 1)} лк</strong><small>${base ? fmtSigned(dLux, 1, ' лк') : 'минимум'}</small></div>
    <div class="metric"><span>Лучи к спальням</span><strong>${fmtNum(rays, 0)}</strong><small>${base ? fmtSigned(dRays, 0, ' луч.') : 'с улицы'}</small></div>
  `;
}

function renderStepTimeline(house, resolved) {
  const steps = house.runs?.[state.methodId] || [];
  const strip = el('stepStrip');
  strip.replaceChildren();

  const startBtn = document.createElement('button');
  startBtn.type = 'button';
  startBtn.className = `step-btn${state.step === 0 ? ' active' : ''}`;
  startBtn.dataset.step = '0';
  startBtn.innerHTML = `
    <div class="step-top"><strong>Старт (0)</strong><span class="badge badge-tie">База</span></div>
    <div class="step-label">Исходный дом</div>
    <div class="step-sub">Балл: ${fmtNum(house.base.score, 2)}</div>
  `;
  startBtn.onclick = () => selectStep(0);
  strip.append(startBtn);

  steps.forEach((s, idx) => {
    const num = idx + 1;
    const outcome = classifyStepOutcome(s);
    const b = outcomeBadge(outcome);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `step-btn outcome-${outcome}${state.step === num ? ' active' : ''}`;
    btn.dataset.step = String(num);
    btn.innerHTML = `
      <div class="step-top"><strong>Шаг ${num}</strong><span class="badge ${b.cls}">${b.text}</span></div>
      <div class="step-label">#${s.action} · ${s.label}</div>
      <div class="step-sub">Лучший балл: ${fmtNum(s.score, 2)}</div>
    `;
    btn.onclick = () => selectStep(num);
    strip.append(btn);
  });

  renderDecisionCard(house, resolved);
}

function renderDecisionCard(house, resolved) {
  const card = el('decisionCard');
  if (resolved.stepIndex === 0 || !resolved.step) {
    card.innerHTML = `
      <div class="dec-row"><span class="dec-key">Состояние</span><span>Исходный дом до начала правок. Нажмите «Шаг 1», «Шаг 2» или «Шаг 3», чтобы увидеть изменения.</span></div>
    `;
    return;
  }
  const s = resolved.step;
  const b = outcomeBadge(resolved.outcome);
  const blindCmp = describeBlindComparison(house, state.methodId, resolved.stepIndex);
  const blindRow = blindCmp
    ? `<div class="dec-row"><span class="dec-key">Параллельная ветка (без обратной связи)</span><span>${blindCmp.text}</span></div>`
    : '';
  const revertNote = resolved.reverted
    ? `<div class="dec-revert">Возврат к лучшему состоянию (шаг ${resolved.bestStepIdx}): на сцене и схеме ниже показан последний сохранённый вариант.</div>`
    : '';
  card.innerHTML = `
    <div class="dec-row"><span class="dec-key">Что меняли</span><span><b>#${s.action} · ${s.label}</b></span></div>
    <div class="dec-row"><span class="dec-key">Пояснение шага</span><span>${s.reason || 'Проверка очередного варианта окна по задаче'}</span></div>
    <div class="dec-row"><span class="dec-key">Результат проверки</span><span><span class="badge ${b.cls}">${b.text}</span> ${s.feedback || ''}</span></div>
    ${blindRow}
    ${revertNote}
  `;
}

function renderCompareTable(house) {
  const body = el('compareBody');
  body.replaceChildren();
  const methodIds = listMethodIds(data);
  const rows = methodIds.map((id) => ({ id, info: methodInfo(id), run: summarizeRun(house, id) }));
  const bestScore = Math.max(...rows.map((r) => r.run.finalScore));

  for (const r of rows) {
    const tr = document.createElement('tr');
    if (r.id === state.methodId) tr.className = 'is-active';
    const isTop = r.run.finalScore > 1e-6 && Math.abs(r.run.finalScore - bestScore) < 1e-6;
    const scoreHtml = isTop
      ? `<span class="badge badge-win">${fmtNum(r.run.finalScore, 2)}</span>`
      : fmtNum(r.run.finalScore, 2);
    tr.innerHTML = `
      <td>${r.info.label}</td>
      <td>${scoreHtml}</td>
      <td>${fmtNum(r.run.finalLux, 1)} (${fmtSigned(r.run.deltaLux, 1)})</td>
      <td>${fmtNum(r.run.finalRays, 0)} (${fmtSigned(r.run.deltaRays, 0)})</td>
      <td>${r.run.acceptedCount} / ${r.run.refusedCount}</td>
    `;
    tr.onclick = () => selectMethod(r.id);
    body.append(tr);
  }
}

function renderActiveStage() {
  const house = activeHouse();
  if (!house) return;
  const resolved = resolveStepState(house, state.methodId, state.step);
  const mInfo = methodInfo(state.methodId);
  const b = outcomeBadge(resolved.outcome);

  el('houseTitle').textContent = house.title || house.id;
  el('methodHint').textContent = METHOD_HINTS[state.methodId] || mInfo.label;
  syncUrlHash();

  el('afterTitle').textContent = resolved.stepIndex === 0
    ? `После · ${mInfo.label} (старт)`
    : `После · ${mInfo.label} · шаг ${resolved.stepIndex}`;
  const afterBadge = el('afterBadge');
  afterBadge.textContent = resolved.reverted ? `${b.text} · возврат` : b.text;
  afterBadge.className = `badge ${b.cls}`;
  el('card-after').className = `vp-card outcome-${resolved.outcome}`;

  renderMetrics(el('beforeMetrics'), house.base.lux, house.base.rays, house.base.score, null);
  renderMetrics(el('afterMetrics'), resolved.lux, resolved.rays, resolved.score, house.base);

  el('beforeStudio').href = buildStudioHref(house.base.project);
  el('afterStudio').href = buildStudioHref(resolved.project);

  const beforePreview = buildPreviewProject(house.base.project, state.framing, state.zoomScale);
  const afterPreview = buildPreviewProject(resolved.project, state.framing, state.zoomScale);
  const beforeKey = `${house.id}:base:${state.framing}:${state.zoomScale}`;
  const afterKey = `${house.id}:${state.methodId}:best${resolved.bestStepIdx}:${state.framing}:${state.zoomScale}`;

  cameraCtrl.mountSlot('before', el('card-before').querySelector('.vp-stage'), beforeKey, beforePreview);
  cameraCtrl.mountSlot('after', el('card-after').querySelector('.vp-stage'), afterKey, afterPreview);

  renderStepTimeline(house, resolved);
  renderWindowDiffs(el('windowDiffBox'), house.base.project, resolved.project);
  const methodsForChart = listMethodIds(data).map((id) => methodInfo(id));
  renderTrajectorySvg(el('trajectoryBox'), house, methodsForChart, state.methodId, state.step, selectStep);
  renderCompareTable(house);
}

function selectHouse(houseId) {
  const house = data.houses.find((h) => h.id === houseId);
  if (!house) return;
  const steps = house.runs?.[state.methodId] || [];
  state = { ...state, houseId, step: steps.length };
  renderHouseList();
  renderActiveStage();
}

function selectMethod(methodId) {
  const house = activeHouse();
  const steps = house?.runs?.[methodId] || [];
  state = { ...state, methodId, step: Math.min(state.step, steps.length) || steps.length };
  renderSummary();
  renderMethodBar();
  renderHouseList();
  renderActiveStage();
}

function selectStep(stepNum) {
  state = { ...state, step: stepNum };
  renderActiveStage();
}

function stepHouse(delta) {
  const items = [...el('houseList').querySelectorAll('.house-item')];
  if (!items.length) return;
  const idx = items.findIndex((n) => n.dataset.houseId === state.houseId);
  const next = items[(idx + delta + items.length) % items.length];
  if (next) selectHouse(next.dataset.houseId);
}

function stepZoom(delta) {
  const curIdx = ZOOM_STEPS.findIndex((z) => Math.abs(z - state.zoomScale) < 0.01);
  const baseIdx = curIdx === -1 ? 1 : curIdx;
  const nextIdx = Math.max(0, Math.min(ZOOM_STEPS.length - 1, baseIdx + delta));
  state = { ...state, zoomScale: ZOOM_STEPS[nextIdx] };
  el('zoomLabel').textContent = `${Math.round(state.zoomScale * 100)}%`;
  renderActiveStage();
}

function wireControls() {
  for (const sideId of Object.keys(VIEW_SIDES)) {
    el(`side-${sideId}`).onclick = () => {
      state = { ...state, side: sideId };
      for (const id of Object.keys(VIEW_SIDES)) el(`side-${id}`).classList.toggle('active', id === sideId);
      cameraCtrl.setSide(sideId);
    };
  }
  el('resetCamera').onclick = () => {
    state = { ...state, side: 'street', zoomScale: 1.0 };
    el('side-street').classList.add('active');
    el('side-garden').classList.remove('active');
    el('zoomLabel').textContent = '100%';
    cameraCtrl.setSide('street');
    renderActiveStage();
  };
  for (const frameId of Object.keys(FRAMING_MODES)) {
    el(`frame-${frameId}`).onclick = () => {
      state = { ...state, framing: frameId };
      for (const id of Object.keys(FRAMING_MODES)) el(`frame-${id}`).classList.toggle('active', id === frameId);
      renderActiveStage();
    };
  }
  el('zoomOut').onclick = () => stepZoom(-1);
  el('zoomIn').onclick = () => stepZoom(1);
  el('prevHouse').onclick = () => stepHouse(-1);
  el('nextHouse').onclick = () => stepHouse(1);
  el('searchInput').oninput = (e) => {
    state = { ...state, query: e.target.value };
    renderHouseList();
  };
  el('copyLink').onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      el('copyLink').textContent = 'Скопировано';
      setTimeout(() => { el('copyLink').textContent = 'Копировать ссылку'; }, 1500);
    } catch {
      el('copyLink').textContent = 'Ссылка в адресе';
    }
  };
  window.addEventListener('hashchange', () => {
    if (!data) return;
    const parsed = parseHash(location.hash, data);
    if (!parsed) return;
    state = { ...state, ...parsed };
    renderSummary();
    renderMethodBar();
    renderHouseList();
    renderActiveStage();
  });
}

async function boot() {
  wireControls();
  state = transitionLoad(state, LOAD_STATES.LOADING);
  try {
    const resp = await fetch('data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    data = validateData(await resp.json());
    state = transitionLoad(state, LOAD_STATES.READY);
    const parsed = parseHash(location.hash, data);
    const def = pickDefaultSelection(data);
    state = { ...state, ...(parsed || def) };
    renderSummary();
    renderMethodBar();
    renderHouseList();
    renderActiveStage();
  } catch (err) {
    state = transitionLoad(state, LOAD_STATES.FAILED, 'load_failed');
    el('errorBanner').hidden = false;
    el('errorBanner').textContent = `${REFUSAL_CODES.load_failed} (${err.message})`;
  }
}

boot();
