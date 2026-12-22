import { renderWindowDiffPanel } from './diffview.mjs';
import { FILTERS, FRAMING_MODES, GOALS, REFUSAL_CODES, SCORE_EXPLANATION_RU, VIEW_SIDES, ZOOM_STEPS } from './schema.mjs';
import {
  LOAD_STATES,
  buildPreviewProject,
  buildStudioHref,
  computeComparison,
  countFilters,
  createInitialState,
  filterHouses,
  formatHash,
  parseHash,
  pickDefaultSelection,
  transitionLoad,
} from './state.mjs';
import { createSyncCameraController } from './viewport.mjs';

const el = (id) => document.getElementById(id);
const houseCache = new Map();
let manifest = null;
let state = createInitialState();
let activeBundle = null;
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

function methodMeta(methodId) {
  return manifest.methods.find((m) => m.method === methodId) || { method: methodId, label: methodId, score: 0, improved: 0 };
}

function actionLabel(actionId) {
  if (actionId === 0) return 'Без правки';
  const found = manifest.actions.find((a) => a.id === actionId);
  return found ? found.label : `#${actionId}`;
}

function compareLabels() {
  const m = methodMeta(state.compareMethod);
  if (m.role === 'programmatic') return { full: 'Программный', short: 'Прогр.' };
  return { full: 'Сравнение', short: 'Сравн.' };
}

function renderSummary() {
  el('galleryTitle').textContent = manifest.title;
  el('gallerySummary').textContent = manifest.summary;
  el('scoreExplain').textContent = SCORE_EXPLANATION_RU;
  el('inlineScoreNote').textContent = SCORE_EXPLANATION_RU;
  el('allHousesHeading').textContent = `Все ${manifest.houses.length} домов (${manifest.totalTasks} заданий, K = 3)`;

  const net = methodMeta(manifest.network);
  const prog = methodMeta(manifest.strongestProgrammatic);
  const oracle = methodMeta('oracle');
  const diff = net.score - prog.score;
  const diffTone = diff > 0 ? 'badge-win' : diff < 0 ? 'badge-loss' : 'badge-tie';

  el('heroDelta').innerHTML = `
    <span class="pill pill-muted">Все ${manifest.houses.length} домов</span>
    <span class="pill">${net.label}: ${fmtNum(net.score, 2)}</span>
    <span class="pill pill-prog">${prog.label}: ${fmtNum(prog.score, 2)}</span>
    <span class="badge ${diffTone}">Δ ${fmtSigned(diff, 2)}</span>
  `;

  const kpi = el('summaryKpis');
  kpi.replaceChildren();
  const cards = [
    { title: net.label, value: fmtNum(net.score, 2), sub: `улучшений: ${net.improved} из ${manifest.totalTasks}`, tone: 'accent' },
    { title: `${prog.label} (сильный программный)`, value: fmtNum(prog.score, 2), sub: `улучшений: ${prog.improved} из ${manifest.totalTasks}`, tone: 'neutral' },
    {
      title: 'Разница: сеть − программный',
      value: fmtSigned(diff, 2),
      sub: diff > 0 ? 'сеть выше сильнейшего программного' : diff < 0 ? 'программный метод выше' : 'равный результат',
      tone: diff > 0 ? 'win' : diff < 0 ? 'loss' : 'neutral',
    },
    { title: 'Полный перебор (верхняя граница)', value: fmtNum(oracle.score, 2), sub: `улучшений: ${oracle.improved} из ${manifest.totalTasks}`, tone: 'muted' },
  ];
  for (const c of cards) {
    const box = document.createElement('div');
    box.className = `kpi-card tone-${c.tone}`;
    box.innerHTML = `<div class="kpi-title">${c.title}</div><div class="kpi-value">${c.value}</div><div class="kpi-sub">${c.sub}</div>`;
    kpi.append(box);
  }

  const maxScore = Math.max(1, ...manifest.methods.map((m) => Math.abs(m.score)));
  const board = el('methodBoard');
  board.replaceChildren();
  for (const m of manifest.methods) {
    const row = document.createElement('div');
    row.className = `method-row role-${m.role}${m.isStrongestProgrammatic ? ' is-strongest' : ''}`;
    const pct = Math.max(0, Math.min(100, (Math.max(0, m.score) / maxScore) * 100));
    const tag = m.method === manifest.network
      ? '<span class="pill">Выбранная сеть</span>'
      : m.isStrongestProgrammatic
        ? '<span class="pill pill-prog">Сильный программный</span>'
        : m.role === 'oracle'
          ? '<span class="pill pill-muted">Перебор</span>'
          : '';
    row.innerHTML = `
      <div class="method-name"><span>${m.label}</span>${tag}</div>
      <div class="method-bar"><div class="method-fill" style="width:${pct.toFixed(1)}%"></div></div>
      <div class="method-score">${fmtNum(m.score, 2)}</div>
      <div class="method-imp">${m.improved}/${manifest.totalTasks}</div>
    `;
    board.append(row);
  }
}

