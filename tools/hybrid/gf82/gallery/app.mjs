import { applyPatch } from './patch.mjs';
import {
  FRAMING_MODES,
  JOB_LABELS,
  METHOD_LIST,
  NOT_CHECKED_NOTE_RU,
  REFUSAL_CODES,
  RESEARCH_NOTE_RU,
  VIEW_SIDES,
  ZOOM_STEPS,
  escapeHtml,
  formatFieldRu,
  formatRoofRu,
  validateData,
} from './schema.mjs';
import {
  buildPreviewProject,
  buildStudioHref,
  createInitialState,
  defaultCameraForJob,
  formatHash,
  formatIssuesLabels,
  parseHash,
  pickDefaultSelection,
  resolveTrialForView,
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

function fmtDelta(val, base) {
  if (!Number.isFinite(Number(val)) || !Number.isFinite(Number(base))) return '';
  const d = Number(val) - Number(base);
  const sign = d > 0 ? '+' : '';
  return `${sign}${d.toFixed(1)}`;
}

function activeHouse() {
  return data.houses.find((h) => h.id === state.houseId) || data.houses[0];
}

function activeJob(house) {
  return house?.jobs?.find((j) => j.id === state.jobId) || house?.jobs?.[0];
}

function syncHash() {
  if (!state.houseId || !state.jobId) return;
  const hash = formatHash(state.houseId, state.jobId, state.methodId);
  if (location.hash !== hash) history.replaceState(null, '', hash);
  const link = el('hashLink');
  link.href = hash;
  link.textContent = hash;
}

function syncCameraButtons() {
  for (const id of Object.keys(VIEW_SIDES)) {
    el(`side-${id}`).classList.toggle('active', id === state.side);
  }
  for (const id of Object.keys(FRAMING_MODES)) {
    el(`frame-${id}`).classList.toggle('active', id === state.framing);
  }
}

function applyJobCameraDefaults(jobId) {
  const preset = defaultCameraForJob(jobId);
  state = { ...state, framing: preset.framing, side: preset.side };
  syncCameraButtons();
  cameraCtrl.setSide(preset.side);
}

function renderSummary() {
  el('researchNote').textContent = RESEARCH_NOTE_RU;
  el('notCheckedNote').textContent = NOT_CHECKED_NOTE_RU;
  const { known, fresh } = data.summary;
  el('summaryPills').innerHTML = `
    <span class="pill">471: S ${fmtNum(known.s, 1)} · A ${fmtNum(known.a, 1)} · полных ${known.full}/${known.n}</span>
    <span class="pill pill-muted">481: S ${fmtNum(fresh.s, 1)} · A ${fmtNum(fresh.a, 1)} · полных ${fresh.full}/${fresh.n}</span>
  `;
}

function renderMethodBar() {
  const bar = el('methodBar');
  bar.replaceChildren();
  for (const m of METHOD_LIST) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `seg-btn${state.methodId === m.id ? ' active' : ''}`;
    btn.dataset.method = m.id;
    btn.textContent = m.label;
    btn.onclick = () => {
      state = { ...state, methodId: m.id, trialIdx: null };
      renderMethodBar();
      renderStage();
    };
    bar.append(btn);
  }
}

function renderHouseList() {
  const q = state.query.trim().toLowerCase();
  const filtered = data.houses.filter((h) => !q || h.id.toLowerCase().includes(q));
  el('houseCount').textContent = `Показано: ${filtered.length} из ${data.houses.length}`;
  const list = el('houseList');
  list.replaceChildren();

  for (const h of filtered) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `house-item${h.id === state.houseId ? ' active' : ''}`;
    btn.dataset.houseId = h.id;
    const avgS = h.jobs.reduce((acc, j) => {
      const idx = j.picks?.[state.methodId] ?? 0;
      const val = j.trials?.[idx]?.s;
      return acc + (Number.isFinite(Number(val)) ? Number(val) : 0);
    }, 0) / Math.max(1, h.jobs.length);
    const cls = avgS >= 99.9 ? 'badge-win' : avgS > 0 ? 'badge-warn' : 'badge-tie';
    btn.innerHTML = `<strong>${h.id}</strong><span class="badge ${cls}">S ${fmtNum(avgS, 0)}</span>`;
    btn.onclick = () => {
      state = { ...state, houseId: h.id, trialIdx: null };
      renderHouseList();
      renderStage();
    };
    list.append(btn);
  }
}

