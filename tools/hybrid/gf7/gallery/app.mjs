import {
  EXTRA_MODE_BANNER_RU,
  FINE_MODE_BANNER_RU,
  FRAMING_MODES,
  GARDEN_METRIC_NOTE_RU,
  GOAL_LABELS,
  METHOD_HINTS,
  PRECISION_LABELS,
  PRECISION_SWITCH_LABELS,
  REFUSAL_CODES,
  SCORE_EXPLANATION_RU,
  STEP_OUTCOMES,
  VIEW_SIDES,
  ZOOM_STEPS,
  classifyStepOutcome,
  validateData,
} from './schema.mjs';
import {
  LOAD_STATES,
  buildPanelLinks,
  buildPrecisionHref,
  buildPreviewProject,
  buildStudioHref,
  createInitialState,
  defaultSideForGoal,
  describeLossVsOracle,
  detectGalleryMode,
  detectPrecisionMode,
  findJob,
  formatDecisionDetail,
  formatHash,
  isBlindOnlyMode,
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
  return data.methods.find((m) => m.id === methodId) || { id: methodId, label: methodId, mean: 0, improved: 0 };
}

function activeHouse() {
  return data.houses.find((h) => h.id === state.houseId) || data.houses[0];
}

function outcomeBadge(outcome) {
  if (outcome === STEP_OUTCOMES.ACCEPTED) return { text: 'Принято', cls: 'badge-win' };
  if (outcome === STEP_OUTCOMES.REFUSED) return { text: 'Отказ', cls: 'badge-refusal' };
  if (outcome === STEP_OUTCOMES.REJECTED) return { text: 'Не улучшило', cls: 'badge-warn' };
  return { text: 'Исходник', cls: 'badge-tie' };
}

function syncSideButtons() {
  for (const id of Object.keys(VIEW_SIDES)) {
    const btn = el(`side-${id}`);
    if (btn) btn.classList.toggle('active', id === state.side);
  }
}

function applyGoalDefaultSide(goal) {
  state = { ...state, side: defaultSideForGoal(goal) };
  syncSideButtons();
  cameraCtrl.setSide(state.side);
}

function syncUrlHash() {
  if (!state.houseId) return;
  const hash = formatHash(state.houseId, state.goal, state.methodId, state.step);
  if (location.hash !== hash) history.replaceState(null, '', hash);
  const link = el('hashLink');
  link.href = hash;
  link.textContent = hash;
  const pLink = el('precisionSwitchLink');
  if (pLink && data?.precisionLink) {
    const href = buildPrecisionHref(data.precisionLink, hash);
    if (href) pLink.href = href;
  }
}