function syncUrlHash() {
  if (!state.houseId) return;
  const hash = formatHash(state.houseId, state.goal);
  if (location.hash !== hash) {
    history.replaceState(null, '', hash);
  }
  const link = el('houseHashLink');
  link.href = hash;
  link.textContent = hash;
}

function renderGoalBar() {
  const bar = el('goalBar');
  bar.replaceChildren();
  for (const g of GOALS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `seg-btn${state.goal === g.id ? ' active' : ''}`;
    btn.dataset.goal = g.id;
    btn.title = g.hint;
    btn.textContent = g.label;
    btn.onclick = () => {
      state = { ...state, goal: g.id };
      syncUrlHash();
      renderAll();
    };
    bar.append(btn);
  }
}

function renderCompareSelect() {
  const sel = el('compareSelect');
  sel.replaceChildren();
  for (const m of manifest.methods) {
    if (!m.hasCases || m.method === 'base' || m.method === manifest.network) continue;
    const suffix = m.isStrongestProgrammatic ? ' ★ сильный' : '';
    sel.add(new Option(`${m.label}${suffix}`, m.method));
  }
  sel.value = state.compareMethod;
  sel.onchange = () => {
    state = { ...state, compareMethod: sel.value };
    renderAll();
  };
}

function renderFilters() {
  const counts = countFilters(manifest, state.goal, state.compareMethod, FILTERS);
  const wrap = el('filterChips');
  wrap.replaceChildren();
  for (const f of FILTERS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `chip${state.filter === f.id ? ' active' : ''}`;
    btn.dataset.filter = f.id;
    btn.innerHTML = `${f.label} <span class="chip-count">${counts[f.id] ?? 0}</span>`;
    btn.onclick = () => {
      state = { ...state, filter: f.id };
      renderHouseList();
    };
    wrap.append(btn);
  }
}

function renderHouseList() {
  const filtered = filterHouses(manifest, {
    goal: state.goal,
    compareMethod: state.compareMethod,
    filter: state.filter,
    sort: state.sort,
    query: state.query,
  });
  el('houseCount').textContent = `Показано: ${filtered.length} из ${manifest.houses.length}`;

  if (filtered.length > 0 && !filtered.some((h) => h.id === state.houseId)) {
    state = { ...state, houseId: filtered[0].id };
    syncUrlHash();
  }

  const list = el('houseList');
  list.replaceChildren();
  if (filtered.length === 0) {
    list.innerHTML = '<div class="empty-list">Нет домов по выбранному фильтру.</div>';
    return;
  }

  const cmpLbl = compareLabels();
  for (const h of filtered) {
    const cmp = computeComparison(h, state.goal, manifest.network, state.compareMethod);
    const item = document.createElement('button');
    item.type = 'button';
    item.className = `house-item${h.id === state.houseId ? ' active' : ''}`;
    item.dataset.houseId = h.id;
    const badge = cmp.winner === 'network'
      ? `<span class="badge badge-win">Сеть +${fmtNum(cmp.diff, 1)}</span>`
      : cmp.winner === 'programmatic'
        ? `<span class="badge badge-loss">${cmpLbl.short} +${fmtNum(-cmp.diff, 1)}</span>`
        : '<span class="badge badge-tie">Равно</span>';
    const refBadge = h.refusalCount > 0 ? `<span class="badge badge-refusal">отк. ${h.refusalCount}</span>` : '';
    item.innerHTML = `
      <div class="house-top"><strong>${h.id}</strong>${badge}</div>
      <div class="house-sub">${h.card.label}${h.card.floors ? ` · ${h.card.floors} эт.` : ''}</div>
      <div class="house-nums">
        <span>Сеть: <b>${fmtNum(cmp.net.score, 1)}</b></span>
        <span>${cmpLbl.short}: <b>${fmtNum(cmp.prog.score, 1)}</b></span>
        ${refBadge}
      </div>
    `;
    item.onclick = () => selectHouse(h.id);
    list.append(item);
  }
  if (state.houseId) loadAndRenderHouse(state.houseId);
}