function renderJobCards(house) {
  const wrap = el('jobCards');
  wrap.replaceChildren();
  for (const job of house.jobs) {
    const idx = job.picks?.[state.methodId] ?? 0;
    const tr = job.trials?.[idx];
    const sVal = tr && tr.ok ? tr.s : null;
    const cls = sVal !== null && sVal >= 99.9 ? 'badge-win' : sVal !== null && sVal > 0 ? 'badge-warn' : 'badge-refusal';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `job-card${job.id === state.jobId ? ' active' : ''}`;
    btn.dataset.job = job.id;
    btn.innerHTML = `
      <div class="job-card-top">
        <span class="job-card-title">${escapeHtml(JOB_LABELS[job.id] || job.id)}</span>
        <span class="badge ${cls}">${tr && !tr.ok ? 'Отказ' : `S ${fmtNum(sVal, 1)}`}</span>
      </div>
      <div class="job-card-text">«${escapeHtml(job.text)}»</div>
    `;
    btn.onclick = () => {
      state = { ...state, jobId: job.id, trialIdx: null };
      applyJobCameraDefaults(job.id);
      renderStage();
    };
    wrap.append(btn);
  }
}

function formatBeltFact(facts) {
  if (!facts) return '—';
  if (facts.hasBelt === false) return 'исходного пояса не было';
  return facts.belt ? 'сохранён' : 'изменён';
}

function formatOklab(facts) {
  if (!facts) return '—';
  const raw = facts.contrast ?? facts.delta;
  if (raw === null || raw === undefined || !Number.isFinite(Number(raw))) {
    return 'без входной вставки';
  }
  return Number(raw).toFixed(3);
}

function renderScoreMetrics(container, trial, baseTrial) {
  const sSub = baseTrial ? fmtDelta(trial?.s, baseTrial.s) : 'исходник';
  const aSub = baseTrial ? fmtDelta(trial?.a, baseTrial.a) : '6 правил';
  const sig = trial?.signals;
  const facts = trial?.facts;
  const living = sig?.living ?? null;
  const garden = sig?.garden ? escapeHtml(sig.garden) : '—';
  const roof = escapeHtml(formatRoofRu(facts?.roof));
  const oklab = formatOklab(facts);
  const belt = formatBeltFact(facts);
  container.innerHTML = `
    <div class="metric"><span>Исполнение просьбы (S)</span><strong>${fmtNum(trial?.s, 1)}</strong><small>${sSub || '—'}</small></div>
    <div class="metric"><span>Диагностика (A)</span><strong>${fmtNum(trial?.a, 1)}%</strong><small>${aSub ? `${aSub} п.п.` : '—'}</small></div>
    <div class="metric"><span>Гостиная, лк</span><strong>${fmtNum(living, 1)}</strong><small>крыша ${roof}</small></div>
    <div class="metric"><span>Сад</span><strong>${garden}</strong><small>OKLab ${oklab} · пояс ${belt}</small></div>
  `;
}

function renderPartsAndRules(trial) {
  const partsBox = el('partsBox');
  if (!trial?.parts?.length) {
    partsBox.innerHTML = '<div class="rule-row">Нет расчёта (вариант отклонён до оценки).</div>';
  } else {
    partsBox.innerHTML = trial.parts.map((p) => {
      const pct = p.max > 0 ? Math.max(0, Math.min(100, (p.points / p.max) * 100)) : 0;
      return `
        <div class="part-row">
          <span>${escapeHtml(p.label)}</span>
          <div class="part-bar"><div class="part-fill" style="width:${pct.toFixed(1)}%"></div></div>
          <strong>${fmtNum(p.points, 0)}/${fmtNum(p.max, 0)}</strong>
        </div>
      `;
    }).join('');
  }

  const rulesBox = el('rulesBox');
  if (!trial?.rules?.length) {
    rulesBox.innerHTML = '<div class="rule-row">Диагностики недоступны для отказанной пробы.</div>';
  } else {
    rulesBox.innerHTML = trial.rules.map((r) => `
      <div class="rule-row">
        <span>${escapeHtml(r.label)}</span>
        <span class="badge ${r.pass ? 'badge-win' : 'badge-warn'}">${r.pass ? 'Ок' : 'Замечание'}</span>
      </div>
    `).join('');
  }
}

function renderParetoAndIssues(job, currentIdx, trial) {
  const chips = el('paretoChips');
  chips.replaceChildren();
  for (const pIdx of job.front || []) {
    const t = job.trials?.[pIdx];
    if (!t) continue;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `chip${pIdx === currentIdx ? ' active' : ''}`;
    btn.dataset.trialIdx = String(pIdx);
    btn.textContent = `#${pIdx} (S ${fmtNum(t.s, 0)}, A ${fmtNum(t.a, 0)})`;
    btn.onclick = () => {
      state = { ...state, trialIdx: pIdx };
      renderStage();
    };
    chips.append(btn);
  }

  const issuesBox = el('issuesBox');
  const issues = trial?.issues || [];
  if (!issues.length) {
    issuesBox.innerHTML = '<div class="rule-row">По этой пробе замечаний в журнале нет.</div>';
  } else {
    issuesBox.innerHTML = issues.map((iss) => `
      <div class="issue-card">
        <strong>${escapeHtml(iss.label || iss.id)} (${escapeHtml(iss.type || 'проверка')})</strong>
        <span>Почему — ${escapeHtml(iss.why || 'ограничение проверки')}</span>
        <span>Что сделать — ${escapeHtml(iss.next || 'Проверить альтернативу из меню')}</span>
      </div>
    `).join('');
  }
}