function renderSummary() {
  const mode = detectGalleryMode(data);
  const precision = detectPrecisionMode(location.pathname, data.precision);
  const precisionBadge = PRECISION_LABELS[precision];
  const eyebrow = mode === 'fine'
    ? `${precisionBadge} · ${FINE_MODE_BANNER_RU}`
    : mode === 'transfer'
      ? `${precisionBadge} · ${EXTRA_MODE_BANNER_RU}`
      : precisionBadge;
  const subtitle = mode === 'fine'
    ? 'Проверка на 48 домах с мелкими сдвигами окна спальни: Qwen выбирает цель один раз, без повторного вызова модели.'
    : mode === 'transfer'
      ? 'Проверка тех же просьб на дополнительной выборке домов: Qwen выбирает цель один раз, без повторного вызова модели.'
      : 'Выбираем дом, текстовый запрос клиента и сравниваем, как с ним справляются разные подходы за три шага.';
  el('heroEyebrow').textContent = eyebrow;
  el('heroSubtitle').textContent = subtitle;

  const nav = el('panelNav');
  nav.replaceChildren();
  for (const link of buildPanelLinks(mode)) {
    const a = document.createElement('a');
    a.className = `panel-link${link.mode === mode ? ' active' : ''}`;
    a.href = link.href;
    a.textContent = link.label;
    nav.append(a);
  }
  const pHref = buildPrecisionHref(data.precisionLink, location.hash);
  if (pHref) {
    const pa = document.createElement('a');
    pa.id = 'precisionSwitchLink';
    pa.className = 'panel-link';
    pa.href = pHref;
    pa.textContent = PRECISION_SWITCH_LABELS[precision];
    nav.append(pa);
  }

  el('summaryText').textContent = data.summary;
  el('scoreExplain').textContent = SCORE_EXPLANATION_RU;
  el('gardenExplain').textContent = GARDEN_METRIC_NOTE_RU;
  el('gardenNoteInline').textContent = GARDEN_METRIC_NOTE_RU;

  const pills = el('heroPills');
  pills.replaceChildren();
  const countPill = document.createElement('span');
  countPill.className = 'pill pill-muted';
  countPill.textContent = `Домов: ${data.houses.length}`;
  pills.append(countPill);

  for (const m of data.methods) {
    const p = document.createElement('span');
    p.className = m.id === state.methodId ? 'pill' : 'pill pill-muted';
    p.textContent = `${m.label}: ${fmtNum(m.mean, 1)}%`;
    pills.append(p);
  }

  const maxMean = Math.max(1, ...data.methods.map((m) => Math.abs(m.mean)));
  const totalJobs = data.houses.reduce((acc, h) => acc + h.jobs.length, 0);
  const board = el('methodBoard');
  board.replaceChildren();
  for (const m of data.methods) {
    const row = document.createElement('div');
    row.className = `method-row${m.id === state.methodId ? ' is-active' : ''}`;
    const pct = Math.max(0, Math.min(100, (Math.max(0, m.mean) / maxMean) * 100));
    row.innerHTML = `
      <div>${m.label}</div>
      <div class="method-bar"><div class="method-fill" style="width:${pct.toFixed(1)}%"></div></div>
      <div class="method-score">${fmtNum(m.mean, 1)}%</div>
      <div class="method-imp">${m.improved}/${totalJobs}</div>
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
  const filtered = data.houses.filter((h) => !q || `${h.id} ${h.title}`.toLowerCase().includes(q));
  el('houseCount').textContent = `Показано: ${filtered.length} из ${data.houses.length}`;

  const list = el('houseList');
  list.replaceChildren();
  for (const h of filtered) {
    const avg = h.jobs.reduce((acc, j) => acc + (j.runs?.[state.methodId]?.score ?? 0), 0) / Math.max(1, h.jobs.length);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `house-item${h.id === state.houseId ? ' active' : ''}`;
    btn.dataset.houseId = h.id;
    const badgeCls = avg > 0.05 ? 'badge-win' : avg < -0.05 ? 'badge-refusal' : 'badge-tie';
    btn.innerHTML = `
      <div class="house-top"><strong>${h.id}</strong><span class="badge ${badgeCls}">${fmtSigned(avg, 1, '%')}</span></div>
      <div class="house-sub">${h.title}</div>
    `;
    btn.onclick = () => selectHouse(h.id);
    list.append(btn);
  }
}

function renderJobCards(house) {
  const wrap = el('jobCards');
  wrap.replaceChildren();
  for (const job of house.jobs) {
    const sum = summarizeRun(house, job.goal, state.methodId);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `job-card${job.goal === state.goal ? ' active' : ''}`;
    btn.dataset.goal = job.goal;
    const scoreCls = sum.finalScore > 0.05 ? 'badge-win' : sum.finalScore < -0.05 ? 'badge-refusal' : 'badge-tie';
    const matchText = state.methodId === 'fixed'
      ? 'без текста (0, 5, 7)'
      : sum.goalMatched
        ? 'цель совпала'
        : `выбрана: ${GOAL_LABELS[sum.run?.goal] || sum.run?.goal || '—'}`;
    btn.innerHTML = `
      <div class="job-card-top">
        <span class="job-card-title">${GOAL_LABELS[job.goal] || job.goal}</span>
        <span class="badge ${scoreCls}">${fmtSigned(sum.finalScore, 1, '%')}</span>
      </div>
      <div class="job-card-text">«${job.text}»</div>
      <div class="job-card-foot">
        <span>${matchText}</span>
        <span>· принятых: ${sum.acceptedCount}/${sum.stepsCount}</span>
      </div>
    `;
    btn.onclick = () => selectJob(job.goal);
    wrap.append(btn);
  }
}

function renderMetrics(container, res, baseRes) {
  const dLiving = baseRes ? res.living - baseRes.living : null;
  const dRays = baseRes ? res.privateRays - baseRes.privateRays : null;
  const dGarden = baseRes ? res.garden - baseRes.garden : null;
  container.innerHTML = `
    <div class="metric"><span>Свет гостиной</span><strong>${fmtNum(res.living, 1)} лк</strong><small>${baseRes ? fmtSigned(dLiving, 1, ' лк') : 'база'}</small></div>
    <div class="metric"><span>Лучи к спальням</span><strong>${fmtNum(res.privateRays, 0)}</strong><small>${baseRes ? fmtSigned(dRays, 0, ' луч.') : 'с улицы'}</small></div>
    <div class="metric"><span>Окна в сад*</span><strong>${fmtNum(res.garden, 2)} м²</strong><small>${baseRes ? fmtSigned(dGarden, 2, ' м²') : 'площадь'}</small></div>
  `;
}

function formatProbeMeasurements(res) {
  if (!res) return 'измерения не получены';
  return `свет ${fmtNum(res.living, 1)} лк, лучи ${fmtNum(res.privateRays, 0)}, сад ${fmtNum(res.garden, 2)} м²`;
}

function renderAgentFlow(house, job, run) {
  const wrap = el('agentFlowCard');
  if (!run) {
    wrap.innerHTML = '';
    return;
  }
  const blindOnly = isBlindOnlyMode(data);
  const recognized = GOAL_LABELS[run.goal] || run.goal;
  const trueLabel = GOAL_LABELS[job.goal] || job.goal;
  const matched = run.goal === job.goal;
  const second = GOAL_LABELS[run.second] || run.second;

  let goalKey = 'Понятая цель';
  let goalVal = `${recognized}${matched ? '' : ` (клиент просил: ${trueLabel})`}`;
  if (state.methodId === 'fixed') {
    goalKey = 'Режим работы';
    goalVal = 'Без текста: проверяет три разных инструмента (0, 5, 7)';
  } else if (state.methodId === 'oracle') {
    goalKey = 'Заданная цель';
    goalVal = `${trueLabel} (контроль правильного понимания)`;
  }

  const first = run.steps?.[0];
  let firstText = 'нет данных';
  if (first) {
    const b = outcomeBadge(classifyStepOutcome(first));
    firstText = first.ok
      ? `${b.text}: ${formatProbeMeasurements(first.result)}`
      : `Отказ: ${first.reason || 'ограничение проверки'}`;
  }

  let secondKey = 'Второй инструмент';
  let secondVal = second;
  if (state.methodId === 'fixed') {
    secondVal = 'Не выбирается — фиксированный порядок 0, 5, 7';
  } else if (blindOnly || state.methodId === 'blind') {
    secondKey = 'Повторный выбор';
    secondVal = `Без перепланирования (${second})`;
  } else if (state.methodId !== 'agent') {
    secondVal = `${second} (без повторного вызова модели)`;
  }

  const loss = describeLossVsOracle(house, job.goal, state.methodId);
  const lossText = state.methodId === 'oracle'
    ? 'Контроль правильного понимания (не верхняя граница)'
    : loss.behindOracle
      ? `Ниже эталона на ${fmtNum(loss.gap, 1)} п.п. (${fmtNum(run.score, 1)}% при ${fmtNum(loss.oracleScore, 1)}% у эталона)`
      : 'Не уступил эталонной цели';

  wrap.innerHTML = `
    <div class="flow-item${state.methodId !== 'fixed' && !matched ? ' is-warn' : ''}">
      <span class="flow-key">${goalKey}</span>
      <span class="flow-val">${goalVal}</span>
    </div>
    <div class="flow-item">
      <span class="flow-key">Ответ движка на 1-ю пробу</span>
      <span class="flow-val">${firstText}</span>
    </div>
    <div class="flow-item">
      <span class="flow-key">${secondKey}</span>
      <span class="flow-val">${secondVal}</span>
    </div>
    <div class="flow-item${loss.behindOracle ? ' is-loss' : ''}">
      <span class="flow-key">Сравнение с эталоном</span>
      <span class="flow-val">${lossText}</span>
    </div>
  `;
}

function renderStepTimeline(resolved) {
  const steps = resolved.run?.steps || [];
  const strip = el('stepStrip');
  strip.replaceChildren();

  const startBtn = document.createElement('button');
  startBtn.type = 'button';
  startBtn.className = `step-btn${state.step === 0 ? ' active' : ''}`;
  startBtn.dataset.step = '0';
  startBtn.innerHTML = `
    <div class="step-top"><strong>Старт (0)</strong><span class="badge badge-tie">База</span></div>
    <div class="step-label">Исходный дом</div>
    <div class="step-sub">Улучшение: 0.0%</div>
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
      <div class="step-label">${s.label}</div>
      <div class="step-sub">Улучшение: ${fmtSigned(s.score, 1, '%')}</div>
    `;
    btn.onclick = () => selectStep(num);
    strip.append(btn);
  });

  renderDecisionCard(resolved);
}

function renderDecisionCard(resolved) {
  const card = el('decisionCard');
  if (resolved.stepIndex === 0 || !resolved.step) {
    card.innerHTML = '<div class="dec-row"><span class="dec-key">Состояние</span><span>Исходный дом до правок. Выберите шаг 1, 2 или 3.</span></div>';
    return;
  }
  const s = resolved.step;
  const b = outcomeBadge(resolved.outcome);
  const detail = formatDecisionDetail(s);
  const revertNote = resolved.reverted
    ? `<div class="dec-revert">Оставлен лучший вариант (шаг ${resolved.bestStepIdx}) на 3D-сцене, чертеже окон и в метриках.</div>`
    : '';
  card.innerHTML = `
    <div class="dec-row"><span class="dec-key">Проба шага ${resolved.stepIndex}</span><span><b>${s.label}</b></span></div>
    <div class="dec-row"><span class="dec-key">Ответ движка</span><span><span class="badge ${b.cls}">${b.text}</span> ${detail}</span></div>
    ${revertNote}
  `;
}

function renderCompareTable(house, job) {
  const body = el('compareBody');
  body.replaceChildren();
  const rows = listMethodIds(data).map((id) => ({ id, info: methodInfo(id), sum: summarizeRun(house, job.goal, id) }));
  const best = Math.max(...rows.map((r) => r.sum.finalScore));

  for (const r of rows) {
    const tr = document.createElement('tr');
    if (r.id === state.methodId) tr.className = 'is-active';
    const isTop = r.sum.finalScore > 0.05 && Math.abs(r.sum.finalScore - best) < 0.05;
    const scoreHtml = isTop
      ? `<span class="badge badge-win">${fmtSigned(r.sum.finalScore, 1, '%')}</span>`
      : fmtSigned(r.sum.finalScore, 1, '%');
    const goalShort = GOAL_LABELS[r.sum.run?.goal] || '—';
    const secShort = GOAL_LABELS[r.sum.run?.second] || '—';
    tr.innerHTML = `
      <td>${r.info.label}</td>
      <td>${goalShort} → ${secShort}</td>
      <td>${scoreHtml}</td>
      <td>${r.sum.acceptedCount} / ${r.sum.refusedCount}</td>
    `;
    tr.onclick = () => selectMethod(r.id);
    body.append(tr);
  }
}

function renderActiveStage() {
  const house = activeHouse();
  if (!house) return;
  const job = findJob(house, state.goal);
  if (!job) return;
  state = { ...state, goal: job.goal };
  const resolved = resolveStepState(house, job.goal, state.methodId, state.step);
  const mInfo = methodInfo(state.methodId);
  const b = outcomeBadge(resolved.outcome);

  el('houseTitle').textContent = house.title || house.id;
  el('methodHint').textContent = METHOD_HINTS[state.methodId] || mInfo.label;
  syncUrlHash();

  renderJobCards(house);

  el('afterTitle').textContent = resolved.stepIndex === 0
    ? `Итог · ${mInfo.label} (старт)`
    : `Итог · ${mInfo.label} · шаг ${resolved.stepIndex}`;
  const afterBadge = el('afterBadge');
  afterBadge.textContent = resolved.reverted ? 'Оставлен лучший вариант' : b.text;
  afterBadge.className = `badge ${b.cls}`;
  el('card-after').className = `vp-card outcome-${resolved.outcome}`;

  renderMetrics(el('beforeMetrics'), house.base.result, null);
  renderMetrics(el('afterMetrics'), resolved.result, house.base.result);

  el('beforeStudio').href = buildStudioHref(house.base.project);
  el('afterStudio').href = buildStudioHref(resolved.project);

  const beforePreview = buildPreviewProject(house.base.project, state.framing, state.zoomScale);
  const afterPreview = buildPreviewProject(resolved.project, state.framing, state.zoomScale);
  const beforeKey = `${house.id}:base:${state.framing}:${state.zoomScale}`;
  const afterKey = `${house.id}:${job.goal}:${state.methodId}:best${resolved.bestStepIdx}:${state.framing}:${state.zoomScale}`;

  cameraCtrl.mountSlot('before', el('card-before').querySelector('.vp-stage'), beforeKey, beforePreview);
  cameraCtrl.mountSlot('after', el('card-after').querySelector('.vp-stage'), afterKey, afterPreview);

  renderAgentFlow(house, job, resolved.run);
  renderStepTimeline(resolved);
  renderWindowDiffs(el('windowDiffBox'), house.base.project, resolved.project);
  const methodsForChart = listMethodIds(data).map((id) => methodInfo(id));
  renderTrajectorySvg(el('trajectoryBox'), job, methodsForChart, state.methodId, state.step, selectStep);
  renderCompareTable(house, job);
}

function selectHouse(houseId) {
  const house = data.houses.find((h) => h.id === houseId);
  if (!house) return;
  const job = findJob(house, state.goal);
  const len = job?.runs?.[state.methodId]?.steps?.length || 0;
  state = { ...state, houseId, goal: job?.goal || state.goal, step: len };
  renderHouseList();
  renderActiveStage();
}

function selectJob(goal) {
  const house = activeHouse();
  const job = findJob(house, goal);
  const len = job?.runs?.[state.methodId]?.steps?.length || 0;
  const nextGoal = job?.goal || goal;
  state = { ...state, goal: nextGoal, step: len };
  applyGoalDefaultSide(nextGoal);
  renderActiveStage();
}

function selectMethod(methodId) {
  const house = activeHouse();
  const job = findJob(house, state.goal);
  const len = job?.runs?.[methodId]?.steps?.length || 0;
  state = { ...state, methodId, step: Math.min(state.step, len) || len };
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
    applyGoalDefaultSide(state.goal);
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
    applyGoalDefaultSide(state.goal);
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