async function fetchHouseBundle(houseId) {
  if (houseCache.has(houseId)) return houseCache.get(houseId);
  const resp = await fetch(`data/houses/${encodeURIComponent(houseId)}.json`);
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const data = await resp.json();
  houseCache.set(houseId, data);
  return data;
}

function buildSlotDescriptor(bundle, slotId, methodId, cmp) {
  const goalRow = bundle.goals[state.goal][methodId] || {
    action: 0,
    score: 0,
    ok: true,
    attempts: [],
    attemptDetails: [],
    deltaLiving: 0,
    deltaRays: 0,
  };
  const actionId = goalRow.action;
  const project = bundle.projects[String(actionId)] || bundle.projects['0'];
  const trial = actionId === 0 ? null : bundle.trials.find((t) => t.action === actionId);
  const living = actionId === 0 || !trial?.ok ? bundle.base.living : trial.living;
  const rays = actionId === 0 || !trial?.ok ? bundle.base.privateRays : trial.privateRays;

  let badgeText = actionId === 0 ? 'Оставлен исходник' : 'Равный результат';
  let badgeClass = 'badge-tie';
  if (slotId === 'base') {
    badgeText = 'База';
  } else if (slotId === 'network') {
    if (cmp.winner === 'network') {
      badgeText = `Выиграла (+${fmtNum(cmp.diff, 2)})`;
      badgeClass = 'badge-win';
    } else if (cmp.winner === 'programmatic') {
      badgeText = `Уступает (−${fmtNum(-cmp.diff, 2)})`;
      badgeClass = 'badge-loss';
    }
  } else if (slotId === 'compare') {
    if (cmp.winner === 'programmatic') {
      badgeText = `Выиграл (+${fmtNum(-cmp.diff, 2)})`;
      badgeClass = 'badge-win';
    } else if (cmp.winner === 'network') {
      badgeText = `Уступает (−${fmtNum(cmp.diff, 2)})`;
      badgeClass = 'badge-loss';
    }
  }

  return {
    slotId,
    title: methodMeta(methodId).label,
    actionId,
    actionText: actionLabel(actionId),
    attemptDetails: goalRow.attemptDetails || [],
    score: goalRow.score,
    living,
    rays,
    deltaLiving: goalRow.deltaLiving,
    deltaRays: goalRow.deltaRays,
    badgeText,
    badgeClass,
    project,
  };
}

function renderAttemptsHtml(details) {
  if (!details.length) return '';
  const chips = details.map((d, idx) => {
    const cls = d.chosen ? 'att-chosen' : d.ok ? 'att-ok' : 'att-refused';
    const mark = d.chosen ? '★' : d.ok ? '✓' : '✕';
    const tip = d.ok ? `Попытка ${idx + 1}: #${d.action} допустима` : `Попытка ${idx + 1}: #${d.action} отказ (${d.reason})`;
    return `<span class="att-chip ${cls}" title="${tip}">${idx + 1}) #${d.action} ${mark}</span>`;
  });
  return `<span>Попытки:</span> ${chips.join('')}`;
}

