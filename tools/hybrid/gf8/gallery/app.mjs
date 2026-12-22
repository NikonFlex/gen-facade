import { applyPatch } from './patch.mjs';
import {
  FRAMING_MODES,
  REFUSAL_CODES,
  VIEW_SIDES,
  ZOOM_STEPS,
  formatFamilyRu,
  formatReasonRu,
  isSameOptionReason,
} from './schema.mjs';
import {
  buildPreviewProject,
  buildStudioHref,
  createInitialState,
  formatHash,
  parseHash,
  pickDefaultSelection,
  pickHouseForAction,
} from './state.mjs';
import { createSyncCameraController } from './viewport.mjs';

const el = (id) => document.getElementById(id);
let data = null;
let state = createInitialState();
const cameraCtrl = createSyncCameraController();

function fmtNum(val, digits = 1) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return '—';
  return Number(val).toFixed(digits);
}

function fmtDelta(val, base, digits = 1) {
  if (!Number.isFinite(Number(val)) || !Number.isFinite(Number(base))) return '';
  const d = Number(val) - Number(base);
  const sign = d > 0 ? '+' : '';
  return `${sign}${d.toFixed(digits)}`;
}

function readDetailsCount(signals) {
  if (!signals) return null;
  if (Number.isFinite(Number(signals.details))) return Number(signals.details);
  if (Number.isFinite(Number(signals.appliedCount))) return Number(signals.appliedCount);
  if (Array.isArray(signals.applied)) return signals.applied.length;
  return null;
}

function readLight(signals) {
  if (!signals) return null;
  return signals.living ?? signals.light ?? null;
}

function readRays(signals) {
  if (!signals) return null;
  return signals.privateRays ?? signals.rays ?? null;
}

function readGarden(signals) {
  if (!signals) return null;
  const val = signals.garden ?? signals.gardenName ?? null;
  return val === null || val === undefined || val === '' ? null : String(val);
}

function activeHouse() {
  return data.houses.find((h) => h.id === state.houseId) || data.houses[0];
}

function activeAction() {
  return data.actions.find((a) => a.id === state.actionId) || data.actions[0];
}

function renderStats() {
  const s = data.summary;
  el('heroStats').innerHTML = `
    <span class="pill">Вариантов: ${s.actionsCount}</span>
    <span class="pill pill-muted">Семейств: ${s.familiesCount}</span>
    <span class="pill">Меняют ≥1 дом: ${s.workingActionsCount}</span>
    <span class="pill pill-muted">Охват ≥24: ${s.actionsCoverageGe24}</span>
  `;
}

function renderFamilySelect() {
  const sel = el('familySelect');
  sel.replaceChildren(new Option('Все семейства', 'all'));
  for (const fam of data.families) {
    sel.add(new Option(formatFamilyRu(fam), fam));
  }
  sel.value = state.family;
}

function renderHouseSelect() {
  const sel = el('houseSelect');
  sel.replaceChildren();
  for (const h of data.houses) {
    sel.add(new Option(h.title || h.id, h.id));
  }
  sel.value = state.houseId;
}

function renderActionList() {
  const q = state.query.trim().toLowerCase();
  const filtered = data.actions.filter((a) => {
    if (state.family !== 'all' && a.family !== state.family) return false;
    if (!q) return true;
    return `${a.label} ${formatFamilyRu(a.family)} ${a.family}`.toLowerCase().includes(q);
  });
  el('actionCount').textContent = `Показано: ${filtered.length} из ${data.actions.length}`;
  const list = el('actionList');
  list.replaceChildren();

  for (const a of filtered) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `action-item${a.id === state.actionId ? ' active' : ''}`;
    btn.dataset.actionId = a.id;
    const cls = a.coverage >= 24 ? 'badge-win' : a.coverage >= 1 ? 'badge-warn' : 'badge-refusal';
    btn.innerHTML = `
      <div class="action-top"><strong>${a.label}</strong><span class="badge ${cls}">${a.coverage}/${data.summary.housesCount}</span></div>
      <div class="action-sub">${formatFamilyRu(a.family)}</div>
    `;
    btn.onclick = () => selectAction(a.id);
    list.append(btn);
  }
}

function renderMetrics(container, signals, baseSignals) {
  const light = readLight(signals);
  const rays = readRays(signals);
  const details = readDetailsCount(signals);
  const garden = readGarden(signals);
  const bLight = baseSignals ? readLight(baseSignals) : null;
  const bRays = baseSignals ? readRays(baseSignals) : null;
  const bDetails = baseSignals ? readDetailsCount(baseSignals) : null;
  const bGarden = baseSignals ? readGarden(baseSignals) : null;

  const gardenText = garden || '—';
  const gardenSub = baseSignals ? (garden === bGarden ? 'без смены' : 'обновлён') : 'название';
  container.innerHTML = `
    <div class="metric"><span>Гостиная, лк</span><strong>${fmtNum(light, 1)}</strong><small>${baseSignals ? fmtDelta(light, bLight, 1) : 'база'}</small></div>
    <div class="metric"><span>Лучи к спальням</span><strong>${fmtNum(rays, 0)}</strong><small>${baseSignals ? fmtDelta(rays, bRays, 0) : 'база'}</small></div>
    <div class="metric"><span>Детали</span><strong>${fmtNum(details, 0)}</strong><small>${baseSignals ? fmtDelta(details, bDetails, 0) : 'применено кодов'}</small></div>
    <div class="metric"><span>Стиль сада</span><strong class="metric-text">${gardenText}</strong><small>${gardenSub}</small></div>
  `;
}

function syncHash() {
  if (!state.houseId || !state.actionId) return;
  const hash = formatHash(state.houseId, state.actionId);
  if (location.hash !== hash) history.replaceState(null, '', hash);
  const link = el('hashLink');
  link.href = hash;
  link.textContent = hash;
}