function renderTrialsTable(job, activeIdx) {
  const body = el('trialsBody');
  body.replaceChildren();
  (job.trials || []).forEach((t, idx) => {
    const tr = document.createElement('tr');
    if (idx === activeIdx) tr.className = 'is-active';
    else if (!t.ok) tr.className = 'is-refusal';
    const status = idx === 0
      ? '<span class="badge badge-tie">База</span>'
      : t.ok
        ? '<span class="badge badge-win">Допущена</span>'
        : `<span class="badge badge-refusal">Отказ (${escapeHtml(formatIssuesLabels(t))})</span>`;
    const fieldsText = escapeHtml((t.fields || []).map(formatFieldRu).join(', ') || '—');
    tr.innerHTML = `
      <td>#${idx}</td>
      <td>${escapeHtml(t.label)}</td>
      <td>${status}</td>
      <td>${fmtNum(t.s, 1)}</td>
      <td>${fmtNum(t.a, 1)}</td>
      <td>${fieldsText}</td>
    `;
    tr.onclick = () => {
      state = { ...state, trialIdx: idx };
      renderStage();
    };
    body.append(tr);
  });
}

function renderStage() {
  const house = activeHouse();
  const job = activeJob(house);
  if (!house || !job) return;
  state = { ...state, jobId: job.id };
  syncHash();
  renderJobCards(house);

  const methodPickIdx = job.picks?.[state.methodId] ?? 0;
  const chosenIdx = state.trialIdx !== null ? state.trialIdx : methodPickIdx;
  const resolved = resolveTrialForView(job, chosenIdx);
  const baseTrial = job.trials?.[0] || null;
  const afterProject = resolved.patch ? applyPatch(house.project, resolved.patch) : house.project;

  el('afterTitle').textContent = `#${resolved.trialIdx} · ${resolved.trial?.label || 'Вариант'}`;
  const afterBadge = el('afterBadge');
  const notice = el('statusNotice');
  const afterCard = el('card-after');

  if (resolved.isRefusal) {
    afterBadge.className = 'badge badge-refusal';
    afterBadge.textContent = 'Отказ · откат к базе';
    afterCard.className = 'vp-card is-refusal';
    notice.hidden = false;
    notice.className = 'status-notice is-refusal';
    notice.textContent = `Отказ проверки (${formatIssuesLabels(resolved.trial)}). На 3D-сцене справа показан исходный дом.`;
  } else if (resolved.displayTrialIdx === 0) {
    const directFailed = state.methodId === 'direct' && job.trials?.[1] && !job.trials[1].ok;
    afterBadge.className = 'badge badge-tie';
    afterBadge.textContent = 'Оставлен исходник';
    afterCard.className = 'vp-card';
    notice.hidden = false;
    notice.className = 'status-notice';
    notice.textContent = directFailed
      ? `Прямая попытка 1 отклонена (${formatIssuesLabels(job.trials[1])}), поэтому оставлен исходный проект.`
      : 'Выбран исходный проект без изменений.';
  } else {
    afterBadge.className = 'badge badge-win';
    afterBadge.textContent = 'Допущена';
    afterCard.className = 'vp-card is-ok';
    notice.hidden = true;
  }

  renderScoreMetrics(el('beforeMetrics'), baseTrial, null);
  renderScoreMetrics(el('afterMetrics'), resolved.trial, baseTrial);
  el('beforeStudio').href = buildStudioHref(house.project);
  el('afterStudio').href = buildStudioHref(afterProject);

  const beforePreview = buildPreviewProject(house.project, state.framing, state.zoomScale);
  const afterPreview = buildPreviewProject(afterProject, state.framing, state.zoomScale);
  const beforeKey = `${house.id}:base:${state.framing}:${state.zoomScale}`;
  const afterKey = resolved.patch
    ? `${house.id}:${job.id}:t${resolved.displayTrialIdx}:${state.framing}:${state.zoomScale}`
    : beforeKey;

  cameraCtrl.mountSlot('before', el('card-before').querySelector('.vp-stage'), beforeKey, beforePreview);
  cameraCtrl.mountSlot('after', el('card-after').querySelector('.vp-stage'), afterKey, afterPreview);

  renderPartsAndRules(resolved.trial);
  renderParetoAndIssues(job, chosenIdx, resolved.trial);
  renderTrialsTable(job, chosenIdx);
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
    state = { ...state, ...parsed, trialIdx: null };
    applyJobCameraDefaults(state.jobId);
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
    applyJobCameraDefaults(state.jobId);
    renderSummary();
    renderMethodBar();
    renderHouseList();
    renderStage();
  } catch (err) {
    el('errorBanner').hidden = false;
    el('errorBanner').textContent = `${REFUSAL_CODES.load_failed} (${err.message})`;
  }
}

boot();