function renderViewportCard(desc, houseId) {
  const card = el(`card-${desc.slotId}`);
  card.hidden = false;
  card.className = `vp-card ${desc.badgeClass}`;
  card.querySelector('.vp-title').textContent = desc.title;
  const badge = card.querySelector('.vp-badge');
  badge.textContent = desc.badgeText;
  badge.className = `badge vp-badge ${desc.badgeClass}`;
  card.querySelector('.vp-action').textContent = desc.actionText;

  const attEl = card.querySelector('.vp-attempts');
  if (desc.attemptDetails.length > 0 && desc.attemptDetails.length <= 5) {
    attEl.hidden = false;
    attEl.innerHTML = renderAttemptsHtml(desc.attemptDetails);
  } else if (desc.attemptDetails.length > 5) {
    attEl.hidden = false;
    attEl.innerHTML = `<span>Попытки:</span> <span class="att-chip">все ${desc.attemptDetails.length}</span>`;
  } else {
    attEl.hidden = false;
    attEl.innerHTML = '<span class="att-chip">Исходная сцена · 0 попыток</span>';
  }

  card.querySelector('.vp-metrics').innerHTML = `
    <div class="metric"><span>Оценка (×100)</span><strong>${fmtNum(desc.score, 2)}</strong></div>
    <div class="metric"><span>Свет гостиных</span><strong>${fmtNum(desc.living, 1)} лк</strong><small>${fmtSigned(desc.deltaLiving, 1, ' лк')}</small></div>
    <div class="metric"><span>Лучи к спальням</span><strong>${fmtNum(desc.rays, 0)}</strong><small>${fmtSigned(desc.deltaRays, 0, ' луч.')}</small></div>
  `;

  // Full native Studio 3.7 link always carries the unmodified real project
  card.querySelector('.vp-studio-link').href = buildStudioHref(desc.project);

  const previewProject = buildPreviewProject(desc.project, state.framing, state.zoomScale);
  const stageKey = `${houseId}:a${desc.actionId}:${state.framing}:${state.zoomScale}`;
  cameraCtrl.mountSlot(desc.slotId, card.querySelector('.vp-stage'), stageKey, previewProject);
}

function renderDiffView(bundle) {
  const goalMap = bundle.goals[state.goal];
  const netAction = goalMap[manifest.network]?.action ?? 0;
  const progAction = goalMap[state.compareMethod]?.action ?? 0;
  const baseProject = bundle.projects['0'];
  const netProject = bundle.projects[String(netAction)] || baseProject;
  const progProject = bundle.projects[String(progAction)] || baseProject;
  const cmpLbl = compareLabels();
  el('diffCompareLegend').textContent = cmpLbl.full;
  renderWindowDiffPanel(
    el('windowDiffGrid'),
    { baseProject, netProject, progProject },
    state.side,
    cmpLbl.short
  );
}