function renderStage() {
  const house = activeHouse();
  const action = activeAction();
  if (!house || !action) return;
  syncHash();
  el('houseSelect').value = house.id;

  const entry = house.entries?.[action.id] || { ok: false, changed: false, reason: 'inapplicable' };
  const changed = Boolean(entry.ok && entry.changed && entry.patch);
  const afterProject = changed ? applyPatch(house.base.project, entry.patch) : house.base.project;
  const afterSignals = changed ? (entry.signals || house.base.signals) : house.base.signals;

  el('actionTitle').textContent = action.label;
  el('actionMeta').textContent = `Семейство: ${formatFamilyRu(action.family)} · охват: ${action.coverage} из ${data.summary.housesCount} домов · дом: ${house.title}`;

  const badge = el('entryBadge');
  const afterBadge = el('afterBadge');
  const notice = el('statusNotice');
  const afterCard = el('card-after');

  if (changed) {
    badge.className = 'badge badge-win';
    badge.textContent = 'Изменило проект';
    afterBadge.className = 'badge badge-win';
    afterBadge.textContent = 'Применено';
    afterCard.className = 'vp-card is-changed';
    notice.hidden = true;
  } else if (isSameOptionReason(entry.reason)) {
    const rText = formatReasonRu(entry.reason);
    badge.className = 'badge badge-tie';
    badge.textContent = 'Уже задано';
    afterBadge.className = 'badge badge-tie';
    afterBadge.textContent = 'Совпадает с исходником';
    afterCard.className = 'vp-card';
    notice.hidden = false;
    notice.className = 'status-notice';
    notice.textContent = `На ${house.id}: ${rText}.`;
  } else if (!entry.ok) {
    const rText = formatReasonRu(entry.reason);
    badge.className = 'badge badge-refusal';
    badge.textContent = 'Отказ';
    afterBadge.className = 'badge badge-refusal';
    afterBadge.textContent = 'Исходник сохранён';
    afterCard.className = 'vp-card is-refusal';
    notice.hidden = false;
    notice.className = 'status-notice is-refusal';
    notice.textContent = `Отказ на ${house.id}: ${rText}. Справа показан исходный проект.`;
  } else {
    const rText = formatReasonRu(entry.reason || 'no-effect');
    badge.className = 'badge badge-warn';
    badge.textContent = 'Без эффекта';
    afterBadge.className = 'badge badge-warn';
    afterBadge.textContent = 'Без изменений';
    afterCard.className = 'vp-card';
    notice.hidden = false;
    notice.className = 'status-notice';
    notice.textContent = `Без эффекта на ${house.id}: ${rText}. Справа показан исходный проект.`;
  }

  renderMetrics(el('beforeMetrics'), house.base.signals, null);
  renderMetrics(el('afterMetrics'), afterSignals, house.base.signals);
  el('beforeStudio').href = buildStudioHref(house.base.project);
  el('afterStudio').href = buildStudioHref(afterProject);

  const beforePreview = buildPreviewProject(house.base.project, state.framing, state.zoomScale);
  const afterPreview = buildPreviewProject(afterProject, state.framing, state.zoomScale);
  const beforeKey = `${house.id}:base:${state.framing}:${state.zoomScale}`;
  const afterKey = changed
    ? `${house.id}:${action.id}:${state.framing}:${state.zoomScale}`
    : beforeKey;

  cameraCtrl.mountSlot('before', el('card-before').querySelector('.vp-stage'), beforeKey, beforePreview);
  cameraCtrl.mountSlot('after', el('card-after').querySelector('.vp-stage'), afterKey, afterPreview);
}

function selectAction(actionId) {
  const houseId = pickHouseForAction(data, actionId, state.houseId);
  state = { ...state, actionId, houseId };
  renderActionList();
  renderStage();
}

function stepHouse(delta) {
  const idx = data.houses.findIndex((h) => h.id === state.houseId);
  if (idx < 0) return;
  const next = data.houses[(idx + delta + data.houses.length) % data.houses.length];
  state = { ...state, houseId: next.id };
  renderStage();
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
    renderActionList();
  };
  el('familySelect').onchange = (e) => {
    state = { ...state, family: e.target.value };
    renderActionList();
  };
  el('houseSelect').onchange = (e) => {
    state = { ...state, houseId: e.target.value };
    renderStage();
  };
  el('prevHouse').onclick = () => stepHouse(-1);
  el('nextHouse').onclick = () => stepHouse(1);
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
    renderStage();
  };
  for (const frameId of Object.keys(FRAMING_MODES)) {
    el(`frame-${frameId}`).onclick = () => {
      state = { ...state, framing: frameId };
      for (const id of Object.keys(FRAMING_MODES)) el(`frame-${id}`).classList.toggle('active', id === frameId);
      renderStage();
    };
  }
  el('zoomOut').onclick = () => stepZoom(-1);
  el('zoomIn').onclick = () => stepZoom(1);
  window.addEventListener('hashchange', () => {
    if (!data) return;
    const parsed = parseHash(location.hash, data);
    if (!parsed) return;
    state = { ...state, ...parsed };
    renderActionList();
    renderStage();
  });
}

async function boot() {
  wireControls();
  try {
    const resp = await fetch('data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    data = await resp.json();
    const parsed = parseHash(location.hash, data);
    const def = pickDefaultSelection(data);
    state = { ...state, ...(parsed || def) };
    renderStats();
    renderFamilySelect();
    renderHouseSelect();
    renderActionList();
    renderStage();
  } catch (err) {
    el('errorBanner').hidden = false;
    el('errorBanner').textContent = `${REFUSAL_CODES.load_failed} (${err.message})`;
  }
}

boot();
