(function () {
  'use strict';

  const LOAD_STATE = Object.freeze({ IDLE: 'idle', LOADING: 'loading', READY: 'ready', ERROR: 'error' });
  const TRANSITIONS = Object.freeze({
    [LOAD_STATE.IDLE]: [LOAD_STATE.LOADING, LOAD_STATE.READY, LOAD_STATE.ERROR],
    [LOAD_STATE.LOADING]: [LOAD_STATE.READY, LOAD_STATE.ERROR],
    [LOAD_STATE.READY]: [LOAD_STATE.LOADING, LOAD_STATE.READY, LOAD_STATE.ERROR],
    [LOAD_STATE.ERROR]: [LOAD_STATE.LOADING, LOAD_STATE.READY],
  });
  const REFUSAL_TEXT = Object.freeze({
    NO_INDEX: 'Не загружен файл индекса gallery-index.js.',
    SCRIPT_LOAD_FAILED: 'Не удалось загрузить данные дома.',
    NO_HOUSE_DATA: 'В файле данных дома отсутствует структура v0.3.',
  });
  const VS_LABELS = Object.freeze({ win: 'Победа', loss: 'Ниже', tie: 'Равенство' });
  const NICHE_STATE_LABELS = Object.freeze({
    portfolio: 'портфель',
    eligible: 'допущена',
    valid: 'валидна',
    failed: 'отказ',
    empty: 'пусто',
  });
  const ORIENT_LABELS = Object.freeze({ street: 'улица', garden: 'сад', side: 'бок' });
  const ROOM_TYPE_LABELS = Object.freeze({
    living: 'Гостиная', kitchen: 'Кухня', bedroom: 'Спальня', bath: 'Санузел', storage: 'Подсобное / коридор',
  });

  const INDEX = globalThis.GF861_V3_INDEX;
  const LABELS = (INDEX && INDEX.labels) || {};
  const BRIEFS = (INDEX && Array.isArray(INDEX.briefs) && INDEX.briefs) || [];
  const METHODS = (INDEX && Array.isArray(INDEX.methods) && INDEX.methods) || [];
  const SUMMARY = (INDEX && INDEX.computedSummary) || { methods: {}, ablationDeltas: {} };

  const houseCache = new Map();
  const pendingLoads = new Map();

  const state = {
    loadState: LOAD_STATE.IDLE,
    briefId: BRIEFS[0] ? BRIEFS[0].id : 'light',
    methodId: 'full',
    compareLeft: 'a',
    compareRight: 'full',
    compareLeftSlot: null,
    compareRightSlot: null,
    viewMode: 'portfolio',
    subset: (INDEX && INDEX.zeroPortfolios) ? 'valid' : 'portfolio',
    wallView: '0',
    filter: 'all',
    search: '',
    houseId: (INDEX && (INDEX.defaultHouseId || (INDEX.houses && INDEX.houses[0] && INDEX.houses[0].id))) || null,
    filteredIds: [],
  };

  const params = new URLSearchParams(location.search);
  const initialKeys = [
    ['house','houseId', INDEX.houses.map(h=>h.id)],
    ['brief','briefId', BRIEFS.map(b=>b.id)],
    ['view','viewMode', ['portfolio','ablation','compare','rounds','graph']],
    ['method','methodId', METHODS.map(m=>m.id)],
    ['subset','subset',['valid','all','portfolio','front']],
  ];
  for (const [k, field, choices] of initialKeys) if(choices.includes(params.get(k))) state[field]=params.get(k);

  function el(id) { return document.getElementById(id); }
  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function setLoadState(nextState, errorCode) {
    if (!(TRANSITIONS[state.loadState] || []).includes(nextState)) return;
    state.loadState = nextState;
    if (el('workspace')) el('workspace').dataset.loadState = nextState;
    if (el('loading-overlay')) el('loading-overlay').hidden = nextState !== LOAD_STATE.LOADING;
    const errorBox = el('error-box');
    if (errorBox) {
      if (nextState === LOAD_STATE.ERROR && errorCode) {
        el('error-text').textContent = REFUSAL_TEXT[errorCode] || errorCode;
        errorBox.hidden = false;
      } else errorBox.hidden = true;
    }
  }

  globalThis.GF861_V3_RECEIVE_HOUSE = function receiveHouse(id, payload) {
    houseCache.set(id, payload);
    const waiter = pendingLoads.get(id);
    if (waiter) { pendingLoads.delete(id); waiter.resolve(payload); }
  };

  function loadHouseData(entry) {
    if (houseCache.has(entry.id)) return Promise.resolve(houseCache.get(entry.id));
    if (pendingLoads.has(entry.id)) return pendingLoads.get(entry.id).promise;
    let resolveFn; let rejectFn;
    const promise = new Promise((resolve, reject) => { resolveFn = resolve; rejectFn = reject; });
    pendingLoads.set(entry.id, { promise, resolve: resolveFn, reject: rejectFn });
    const script = document.createElement('script');
    script.src = entry.dataFile;
    script.dataset.houseScript = entry.id;
    script.async = true;
    script.addEventListener('error', () => {
      if (pendingLoads.has(entry.id)) { pendingLoads.delete(entry.id); rejectFn(new Error('SCRIPT_LOAD_FAILED')); }
    });
    script.addEventListener('load', () => {
      if (!houseCache.has(entry.id) && pendingLoads.has(entry.id)) { pendingLoads.delete(entry.id); rejectFn(new Error('NO_HOUSE_DATA')); }
    });
    document.head.appendChild(script);
    return promise;
  }

  const studioHref = (project) => 'studio/index.html#gf25=' + encodeURIComponent(JSON.stringify(project));
  const briefLabel = (id) => ((LABELS.briefs || []).find((b) => b.id === id) || {}).label || id;
  const checkLabel = (k) => (LABELS.checks && LABELS.checks[k]) || k;
  const gateLabel = (k) => (LABELS.gates && LABELS.gates[k]) || k;
  const materialText = (c) => (c && LABELS.materials && LABELS.materials[c]) || c || '—';
  const orientText = (o) => ORIENT_LABELS[o] || o || '—';
  const roomTypeText = (t) => ROOM_TYPE_LABELS[t] || t || '—';
  const statusLabel = (s) => (LABELS.statuses && LABELS.statuses[s]) || s || '—';
  const statusPillClass = (s) => s === 'portfolio' ? 'pill pill-ok' : s === 'single' ? 'pill pill-accent' : s === 'valid_only' ? 'pill pill-warn' : s === 'all_failed' ? 'pill pill-bad' : 'pill';
  const vsPillClass = (v) => v === 'win' ? 'pill pill-ok' : v === 'loss' ? 'pill pill-bad' : 'pill';

  function styleText(style) {
    if (!style || typeof style !== 'object') return 'Штатный стиль';
    const base = (LABELS.styles && LABELS.styles[String(style.id)]) || ('Стиль #' + style.id);
    return style.variant ? base + ' · ' + style.variant : base + ' (#' + style.id + ')';
  }
  function roofText(roof) {
    if (!roof || typeof roof !== 'object') return '—';
    const t = (LABELS.roofs && LABELS.roofs[roof.type]) || roof.type || '—';
    const f = roof.form ? ((LABELS.roofForms && LABELS.roofForms[roof.form]) || roof.form) : '';
    return f ? t + ' (' + f + ')' : t;
  }
  function decorText(code) {
    const info = LABELS.decor && LABELS.decor[String(code)];
    return info ? '#' + code + ' ' + info.label : '#' + code;
  }
  function fmtNum(v, s) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
    const n = Number(v);
    const txt = Number.isInteger(n) ? String(n) : n.toFixed(1);
    return s ? txt + ' ' + s : txt;
  }
  function fmtPct(v) {
    return (v === null || v === undefined || Number.isNaN(Number(v))) ? '—' : (Number(v) * 100).toLocaleString('ru-RU', {maximumFractionDigits: 1}) + '%';
  }
  function fmtSignedPct(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
    const p = Math.round(Number(v) * 100);
    return (p > 0 ? '+' : '') + p + '%';
  }
  function fmtDelta(v, s, invertGood) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return null;
    const n = Number(v);
    const good = invertGood ? n < 0 : n > 0;
    const bad = invertGood ? n > 0 : n < 0;
    return make('span', good ? 'pill pill-ok' : bad ? 'pill pill-bad' : 'pill', (n > 0 ? '+' : '') + fmtNum(n, s));
  }
  function formatJson(v) {
    if (typeof v === 'string') return v;
    try { return JSON.stringify(v, null, 2); } catch { return String(v); }
  }
  function findHouseIndex(id) { return INDEX.houses.find((h) => h.id === id) || null; }

  function renderKpis() {
    const m = (SUMMARY.methods && SUMMARY.methods[state.methodId]) || {};
    const experiment=INDEX.experiment;
    const validDiversity=experiment?.estimates[state.methodId]?.diversity?.[0];
    const totals=experiment?.totals[state.methodId];
    el('kpi-valid').textContent = fmtPct(m.validRate) + ' / ' + fmtPct(m.eligibleRate);
    el('kpi-valid-sub').textContent = state.methodId.toUpperCase() + ' · ' + m.validTrials + ' из ' + m.totalTrials + ' собраны';
    el('kpi-brief').textContent = fmtPct(m.avgBriefScore);
    el('kpi-brief-sub').textContent = m.fullTasks + ' из ' + m.tasks + ' заданий решены полностью';
    el('kpi-diversity').textContent = fmtPct(m.portfolioGe2Rate) + ' · ' + fmtNum(validDiversity);
    el('kpi-diversity-sub').textContent = m.portfolioGe2Count + ' из ' + m.tasks + ' с двумя вариантами или больше';
    el('kpi-cost').textContent = fmtNum(m.avgCostToFull, 'поп.');
    el('kpi-cost-sub').textContent = totals ? 'Модели и Студия · '+fmtNum(totals.total/m.tasks/1000)+' с на запрос' : 'При неудаче считаем 10';
    el('zero-portfolio-banner').hidden = !INDEX.zeroPortfolios;
    const stats = INDEX.svgStats || {};
    el('foot-stats').textContent = 'Листов SVG: ' + (stats.uniqueSheets ?? 0) + ' · кэш: ' + (stats.cacheHits ?? 0);
    if ((INDEX.hashWarningsCount || 0) > 0) {
      el('hash-warning-banner').hidden = false;
      el('hash-warning-text').textContent = 'Расхождения хэша SVG: ' + INDEX.hashWarningsCount;
    }
  }

  function fmtCi(arr, isCount) {
    if (!Array.isArray(arr) || arr.length < 3) return '—';
    const [mid, lo, hi] = arr;
    if (isCount) return Number(mid).toFixed(1) + ' [' + Number(lo).toFixed(1) + '–' + Number(hi).toFixed(1) + ']';
    return fmtPct(mid) + ' [' + Math.round(lo * 100) + '–' + Math.round(hi * 100) + '%]';
  }

  function renderV2ComparisonTable() {
    const card = el('v2-comparison-card');
    const body = el('v2-comparison-body');
    const cmp = INDEX.v2Comparison;
    if (!cmp || !cmp.data || !cmp.data.estimates) { card.hidden = true; return; }
    card.hidden = false;
    const est = INDEX.experiment?.estimates || cmp.data.estimates;
    const rowLabels = {
      a:'A · прямой', b:'B · ранжирование', c:'C · правки', full:'Full · все модели', oracle:'Oracle · разметка',
      b0: 'B0 (штатный)',
      random: 'B_rand (случайный)',
      once: '1 проход (Teacher)',
      agent: 'Агент (Teacher)',
      'agent-b0': 'Δ Агент − B0',
      'agent-random': 'Δ Агент − B_rand',
      'agent-once': 'Δ Агент − 1 проход',
    };
    const cols = [
      ['Метод', null, false],
      ['Успех на доме', 'joint', false],
      ['Валидность', 'valid', false],
      ['Бриф', 'brief', false],
      ['Решено', 'full', false],
      ['Пара ≥2', 'pair', false],
      ['Тройка', 'triple', false],
      ['1-е реш.', 'first', true],
      ['Стиль', 'jointStyle', false],
      ['Свет и приватность', 'jointLight', false],
      ['Разнообразие', 'diversity', true],
      ['Время, с', 'seconds', true],
    ];
    const tbl = make('table', 'mini-table');
    const thead = make('thead'); const hr = make('tr');
    for (const [label] of cols) hr.appendChild(make('th', '', label));
    thead.appendChild(hr); tbl.appendChild(thead);
    const tbody = make('tbody');
    for (const key of ['b0', 'random', 'once', 'agent','a','b','c','full','oracle']) {
      if (!est[key]) continue;
      const tr = make('tr', key === 'full' ? 'is-active' : '');
      tr.appendChild(make('td', '', rowLabels[key] || key));
      for (const [, field, isCount] of cols.slice(1)) {
        const times=INDEX.experiment?.totals[key];
        const text=field==='seconds' ? (times ? fmtNum(times.total/48000) : '—') : fmtCi(est[key][field],isCount);
        tr.appendChild(make('td','',text));
      }
      tbody.appendChild(tr);
    }
    tbl.appendChild(tbody);
    body.replaceChildren(tbl);
  }

  function matchesFilter(house) {
    const needle = state.search.trim().toLowerCase();
    if (needle && !house.id.toLowerCase().includes(needle)) return false;
    const task = (house.tasks && house.tasks[state.briefId]) || {};
    const full = task.full;
    if (state.filter === 'all') return true;
    if (state.filter === 'beats_a') return Boolean(full && full.vsA === 'win');
    if (state.filter === 'portfolio') return Boolean(full && full.status === 'portfolio');
    if (state.filter === 'single') return Boolean(full && full.status === 'single');
    if (state.filter === 'valid_only') return Object.values(task).some((t) => t && t.status === 'valid_only');
    if (state.filter === 'all_failed') return Object.values(task).some((t) => t && t.status === 'all_failed');
    if (state.filter === 'has_json_error') return Object.values(task).some((t) => t && (t.invalidJsonCount || 0) > 0);
    return true;
  }

  function refreshFilteredHouses() {
    const matched = INDEX.houses.filter(matchesFilter);
    state.filteredIds = matched.map((h) => h.id);
    if (!state.filteredIds.includes(state.houseId)) {
      state.houseId = (state.filter === 'all' && !state.search.trim() && INDEX.defaultHouseId && state.filteredIds.includes(INDEX.defaultHouseId))
        ? INDEX.defaultHouseId
        : (state.filteredIds[0] || null);
    }
    const sel = el('house-select'); sel.replaceChildren();
    for (const h of matched) {
      const opt = make('option', '', h.id + ' · ' + ((LABELS.outlines && LABELS.outlines[h.outline]) || h.outline));
      opt.value = h.id; opt.selected = h.id === state.houseId; sel.appendChild(opt);
    }
    const idx = state.filteredIds.indexOf(state.houseId);
    el('house-counter').textContent = matched.length ? (idx + 1) + ' / ' + matched.length : '0 / 0';
    el('prev-house').disabled = idx <= 0;
    el('next-house').disabled = idx < 0 || idx >= matched.length - 1;
    el('empty-filter-box').hidden = matched.length > 0;
  }

  function renderStaticSwitchers() {
    const briefTabs = el('brief-tabs'); briefTabs.replaceChildren();
    for (const b of BRIEFS) {
      const btn = make('button', 'seg-btn', briefLabel(b.id));
      btn.type = 'button'; btn.dataset.briefBtn = b.id; btn.setAttribute('aria-pressed', String(state.briefId === b.id));
      btn.addEventListener('click', () => { state.briefId = b.id; state.compareLeftSlot = null; state.compareRightSlot = null; syncBriefUi(); selectAndRenderHouse(); });
      briefTabs.appendChild(btn);
    }
    const methodTabs = el('method-tabs'); methodTabs.replaceChildren();
    for (const m of METHODS) {
      const btn = make('button', 'seg-btn', m.short || m.label);
      btn.type = 'button'; btn.dataset.methodBtn = m.id; btn.title = m.desc || m.label; btn.setAttribute('aria-pressed', String(state.methodId === m.id));
      btn.addEventListener('click', () => { state.methodId = m.id; syncMethodUi(); renderKpis(); if (houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId)); });
      methodTabs.appendChild(btn);
    }
    for (const id of ['compare-left-method', 'compare-right-method']) {
      const sel = el(id); sel.replaceChildren();
      for (const m of METHODS) { const opt = make('option', '', m.label); opt.value = m.id; sel.appendChild(opt); }
    }
    el('compare-left-method').value = state.compareLeft;
    el('compare-right-method').value = state.compareRight;
  }

  function syncBriefUi() {
    for (const btn of document.querySelectorAll('[data-brief-btn]')) btn.setAttribute('aria-pressed', String(btn.dataset.briefBtn === state.briefId));
    const brief = BRIEFS.find((b) => b.id === state.briefId);
    el('brief-description').textContent = brief ? 'Бриф «' + briefLabel(brief.id) + '»: ' + brief.text : '';
  }
  function syncMethodUi() {
    for (const btn of document.querySelectorAll('[data-method-btn]')) btn.setAttribute('aria-pressed', String(btn.dataset.methodBtn === state.methodId));
  }
  function syncViewModeUi() {
    for (const btn of document.querySelectorAll('[data-view-mode]')) btn.setAttribute('aria-pressed', String(btn.dataset.viewMode === state.viewMode));
    el('portfolio-view').hidden = state.viewMode !== 'portfolio';
    el('ablation-view').hidden = state.viewMode !== 'ablation';
    el('rounds-view').hidden = state.viewMode !== 'rounds';
    el('compare-view').hidden = state.viewMode !== 'compare';
    el('graph-view').hidden = state.viewMode !== 'graph';
    el('method-bar-wrap').hidden = state.viewMode === 'compare' || state.viewMode === 'graph' || state.viewMode === 'ablation';
  }

  function openModal(src, title) {
    if (!src) return;
    el('modal-title').textContent = title || 'Чертёж'; el('modal-img').src = src;
    if (typeof el('svg-modal').showModal === 'function') el('svg-modal').showModal();
  }
  function svgForWall(svgViews, wallView) {
    if (!svgViews) return null;
    if (wallView === 'sheet') return svgViews.sheet;
    const idx = Number(wallView);
    return (Number.isInteger(idx) && svgViews.walls && svgViews.walls[idx]) || svgViews.sheet;
  }
  function renderWallButtons(wallCount) {
    for (const box of [el('wall-tabs'), el('plan-wall-links')]) {
      box.replaceChildren();
      if (box.id === 'wall-tabs') {
        const sb = make('button', 'wall-btn', 'Лист целиком'); sb.type = 'button'; sb.dataset.wallBtn = 'sheet';
        sb.setAttribute('aria-pressed', String(state.wallView === 'sheet'));
        sb.addEventListener('click', () => { state.wallView = 'sheet'; if (houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId)); });
        box.appendChild(sb);
      }
      for (let i = 0; i < wallCount; i += 1) {
        const b = make('button', 'wall-btn', 'Стена ' + (i + 1)); b.type = 'button'; b.dataset.wallBtn = String(i);
        b.setAttribute('aria-pressed', String(state.wallView === String(i)));
        b.addEventListener('click', () => { state.wallView = String(i); if (houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId)); });
        box.appendChild(b);
      }
    }
  }

  function buildSpecList(trial) {
    const dl = make('dl', 'spec-dl'); const prog = trial.program || {};
    const add = (k, v) => { dl.appendChild(make('dt', '', k)); dl.appendChild(make('dd', '', v)); };
    add('Стиль', styleText(prog.style)); add('Кровля', roofText(prog.roof));
    add('Отделка', (LABELS.finishes && LABELS.finishes[prog.finish]) || prog.finish || '—');
    add('Материалы', materialText(prog.material) + (prog.secondary ? ' + ' + materialText(prog.secondary) : ''));
    add('Композиция', (LABELS.compositions && LABELS.compositions[prog.composition]) || prog.composition || '—');
    add('Ритм', (LABELS.rhythms && LABELS.rhythms[prog.rhythm]) || prog.rhythm || '—');
    if (trial.result && trial.result.ok) {
      const applied = trial.result.applied || [];
      add('Декор применён', applied.length ? applied.map(decorText).join(', ') : 'нет');
      add('Вызовов движка', String(trial.result.calls ?? 0));
    }
    return dl;
  }
  function renderChecks(trial) {
    const row = make('div', 'checks-row');
    for (const [k, v] of Object.entries(trial.checks || {})) row.appendChild(make('span', v ? 'chk-badge chk-ok' : 'chk-badge chk-bad', (v ? '✓ ' : '✗ ') + checkLabel(k)));
    for (const [k, v] of Object.entries(trial.gates || {})) if (v === false) row.appendChild(make('span', 'chk-badge chk-bad', '✗ допуск: ' + gateLabel(k)));
    return row;
  }
  function renderDiagnostics(trial) {
    const box = make('div', 'diag-box'); box.dataset.failureDiag = 'true';
    box.appendChild(make('div', 'diag-item', 'Причина: ' + ((trial.result && trial.result.reason) || 'Сборка отклонена')));
    for (const d of (trial.result && trial.result.diagnostics) || []) box.appendChild(make('div', 'diag-item', '[' + (d.code || 'ERROR') + '] ' + (d.direction || 'Без указания')));
    return box;
  }
  function buildPatchPillRow(effect) {
    const row = make('div', 'delta-strip'); if (!effect) return row;
    row.appendChild(make('span', 'pill', 'patch #' + effect.baseSlot));
    const ds = effect.deltaScore !== null ? fmtDelta(Math.round(effect.deltaScore * 100), '%', false) : null;
    const dl = fmtDelta(effect.deltaLight, 'лк', false); const dp = fmtDelta(effect.deltaPrivacy, 'т.', true);
    if (ds) row.appendChild(ds); if (dl) row.appendChild(dl); if (dp) row.appendChild(dp);
    return row;
  }

  function buildConceptCard(trial, task, rankIndex) {
    const ok = Boolean(trial.result && trial.result.ok);
    const inPortfolio = (task.portfolio || []).includes(trial.slot);
    const isRec = task.portfolio && task.portfolio[0] === trial.slot;
    const card = make('article', 'concept-card' + (isRec ? ' is-recommended' : '') + (ok ? '' : ' is-failed'));
    card.dataset.conceptCard = String(trial.slot);

    const head = make('div', 'concept-head');
    const titleWrap = make('div');
    titleWrap.appendChild(make('div', 'concept-title', 'Слот #' + trial.slot + (isRec ? ' · Рекомендация' : '')));
    titleWrap.appendChild(make('div', 'concept-sub', styleText(trial.program && trial.program.style)));
    head.appendChild(titleWrap);
    const badges = make('div', 'badges');
    if (trial.niche !== null && trial.niche !== undefined) badges.appendChild(make('span', 'pill pill-accent', 'Ниша ' + trial.niche));
    if (trial.round) badges.appendChild(make('span', 'pill', 'Р' + trial.round));
    if (rankIndex === 0 && isRec) badges.appendChild(make('span', 'pill pill-ok', 'Топ-1'));
    else if (inPortfolio) badges.appendChild(make('span', 'pill pill-ok', (task.portfolio || []).length === 1 ? 'Один вариант' : 'Портфель'));
    if (trial.invalidJson) badges.appendChild(make('span', 'pill pill-bad', 'JSON≠'));
    badges.appendChild(make('span', ok ? (trial.full ? 'pill pill-ok' : 'pill pill-warn') : 'pill pill-bad', ok ? (trial.full ? 'Full' : (trial.eligible ? 'Валиден' : 'Вне допуска')) : 'Отказ'));
    head.appendChild(badges); card.appendChild(head);

    const frame = make('div', 'svg-frame');
    if (ok && trial.svgViews) {
      const src = svgForWall(trial.svgViews, state.wallView);
      const img = make('img'); img.src = src; img.alt = 'Фасад слота ' + trial.slot; img.loading = 'lazy';
      img.addEventListener('click', () => openModal(src, 'Слот #' + trial.slot));
      frame.appendChild(img);
    } else frame.appendChild(make('div', 'empty-svg', trial.invalidJson ? 'Невалидный JSON — чертёж не построен.' : 'Отказ валидатора / солвера.'));
    card.appendChild(frame);

    const metrics = make('div', 'metric-row');
    [['Доля', ok ? fmtPct(trial.score) : '0%'], ['Свет', fmtNum(trial.light, 'лк')], ['Приват.', fmtNum(trial.privacy, 'т.')], ['Декор', ok ? String((trial.result.applied || []).length) : '—']]
      .forEach(([l, v]) => { const c = make('div', 'metric-chip'); c.appendChild(make('span', '', l)); c.appendChild(make('strong', '', v)); metrics.appendChild(c); });
    card.appendChild(metrics);
    if (trial.patchEffect) card.appendChild(buildPatchPillRow(trial.patchEffect));
    card.appendChild(renderChecks(trial));
    if (!ok) card.appendChild(renderDiagnostics(trial));

    const actions = make('div', 'concept-actions');
    if (ok && trial.result.project) {
      const link3d = make('a', 'btn btn-primary btn-sm link studio-link', 'Открыть 3D с участком ↗');
      link3d.href = studioHref(trial.result.project); link3d.target = '_blank'; link3d.rel = 'noopener'; actions.appendChild(link3d);
      if (trial.svgViews) {
        const sb = make('button', 'btn btn-sm', 'Лист SVG'); sb.type = 'button';
        sb.addEventListener('click', () => openModal(trial.svgViews.sheet, 'Лист фасадов · #' + trial.slot)); actions.appendChild(sb);
      }
    }
    card.appendChild(actions);

    if (trial.dsl !== null && trial.dsl !== undefined) {
      const d = make('details', 'details-toggle'); d.appendChild(make('summary', '', 'Полный DSL JSON')); d.appendChild(make('pre', 'json-pre', formatJson(trial.dsl))); card.appendChild(d);
    }
    if (trial.patch) {
      const d = make('details', 'details-toggle'); d.appendChild(make('summary', '', 'Точечный patch (база #' + trial.patch.base + ')')); d.appendChild(make('pre', 'json-pre', formatJson(trial.patch))); card.appendChild(d);
    }
    if (trial.passport) {
      const d = make('details', 'details-toggle'); d.appendChild(make('summary', '', 'Паспорт')); d.appendChild(make('pre', 'json-pre', formatJson(trial.passport))); card.appendChild(d);
    }
    const sd = make('details', 'details-toggle'); sd.appendChild(make('summary', '', 'Программа и детали')); sd.appendChild(buildSpecList(trial)); card.appendChild(sd);
    return card;
  }

  function renderPortfolioView(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const trials = task.trials || [];
    const bySlot = new Map(trials.map((t) => [t.slot, t]));
    const port = (task.portfolio || []).map((s) => bySlot.get(s)).filter(Boolean);
    const front = (task.front || []).map((s) => bySlot.get(s)).filter(Boolean);
    const valid = trials.filter((t) => t.result && t.result.ok);
    el('cnt-portfolio').textContent = String(port.length);
    el('cnt-front').textContent = String(front.length);
    el('cnt-valid').textContent = String(valid.length);
    el('cnt-all').textContent = String(trials.length);
    el('lbl-all-trials').textContent = 'Все ' + trials.length;
    for (const btn of document.querySelectorAll('[data-subset]')) btn.setAttribute('aria-pressed', String(btn.dataset.subset === state.subset));

    const strip = el('tradeoff-strip');
    if (state.subset === 'portfolio' && port.length >= 2) {
      strip.hidden = false; strip.replaceChildren(make('strong', '', 'Компромиссы портфеля:'));
      const ls = port.filter((t) => t.light !== null).sort((a, b) => b.light - a.light);
      const ps = port.filter((t) => t.privacy !== null).sort((a, b) => a.privacy - b.privacy);
      const ns = [...new Set(port.map((t) => t.niche).filter((n) => n !== null))];
      if (ls.length) strip.appendChild(make('span', 'pill pill-ok', 'Макс. свет: #' + ls[0].slot + ' (' + fmtNum(ls[0].light, 'лк') + ')'));
      if (ps.length) strip.appendChild(make('span', 'pill pill-accent', 'Лучшая приватность: #' + ps[0].slot + ' (' + fmtNum(ps[0].privacy, 'т.') + ')'));
      if (ns.length) strip.appendChild(make('span', 'pill', 'Запрош. ниши: ' + ns.join(', ')));
    } else strip.hidden = true;

    const banner = el('empty-portfolio-banner'); const showBtn = el('show-valid-btn');
    if (task.status === 'valid_only') {
      banner.hidden = false; el('empty-banner-title').textContent = 'Портфель пуст — доступны валидные сборки';
      el('empty-banner-text').textContent = 'Доля рекомендации 0%, но ' + valid.length + ' из ' + trials.length + ' попыток валидны.';
      showBtn.textContent = 'Показать валидные (' + valid.length + ')';
      showBtn.onclick = () => { state.subset = 'valid'; renderPortfolioView(detail); };
    } else if (task.status === 'all_failed') {
      banner.hidden = false; el('empty-banner-title').textContent = 'Все попытки отказали';
      el('empty-banner-text').textContent = 'Ни одна из ' + trials.length + ' попыток не прошла проверки.';
      showBtn.textContent = 'Все попытки (' + trials.length + ')';
      showBtn.onclick = () => { state.subset = 'all'; renderPortfolioView(detail); };
    } else banner.hidden = true;

    const active = state.subset === 'portfolio' ? port : state.subset === 'front' ? front : state.subset === 'valid' ? valid : trials;
    const grid = el('concepts-grid'); grid.replaceChildren();
    if (!active.length) {
      const box = make('div', 'empty-filter-box'); box.appendChild(make('strong', '', 'В этом срезе нет карточек.'));
      const b = make('button', 'btn btn-sm', valid.length ? 'Открыть валидные (' + valid.length + ')' : 'Открыть все (' + trials.length + ')');
      b.type = 'button'; b.addEventListener('click', () => { state.subset = valid.length ? 'valid' : 'all'; renderPortfolioView(detail); });
      box.appendChild(b); grid.appendChild(box); return;
    }
    active.forEach((t, i) => grid.appendChild(buildConceptCard(t, task, i)));
  }

  function pickDisplayTrial(task) {
    const trials = (task && task.trials) || [];
    const bySlot = new Map(trials.map((t) => [t.slot, t]));
    for (const s of (task && task.portfolio) || []) { const t = bySlot.get(s); if (t && t.result && t.result.ok) return t; }
    return trials.find((t) => t.result && t.result.ok) || trials[0] || null;
  }

  function renderAblationView(detail) {
    const grid = el('ablation-house-grid'); grid.replaceChildren();
    const entry = findHouseIndex(detail.id);
    const taskMap = (entry && entry.tasks && entry.tasks[state.briefId]) || {};
    for (const m of METHODS) {
      const task = detail.tasks[state.briefId][m.id];
      const s = taskMap[m.id] || {};
      const rec = pickDisplayTrial(task);
      const card = make('article', 'ablation-card' + (m.id === 'full' ? ' is-full' : ''));
      const head = make('div', 'concept-head');
      head.appendChild(make('strong', '', m.label));
      head.appendChild(make('span', statusPillClass(s.status), statusLabel(s.status)));
      card.appendChild(head);
      if(!s.recommendedSlot && rec?.result?.ok) card.appendChild(make('span','pill pill-warn','Пример без допуска'));
      const frame = make('div', 'svg-frame');
      if (rec && rec.result && rec.result.ok && rec.svgViews) {
        const src = svgForWall(rec.svgViews, state.wallView);
        const img = make('img'); img.src = src; img.alt = m.label; img.loading = 'lazy';
        img.addEventListener('click', () => openModal(src, m.label + ' · ' + detail.id));
        frame.appendChild(img);
      } else frame.appendChild(make('div', 'empty-svg', 'Нет валидного фасада'));
      card.appendChild(frame);
      card.appendChild(make('div', 'muted', 'Доля: ' + (s.recommendedSlot ? fmtPct(s.bestScore) : '0%') + ' · портф.: ' + (s.portfolioCount ?? 0) + ' · ниш: ' + ((s.uniquePortfolioNiches || []).length)));
      if (rec && rec.result && rec.result.ok && rec.result.project) {
        const a = make('a', 'btn btn-primary btn-sm link studio-link', '3D ↗');
        a.href = studioHref(rec.result.project); a.target = '_blank'; a.rel = 'noopener'; card.appendChild(a);
      }
      grid.appendChild(card);
    }

    const tbody = el('ablation-summary-body'); tbody.replaceChildren();
    for (const m of METHODS) {
      const ms = (SUMMARY.methods && SUMMARY.methods[m.id]) || {};
      const tr = make('tr', m.id === 'full' ? 'is-active' : '');
      tr.appendChild(make('td', '', m.label));
      tr.appendChild(make('td', '', fmtPct(ms.validRate)));
      tr.appendChild(make('td', '', fmtPct(ms.eligibleRate)));
      tr.appendChild(make('td', '', fmtPct(ms.avgBriefScore)));
      tr.appendChild(make('td', '', (ms.fullTasks ?? 0) + '/' + (ms.tasks ?? 0)));
      tr.appendChild(make('td', '', (ms.portfolioGe2Count ?? 0) + ' (' + fmtPct(ms.portfolioGe2Rate) + ')'));
      const est=INDEX.experiment?.estimates[m.id];
      tr.appendChild(make('td', '', est?.joint ? Math.round(est.joint[0]*12)+'/12' : '—'));
      tr.appendChild(make('td', '', fmtNum(est?.diversity?.[0])));
      tr.appendChild(make('td', '', fmtNum(ms.avgCostToFull)));
      tr.appendChild(make('td', '', String(ms.invalidJsonTrials ?? 0)));
      tr.appendChild(make('td', '', m.id === 'a' ? '—' : String(ms.beatsACount ?? 0)));
      tbody.appendChild(tr);
    }

    const dg = el('ablation-deltas-grid'); dg.replaceChildren();
    const points = x => (x*100).toLocaleString('ru-RU', {maximumFractionDigits:1,signDisplay:'exceptZero'}).replace('-', '−');
    for (const [key,label] of [['full-random','Full − B_rand'],['full-b','Full − B'],['b-a','B − A'],['c-a','C − A'],['full-c','Full − C'],['oracle-full','Oracle − Full']]) {
      const est=INDEX.experiment?.estimates[key];
      if (!est) continue;
      const card = make('div', 'delta-card');
      card.appendChild(make('strong', '', label));
      for(const [field,title] of [['joint','Успех'],['full','Решено'],['pair','Пары']]) {
        const [v,lo,hi]=est[field].map(points);
        card.appendChild(make('div','',title+' '+v+' ['+lo+' … '+hi+']'));
      }
      dg.appendChild(card);
    }
  }

  function renderRoundsView(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const intentStrip = el('intent-strip'); intentStrip.replaceChildren(make('strong', '', 'Признаки запроса'));
    const intent = task.intent || [];
    if (!intent.length) intentStrip.appendChild(make('span', 'muted', 'не задан'));
    else {
      const flags=['Свет','Приватность','Современный','Классика','Пилястры запрещены','Современные материалы','Классические материалы'];
      intent.forEach((v,i)=>intentStrip.appendChild(make('span',v?'pill pill-accent':'pill',(v?'✓ ':'– ')+flags[i])));
    }

    const ng = el('niche-grid'); ng.replaceChildren();
    for (const cell of task.nicheGrid || []) {
      const div = make('div', 'niche-cell state-' + cell.state);
      const h = make('div', 'niche-head');
      h.appendChild(make('span', '', 'Ниша ' + cell.niche));
      h.appendChild(make('span', '', NICHE_STATE_LABELS[cell.state] || cell.state));
      div.appendChild(h);
      div.appendChild(make('div', 'muted', cell.slots.length ? 'слоты: #' + cell.slots.join(', #') : '—'));
      if (cell.bestScore !== null) div.appendChild(make('div', '', fmtPct(cell.bestScore) + ' · ' + fmtNum(cell.bestLight, 'лк')));
      ng.appendChild(div);
    }

    const ss = el('rounds-summary-strip'); ss.replaceChildren();
    for (const rs of task.roundSummary || []) {
      const card = make('div', 'round-kpi-card');
      card.appendChild(make('strong', '', rs.round ? 'Раунд ' + rs.round : 'Без раунда'));
      card.appendChild(make('div', 'muted', 'Вал.: ' + rs.validCount + '/' + rs.total + ' · патчи: ' + rs.patchedCount + (rs.invalidJsonCount ? ' · JSON≠: ' + rs.invalidJsonCount : '')));
      card.appendChild(make('div', '', 'Лучш.: ' + fmtPct(rs.bestScore) + ' · свет: ' + fmtNum(rs.bestLight, 'лк')));
      ss.appendChild(card);
    }

    const rc = el('rounds-container'); rc.replaceChildren();
    const trials = task.trials || [];
    const bySlot = new Map(trials.map((t) => [t.slot, t]));
    const groups = new Map();
    for (const t of trials) { const r = Number.isInteger(t.round) ? t.round : 0; if (!groups.has(r)) groups.set(r, []); groups.get(r).push(t); }
    for (const [round, list] of [...groups.entries()].sort((a, b) => a[0] - b[0])) {
      const block = make('div', 'round-block');
      block.appendChild(make('div', 'round-block-head', round ? 'Раунд ' + round + ' (' + list.length + ')' : 'Слоты (' + list.length + ')'));
      for (const trial of list) {
        const eff = trial.patchEffect; const ok = Boolean(trial.result && trial.result.ok);
        const row = make('div', 'patch-row' + (eff ? (eff.improved ? ' is-improved' : ' is-regressed') : ''));
        const l = make('div', 'patch-col'); l.appendChild(make('div', 'patch-col-label', eff ? 'ДО · #' + eff.baseSlot : 'СТАРТ'));
        const base = eff ? bySlot.get(eff.baseSlot) : null;
        l.appendChild(make('div', base && base.result && base.result.ok ? '' : 'muted', base && base.result && base.result.ok ? (fmtPct(base.score) + ' · ' + fmtNum(base.light, 'лк') + ' · ' + fmtNum(base.privacy, 'т.')) : 'Первичная генерация'));
        const mid = make('div', 'patch-col'); mid.appendChild(make('div', 'patch-col-label', trial.patch ? 'ТОЧЕЧНЫЙ PATCH' : 'ПОЛНЫЙ DSL'));
        mid.appendChild(make('pre', 'json-pre', formatJson(trial.patch ? trial.patch.changes : trial.dsl)));
        const r = make('div', 'patch-col'); r.appendChild(make('div', 'patch-col-label', 'ПОСЛЕ · #' + trial.slot + (trial.niche !== null ? ' · Ниша ' + trial.niche : '')));
        if (ok) {
          r.appendChild(make('div', '', fmtPct(trial.score) + ' · ' + fmtNum(trial.light, 'лк') + ' · ' + fmtNum(trial.privacy, 'т.')));
          if (eff) r.appendChild(buildPatchPillRow(eff));
          const a = make('a', 'btn btn-primary btn-sm link studio-link', '3D ↗'); a.href = studioHref(trial.result.project); a.target = '_blank'; a.rel = 'noopener'; a.style.marginTop = '4px'; r.appendChild(a);
        } else r.appendChild(renderDiagnostics(trial));
        row.append(l, mid, r); block.appendChild(row);
      }
      rc.appendChild(block);
    }
  }

  function renderCompareSide(side, task, chosenSlot) {
    const sel = el('compare-' + side + '-slot'); sel.replaceChildren();
    const trials = (task && task.trials) || [];
    for (const t of trials) {
      const opt = make('option', '', '#' + t.slot + (t.niche !== null ? ' Н' + t.niche : '') + ' · ' + (t.result && t.result.ok ? 'ок ' + fmtPct(t.score) : 'отказ'));
      opt.value = String(t.slot); sel.appendChild(opt);
    }
    const trial = trials.find((t) => t.slot === chosenSlot) || pickDisplayTrial(task);
    if (trial) sel.value = String(trial.slot);
    const meta = el('compare-' + side + '-meta'); const img = el('compare-' + side + '-img');
    const empty = el('compare-' + side + '-empty'); const actions = el('compare-' + side + '-actions'); const details = el('compare-' + side + '-details');
    meta.replaceChildren(); actions.replaceChildren(); details.replaceChildren();
    if (!trial) { img.hidden = true; empty.hidden = false; empty.textContent = 'Нет данных.'; return null; }
    const ok = Boolean(trial.result && trial.result.ok);
    meta.appendChild(make('span', ok ? 'pill pill-ok' : 'pill pill-bad', ok ? 'Валиден' : 'Отказ'));
    if (trial.niche !== null) meta.appendChild(make('span', 'pill pill-accent', 'Ниша ' + trial.niche));
    meta.appendChild(make('span', 'pill', fmtPct(ok ? trial.score : 0)));
    meta.appendChild(make('span', 'pill', fmtNum(trial.light, 'лк')));
    if (ok && trial.svgViews) {
      const src = svgForWall(trial.svgViews, state.wallView);
      img.src = src; img.hidden = false; img.onclick = () => openModal(src, '#' + trial.slot); empty.hidden = true;
      const a = make('a', 'btn btn-primary btn-sm link studio-link', '3D ↗'); a.href = studioHref(trial.result.project); a.target = '_blank'; a.rel = 'noopener'; actions.appendChild(a);
    } else { img.hidden = true; empty.hidden = false; empty.textContent = (trial.result && trial.result.reason) || 'Отказ.'; details.appendChild(renderDiagnostics(trial)); }
    details.appendChild(buildSpecList(trial));
    return trial;
  }

  function renderCompareView(detail) {
    const lt = renderCompareSide('left', detail.tasks[state.briefId][state.compareLeft], state.compareLeftSlot);
    const rt = renderCompareSide('right', detail.tasks[state.briefId][state.compareRight], state.compareRightSlot);
    const ds = el('compare-delta-strip'); ds.replaceChildren();
    if (lt && rt) {
      const dl = fmtDelta(lt.light !== null && rt.light !== null ? rt.light - lt.light : null, 'лк', false);
      const dp = fmtDelta(lt.privacy !== null && rt.privacy !== null ? rt.privacy - lt.privacy : null, 'т.', true);
      const sc = fmtDelta(Math.round(((rt.score ?? 0) - (lt.score ?? 0)) * 100), '%', false);
      if (sc) ds.appendChild(sc); if (dl) ds.appendChild(dl); if (dp) ds.appendChild(dp);
    }
    const diff = el('compare-program-diff'); diff.replaceChildren(make('strong', '', 'Отличия программ'));
    const grid = make('div', 'diff-grid');
    const lp = (lt && lt.program) || {}; const rp = (rt && rt.program) || {};
    for (const [label, a, b] of [['Стиль', styleText(lp.style), styleText(rp.style)], ['Кровля', roofText(lp.roof), roofText(rp.roof)], ['Отделка', (LABELS.finishes && LABELS.finishes[lp.finish]) || lp.finish || '—', (LABELS.finishes && LABELS.finishes[rp.finish]) || rp.finish || '—'], ['Ритм', (LABELS.rhythms && LABELS.rhythms[lp.rhythm]) || lp.rhythm || '—', (LABELS.rhythms && LABELS.rhythms[rp.rhythm]) || rp.rhythm || '—']]) {
      const item = make('div', 'diff-item'); item.appendChild(make('div', 'field-label', label)); item.appendChild(make('div', '', a === b ? a + ' (одинаково)' : a + ' → ' + b)); grid.appendChild(item);
    }
    diff.appendChild(grid);
  }

  function renderGraphView(detail) {
    const graph = detail.graph; const strip = el('graph-meta-strip'); const c = el('graph-container');
    strip.replaceChildren(); c.replaceChildren();
    if (!graph) { c.appendChild(make('div', 'empty-filter-box', 'raw.graph отсутствует.')); return; }
    const rooms = graph.rooms || []; const walls = graph.walls || [];
    strip.appendChild(make('span', 'pill pill-accent', 'Комнат: ' + rooms.length));
    strip.appendChild(make('span', 'pill', 'Стен: ' + walls.length));
    if (graph.baseline) {
      const b = graph.baseline;
      const bText = typeof b === 'object'
        ? 'База: ' + [b.light !== undefined ? 'свет ' + fmtNum(b.light, 'лк') : null, b.privacy !== undefined ? 'прив. ' + fmtNum(b.privacy, 'т.') : null, b.score !== undefined ? 'доля ' + fmtPct(b.score) : null].filter(Boolean).join(' · ')
        : 'База: ' + String(b);
      if (bText !== 'База: ') strip.appendChild(make('span', 'pill pill-ok', bText));
    }
    const wrap = make('div', 'table-wrap'); const tbl = make('table', 'mini-table');
    const th = make('thead'); const hr = make('tr');
    for (const col of ['ID', 'Этаж', 'Тип', 'Площадь', 'Стены и окна']) hr.appendChild(make('th', '', col));
    th.appendChild(hr); tbl.appendChild(th);
    const tb = make('tbody');
    for (const room of rooms) {
      const tr = make('tr');
      tr.appendChild(make('td', '', room.id)); tr.appendChild(make('td', '', String(room.floor ?? '—')));
      tr.appendChild(make('td', '', roomTypeText(room.type))); tr.appendChild(make('td', '', fmtNum(room.area, 'м²')));
      tr.appendChild(make('td', '', (room.walls || []).map((w) => 'Ст.' + (w.wall + 1) + ' (' + orientText(w.orientation) + ')').join(', ') || '—'));
      tb.appendChild(tr);
    }
    tbl.appendChild(tb); wrap.appendChild(tbl); c.appendChild(wrap);
  }

  function renderPlanAndMatrix(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const rec = pickDisplayTrial(task);
    const planSrc = (rec && rec.svgViews && rec.svgViews.plan) || detail.defaultPlanSvg;
    const stage = el('plan-stage'); stage.replaceChildren();
    const img = make('img'); img.src = planSrc; img.alt = 'План ' + detail.id;
    img.addEventListener('click', () => openModal(planSrc, 'План · ' + detail.id));
    stage.appendChild(img);
    el('plan-meta').textContent = (detail.hasPlot ? 'участок' : 'без участка') + ' · соседей: ' + (detail.neighboursCount ?? 0);

    const body = el('matrix-body'); body.replaceChildren();
    const entry = findHouseIndex(detail.id);
    const taskMap = (entry && entry.tasks && entry.tasks[state.briefId]) || {};
    for (const m of METHODS) {
      const s = taskMap[m.id] || {};
      const tr = make('tr', state.methodId === m.id ? 'is-active' : '');
      tr.addEventListener('click', () => { state.methodId = m.id; syncMethodUi(); renderKpis(); renderHouse(detail); });
      tr.appendChild(make('td', '', m.short));
      const sc = make('td'); sc.appendChild(make('span', statusPillClass(s.status), statusLabel(s.status))); tr.appendChild(sc);
      tr.appendChild(make('td', '', (s.validCount ?? 0) + '/' + (s.totalTrials ?? 0)));
      tr.appendChild(make('td', '', String(s.portfolioCount ?? 0)));
      tr.appendChild(make('td', '', String((s.uniquePortfolioNiches || []).length)));
      tr.appendChild(make('td', '', s.recommendedSlot ? fmtPct(s.bestScore) : '0%'));
      tr.appendChild(make('td', '', fmtNum(s.bestLight)));
      tr.appendChild(make('td', '', fmtNum(s.bestPrivacy)));
      const vc = make('td'); vc.appendChild(s.vsA ? make('span', vsPillClass(s.vsA), VS_LABELS[s.vsA] || s.vsA) : make('span', 'muted', '—')); tr.appendChild(vc);
      body.appendChild(tr);
    }
  }

  function renderHouse(detail) {
    const entry = findHouseIndex(detail.id);
    const s = (entry && entry.tasks && entry.tasks[state.briefId] && entry.tasks[state.briefId][state.methodId]) || null;
    const task = detail.tasks[state.briefId][state.methodId];
    const badges = el('house-badges'); badges.replaceChildren();
    badges.appendChild(make('span', 'mono-id', detail.id));
    badges.appendChild(make('span', 'pill', (LABELS.outlines && LABELS.outlines[detail.outline]) || detail.outline));
    badges.appendChild(make('span', 'pill', detail.floors + ' эт. · ' + detail.wallCount + ' стен'));
    badges.appendChild(make('span', statusPillClass(task.status), statusLabel(task.status)));
    if (s && s.vsA) badges.appendChild(make('span', vsPillClass(s.vsA), 'vs A: ' + (VS_LABELS[s.vsA] || s.vsA)));
    el('house-heading').textContent = detail.id + (detail.scheme ? ' · ' + detail.scheme : '');
    el('house-sub').textContent = 'Комнат: ' + ((detail.rooms || []).length) + ' · граф: ' + (detail.graph ? 'да' : 'нет');
    renderWallButtons(detail.wallCount || 0);
    renderPlanAndMatrix(detail);
    renderPortfolioView(detail);
    renderAblationView(detail);
    renderRoundsView(detail);
    renderCompareView(detail);
    renderGraphView(detail);
  }

  function selectAndRenderHouse() {
    refreshFilteredHouses();
    if (!state.houseId) { setLoadState(LOAD_STATE.READY); return; }
    const entry = findHouseIndex(state.houseId);
    if (!entry) { setLoadState(LOAD_STATE.ERROR, 'NO_HOUSE_DATA'); return; }
    setLoadState(LOAD_STATE.LOADING);
    loadHouseData(entry)
      .then((detail) => { if (state.houseId === entry.id) { renderHouse(detail); setLoadState(LOAD_STATE.READY); } })
      .catch((err) => { if (state.houseId === entry.id) setLoadState(LOAD_STATE.ERROR, err && err.message ? err.message : 'SCRIPT_LOAD_FAILED'); });
  }

  function bindControls() {
    el('filter-select').addEventListener('change', (ev) => { state.filter = ev.target.value; selectAndRenderHouse(); });
    el('search-input').addEventListener('input', (ev) => { state.search = ev.target.value; selectAndRenderHouse(); });
    el('house-select').addEventListener('change', (ev) => { state.houseId = ev.target.value; state.compareLeftSlot = null; state.compareRightSlot = null; selectAndRenderHouse(); });
    el('prev-house').addEventListener('click', () => { const i = state.filteredIds.indexOf(state.houseId); if (i > 0) { state.houseId = state.filteredIds[i - 1]; selectAndRenderHouse(); } });
    el('next-house').addEventListener('click', () => { const i = state.filteredIds.indexOf(state.houseId); if (i >= 0 && i < state.filteredIds.length - 1) { state.houseId = state.filteredIds[i + 1]; selectAndRenderHouse(); } });
    for (const b of document.querySelectorAll('[data-view-mode]')) b.addEventListener('click', () => { state.viewMode = b.dataset.viewMode; syncViewModeUi(); if (houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId)); });
    for (const b of document.querySelectorAll('[data-subset]')) b.addEventListener('click', () => { state.subset = b.dataset.subset; if (houseCache.has(state.houseId)) renderPortfolioView(houseCache.get(state.houseId)); });
    el('compare-left-method').addEventListener('change', (ev) => { state.compareLeft = ev.target.value; state.compareLeftSlot = null; if (houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId)); });
    el('compare-right-method').addEventListener('change', (ev) => { state.compareRight = ev.target.value; state.compareRightSlot = null; if (houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId)); });
    el('compare-left-slot').addEventListener('change', (ev) => { state.compareLeftSlot = Number(ev.target.value); if (houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId)); });
    el('compare-right-slot').addEventListener('change', (ev) => { state.compareRightSlot = Number(ev.target.value); if (houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId)); });
    el('retry-btn').addEventListener('click', () => selectAndRenderHouse());
    el('reset-filter-btn').addEventListener('click', () => { state.filter = 'all'; state.search = ''; el('filter-select').value = 'all'; el('search-input').value = ''; selectAndRenderHouse(); });
    el('modal-close').addEventListener('click', () => el('svg-modal').close());
    el('svg-modal').addEventListener('click', (ev) => { if (ev.target === el('svg-modal')) el('svg-modal').close(); });
  }

  function init() {
    if (!INDEX || !Array.isArray(INDEX.houses)) { setLoadState(LOAD_STATE.ERROR, 'NO_INDEX'); return; }
    renderKpis(); renderV2ComparisonTable(); renderStaticSwitchers(); syncBriefUi(); syncMethodUi(); syncViewModeUi(); bindControls(); selectAndRenderHouse();
  }

  init();
})();