function renderTables(bundle) {
  const goalMap = bundle.goals[state.goal];
  const picksByAction = new Map();
  const triedByAction = new Map();
  const cmpLbl = compareLabels();

  for (const [mId, label] of [[manifest.network, 'Сеть'], [state.compareMethod, cmpLbl.full], ['oracle', 'Перебор']]) {
    const entry = goalMap[mId];
    if (!entry) continue;
    if (!picksByAction.has(entry.action)) picksByAction.set(entry.action, []);
    picksByAction.get(entry.action).push(label);
    if (mId !== 'oracle') {
      for (const aId of entry.attempts || []) {
        if (!triedByAction.has(aId)) triedByAction.set(aId, []);
        triedByAction.get(aId).push(label);
      }
    }
  }

  const validTrials = bundle.trials.filter((t) => t.ok);
  const refusedTrials = bundle.trials.filter((t) => !t.ok);
  el('validSummary').textContent = `Допустимые правки и выбор методов (${validTrials.length} из ${bundle.trials.length})`;
  el('refusalSummary').textContent = `Отказы проверок по всем правкам (${refusedTrials.length} из ${bundle.trials.length})`;

  const validBody = el('validBody');
  validBody.replaceChildren();
  const basePicks = picksByAction.get(0) || [];
  const baseTr = document.createElement('tr');
  baseTr.innerHTML = `
    <td>#0</td>
    <td>без правки (исходник)</td>
    <td>${fmtNum(bundle.base.living, 1)} лк</td>
    <td>${fmtNum(bundle.base.privateRays, 0)}</td>
    <td>${basePicks.map((p) => `<span class="pill">${p}</span>`).join(' ') || '—'}</td>
  `;
  validBody.append(baseTr);

  for (const t of validTrials) {
    const picks = picksByAction.get(t.action) || [];
    const tried = (triedByAction.get(t.action) || []).filter((x) => !picks.includes(x));
    const tags = [
      ...picks.map((p) => `<span class="pill">${p} ★</span>`),
      ...tried.map((p) => `<span class="pill pill-muted">проб. ${p}</span>`),
    ];
    const tr = document.createElement('tr');
    if (picks.length) tr.className = 'trial-picked';
    tr.innerHTML = `
      <td>#${t.action}</td>
      <td>${t.body}</td>
      <td>${fmtNum(t.living, 1)} лк (${fmtSigned(t.deltaLiving, 1)})</td>
      <td>${fmtNum(t.privateRays, 0)} (${fmtSigned(t.deltaRays, 0)})</td>
      <td>${tags.join(' ') || '—'}</td>
    `;
    validBody.append(tr);
  }

  const refBody = el('refusalBody');
  refBody.replaceChildren();
  if (!refusedTrials.length) {
    refBody.innerHTML = '<tr><td colspan="4">Отказов проверок для этого дома нет.</td></tr>';
    return;
  }
  for (const t of refusedTrials) {
    const tried = triedByAction.get(t.action) || [];
    const tr = document.createElement('tr');
    tr.className = 'trial-refused';
    tr.innerHTML = `
      <td>#${t.action}</td>
      <td>${t.body}</td>
      <td><span class="badge badge-refusal">${t.reason}</span></td>
      <td>${tried.map((p) => `<span class="pill pill-prog">${p}</span>`).join(' ') || 'не пробовались'}</td>
    `;
    refBody.append(tr);
  }
}

async function loadAndRenderHouse(houseId) {
  const banner = el('errorBanner');
  banner.hidden = true;
  if (state.loadState !== LOAD_STATES.LOADING) {
    state = transitionLoad(state, LOAD_STATES.LOADING);
  }
  try {
    const bundle = await fetchHouseBundle(houseId);
    if (state.houseId !== houseId) return;
    activeBundle = bundle;
    state = transitionLoad(state, LOAD_STATES.READY);
    const cmp = computeComparison(bundle, state.goal, manifest.network, state.compareMethod);

    el('activeHouseTitle').textContent = `${bundle.id} · ${bundle.card.label}`;
    el('activeHouseMeta').textContent = [
      bundle.card.scheme,
      bundle.card.area ? `${fmtNum(bundle.card.area, 1)} м²` : '',
      bundle.card.roof ? `крыша: ${bundle.card.roof}` : '',
      bundle.card.garden ? `сад: ${bundle.card.garden}` : '',
    ].filter(Boolean).join(' · ');
    syncUrlHash();

    const grid = el('viewportGrid');
    grid.dataset.layout = state.layout;

    if (state.layout === 'triple') {
      renderViewportCard(buildSlotDescriptor(bundle, 'base', 'base', cmp), houseId);
    } else {
      el('card-base').hidden = true;
      cameraCtrl.unmountSlot('base', el('card-base').querySelector('.vp-stage'));
    }
    renderViewportCard(buildSlotDescriptor(bundle, 'network', manifest.network, cmp), houseId);
    renderViewportCard(buildSlotDescriptor(bundle, 'compare', state.compareMethod, cmp), houseId);
    renderDiffView(bundle);
    renderTables(bundle);
  } catch (err) {
    state = transitionLoad(state, LOAD_STATES.FAILED, 'load_failed');
    banner.hidden = false;
    banner.textContent = `${REFUSAL_CODES.load_failed} (${err.message})`;
  }
}

function selectHouse(houseId) {
  state = { ...state, houseId };
  syncUrlHash();
  for (const node of el('houseList').querySelectorAll('.house-item')) {
    node.classList.toggle('active', node.dataset.houseId === houseId);
  }
  loadAndRenderHouse(houseId);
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
  if (state.houseId) loadAndRenderHouse(state.houseId);
}

function wireControls() {
  for (const sideId of Object.keys(VIEW_SIDES)) {
    el(`side-${sideId}`).onclick = () => {
      state = { ...state, side: sideId };
      for (const id of Object.keys(VIEW_SIDES)) {
        el(`side-${id}`).classList.toggle('active', id === sideId);
      }
      cameraCtrl.setSide(sideId);
      if (activeBundle) renderDiffView(activeBundle);
    };
  }
  el('resetCamera').onclick = () => {
    state = { ...state, side: 'street', zoomScale: 1.0 };
    el('side-street').classList.add('active');
    el('side-garden').classList.remove('active');
    el('zoomLabel').textContent = '100%';
    cameraCtrl.setSide('street');
    if (state.houseId) loadAndRenderHouse(state.houseId);
  };
  for (const frameId of Object.keys(FRAMING_MODES)) {
    el(`frame-${frameId}`).onclick = () => {
      state = { ...state, framing: frameId };
      for (const id of Object.keys(FRAMING_MODES)) {
        el(`frame-${id}`).classList.toggle('active', id === frameId);
      }
      if (state.houseId) loadAndRenderHouse(state.houseId);
    };
  }
  el('zoomOut').onclick = () => stepZoom(-1);
  el('zoomIn').onclick = () => stepZoom(1);
  el('layoutToggle').onclick = () => {
    state = { ...state, layout: state.layout === 'triple' ? 'pair' : 'triple' };
    el('layoutToggle').textContent = state.layout === 'triple' ? '2 окна' : '3 окна';
    if (state.houseId) loadAndRenderHouse(state.houseId);
  };
  el('sortSelect').onchange = (e) => {
    state = { ...state, sort: e.target.value };
    renderHouseList();
  };
  el('searchInput').oninput = (e) => {
    state = { ...state, query: e.target.value };
    renderHouseList();
  };
  el('prevHouse').onclick = () => stepHouse(-1);
  el('nextHouse').onclick = () => stepHouse(1);
  el('copyHouseLink').onclick = async () => {
    const url = location.href;
    try {
      await navigator.clipboard.writeText(url);
      el('copyHouseLink').textContent = 'Скопировано';
      setTimeout(() => { el('copyHouseLink').textContent = 'Копировать ссылку'; }, 1500);
    } catch {
      el('copyHouseLink').textContent = 'Ссылка в адресе';
    }
  };
  window.addEventListener('hashchange', () => {
    if (!manifest) return;
    const parsed = parseHash(location.hash, manifest);
    if (!parsed) return;
    state = { ...state, houseId: parsed.houseId, goal: parsed.goal || state.goal };
    renderAll();
  });
}

function renderAll() {
  renderGoalBar();
  renderCompareSelect();
  renderFilters();
  renderHouseList();
}

async function boot() {
  wireControls();
  const resp = await fetch('data/manifest.json');
  if (!resp.ok) {
    el('errorBanner').hidden = false;
    el('errorBanner').textContent = `${REFUSAL_CODES.load_failed} (manifest HTTP ${resp.status})`;
    return;
  }
  manifest = await resp.json();
  const fromHash = parseHash(location.hash, manifest);
  const fallback = pickDefaultSelection(manifest);
  state = {
    ...state,
    compareMethod: manifest.strongestProgrammatic,
    houseId: fromHash?.houseId || fallback.houseId,
    goal: fromHash?.goal || fallback.goal,
  };
  renderSummary();
  renderAll();
}

boot();
