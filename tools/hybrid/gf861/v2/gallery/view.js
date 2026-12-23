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
    SCRIPT_LOAD_FAILED: 'Не удалось загрузить данные выбранного дома.',
    NO_HOUSE_DATA: 'В файле данных дома отсутствует ожидаемая структура.',
  });
  const VS_LABELS = Object.freeze({ win: 'Победа', loss: 'Ниже', tie: 'Равенство' });
  const ORIENT_LABELS = Object.freeze({ street: 'улица', garden: 'сад', side: 'бок' });
  const ROOM_TYPE_LABELS = Object.freeze({
    living: 'Гостиная',
    kitchen: 'Кухня',
    bedroom: 'Спальня',
    bath: 'Санузел',
    storage: 'Подсобное / коридор',
  });

  const INDEX = globalThis.GF861_INDEX;
  const LABELS = (INDEX && INDEX.labels) || {};
  const BRIEFS = (INDEX && Array.isArray(INDEX.briefs) && INDEX.briefs) || [];
  const METHODS = (INDEX && Array.isArray(INDEX.methods) && INDEX.methods) || [];

  const houseCache = new Map();
  const pendingLoads = new Map();

  const state = {
    loadState: LOAD_STATE.IDLE,
    briefId: BRIEFS[0] ? BRIEFS[0].id : 'light',
    methodId: 'agent',
    compareLeft: 'random',
    compareRight: 'agent',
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

  globalThis.GF861_RECEIVE_HOUSE = function receiveHouse(id, payload) {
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
  const checkLabel = (key) => (LABELS.checks && LABELS.checks[key]) || key;
  const gateLabel = (key) => (LABELS.gates && LABELS.gates[key]) || key;
  const materialText = (code) => (code && LABELS.materials && LABELS.materials[code]) || code || '—';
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
  function fmtScore(v) {
    return (v === null || v === undefined || Number.isNaN(Number(v))) ? '—' : Math.round(Number(v) * 100) + '%';
  }
  function fmtDelta(v, s, invertGood) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return null;
    const n = Number(v);
    const good = invertGood ? n < 0 : n > 0;
    const bad = invertGood ? n > 0 : n < 0;
    const cls = good ? 'pill pill-ok' : bad ? 'pill pill-bad' : 'pill';
    return make('span', cls, (n > 0 ? '+' : '') + fmtNum(n, s));
  }
  function formatJson(value) {
    if (typeof value === 'string') return value;
    try { return JSON.stringify(value, null, 2); } catch { return String(value); }
  }
  function findHouseIndex(id) { return INDEX.houses.find((h) => h.id === id) || null; }

  function matchesFilter(house) {
    const needle = state.search.trim().toLowerCase();
    if (needle && !house.id.toLowerCase().includes(needle)) return false;
    const task = (house.tasks && house.tasks[state.briefId]) || {};
    const agent = task.agent;
    if (state.filter === 'all') return true;
    if (state.filter === 'agent_beats_random') return Boolean(agent && agent.agentBeatsRandom);
    if (state.filter === 'agent_beats_once') return Boolean(agent && agent.agentBeatsOnce);
    if (state.filter === 'agent_beats_b0') return Boolean(agent && agent.agentBeatsB0);
    if (state.filter === 'portfolio') return Boolean(agent && agent.status === 'portfolio');
    if (state.filter === 'single') return Boolean(agent && agent.status === 'single');
    if (state.filter === 'valid_only') return Object.values(task).some((t) => t && t.status === 'valid_only');
    if (state.filter === 'all_failed') return Object.values(task).some((t) => t && t.status === 'all_failed');
    if (state.filter === 'has_json_error') return Object.values(task).some((t) => t && (t.invalidJsonCount || 0) > 0);
    return true;
  }

  function refreshFilteredHouses() {
    const matched = INDEX.houses.filter(matchesFilter);
    state.filteredIds = matched.map((h) => h.id);
    if (!state.filteredIds.includes(state.houseId)) {
      if (state.filter === 'all' && !state.search.trim() && INDEX.defaultHouseId && state.filteredIds.includes(INDEX.defaultHouseId)) {
        state.houseId = INDEX.defaultHouseId;
      } else state.houseId = state.filteredIds[0] || null;
    }
    const sel = el('house-select');
    sel.replaceChildren();
    for (const h of matched) {
      const opt = make('option', '', h.id + ' · ' + ((LABELS.outlines && LABELS.outlines[h.outline]) || h.outline));
      opt.value = h.id;
      opt.selected = h.id === state.houseId;
      sel.appendChild(opt);
    }
    const idx = state.filteredIds.indexOf(state.houseId);
    el('house-counter').textContent = matched.length ? (idx + 1) + ' / ' + matched.length : '0 / 0';
    el('prev-house').disabled = idx <= 0;
    el('next-house').disabled = idx < 0 || idx >= matched.length - 1;
    el('empty-filter-box').hidden = matched.length > 0;
  }

  function renderKpis() {
    const k = INDEX.kpis || {};
    el('kpi-houses').textContent = String(k.houses ?? INDEX.houses.length);
    el('kpi-portfolio').textContent = String(k.agentPortfolioTasks ?? 0);
    el('kpi-single').textContent = String(k.agentSingleTasks ?? 0);
    el('kpi-beats-rand').textContent = String(k.agentBeatsRandom ?? 0);
    el('kpi-beats-once').textContent = String(k.agentBeatsOnce ?? 0);
    el('kpi-valid-only').textContent = String(k.agentValidOnlyTasks ?? 0);
    el('kpi-json-bad').textContent = String(k.totalInvalidJson ?? 0);
    el('zero-portfolio-banner').hidden = !INDEX.zeroPortfolios;
    const stats = INDEX.svgStats || {};
    el('foot-stats').textContent = 'Уникальных листов SVG: ' + (stats.uniqueSheets ?? 0) + ' · генераций: ' + (stats.generatedCount ?? 0) + ' · кэш: ' + (stats.cacheHits ?? 0);
    if ((INDEX.hashWarningsCount || 0) > 0) {
      el('hash-warning-banner').hidden = false;
      el('hash-warning-text').textContent = 'Расхождения хэша SVG: ' + INDEX.hashWarningsCount + '. Показаны без подмены.';
    }
  }

  function renderStaticSwitchers() {
    const briefTabs = el('brief-tabs');
    briefTabs.replaceChildren();
    for (const b of BRIEFS) {
      const btn = make('button', 'seg-btn', briefLabel(b.id));
      btn.type = 'button';
      btn.dataset.briefBtn = b.id;
      btn.setAttribute('aria-pressed', String(state.briefId === b.id));
      btn.addEventListener('click', () => {
        state.briefId = b.id;
        state.compareLeftSlot = null;
        state.compareRightSlot = null;
        syncBriefUi();
        selectAndRenderHouse();
      });
      briefTabs.appendChild(btn);
    }

    const methodTabs = el('method-tabs');
    methodTabs.replaceChildren();
    for (const m of METHODS) {
      const btn = make('button', 'seg-btn', m.short || m.label);
      btn.type = 'button';
      btn.dataset.methodBtn = m.id;
      btn.title = m.desc || m.label;
      btn.setAttribute('aria-pressed', String(state.methodId === m.id));
      btn.addEventListener('click', () => {
        state.methodId = m.id;
        syncMethodUi();
        if (state.houseId && houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId));
      });
      methodTabs.appendChild(btn);
    }

    for (const id of ['compare-left-method', 'compare-right-method']) {
      const sel = el(id);
      sel.replaceChildren();
      for (const m of METHODS) {
        const opt = make('option', '', m.label);
        opt.value = m.id;
        sel.appendChild(opt);
      }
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
    el('rounds-view').hidden = state.viewMode !== 'rounds';
    el('compare-view').hidden = state.viewMode !== 'compare';
    el('graph-view').hidden = state.viewMode !== 'graph';
    el('method-bar-wrap').hidden = state.viewMode === 'compare' || state.viewMode === 'graph';
  }

  function openModal(src, title) {
    if (!src) return;
    el('modal-title').textContent = title || 'Чертёж';
    el('modal-img').src = src;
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
        const sb = make('button', 'wall-btn', 'Лист целиком');
        sb.type = 'button'; sb.dataset.wallBtn = 'sheet';
        sb.setAttribute('aria-pressed', String(state.wallView === 'sheet'));
        sb.addEventListener('click', () => { state.wallView = 'sheet'; if (houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId)); });
        box.appendChild(sb);
      }
      for (let i = 0; i < wallCount; i += 1) {
        const b = make('button', 'wall-btn', 'Стена ' + (i + 1));
        b.type = 'button'; b.dataset.wallBtn = String(i);
        b.setAttribute('aria-pressed', String(state.wallView === String(i)));
        b.addEventListener('click', () => { state.wallView = String(i); if (houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId)); });
        box.appendChild(b);
      }
    }
  }

  function buildSpecList(trial) {
    const dl = make('dl', 'spec-dl');
    const prog = trial.program || {};
    const add = (k, v) => { dl.appendChild(make('dt', '', k)); dl.appendChild(make('dd', '', v)); };
    add('Стиль', styleText(prog.style));
    add('Кровля', roofText(prog.roof));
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

  function buildPassportTable(passport) {
    const wrap = make('div', 'table-wrap');
    const table = make('table', 'mini-table');
    const thead = make('thead');
    const hr = make('tr');
    for (const col of ['Комната','Свет','Улица','Стены · ширина окон']) hr.appendChild(make('th','',col));
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = make('tbody');
    for (const r of passport.rooms || []) {
      const row = make('tr');
      row.dataset.roomId = r.id;
      row.appendChild(make('td','',(ROOM_TYPE_LABELS[r.type] || r.type)+' '+r.id));
      row.appendChild(make('td','',r.lux == null ? '—' : fmtNum(r.lux,'лк')));
      row.appendChild(make('td','',r.rays201 == null ? '—' : r.rays201+'/201'));
      const wins=(r.windows||[]).map(w=>'№'+(w.wall+1)+' · '+fmtNum(w.width,'м')+(w.neighbour?' ('+w.neighbour+')':''));
      row.appendChild(make('td','',wins.join(', ')||'—'));
      tbody.appendChild(row);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    for(const s of passport.skipped || []) {
      wrap.appendChild(make('div','diag-item','Пропущено · '+decorText(s.id)+' — '+(s.reason||'нет пояснения')));
    }
    for(const msg of passport.directions || []) wrap.appendChild(make('div','diag-item',msg));
    return wrap;
  }

  function renderChecks(trial) {
    const row = make('div', 'checks-row');
    for (const [key, val] of Object.entries(trial.checks || {})) {
      row.appendChild(make('span', val ? 'chk-badge chk-ok' : 'chk-badge chk-bad', (val ? '✓ ' : '✗ ') + checkLabel(key)));
    }
    for (const [key, val] of Object.entries(trial.gates || {})) {
      if (val === false) row.appendChild(make('span', 'chk-badge chk-bad', '✗ допуск: ' + gateLabel(key)));
    }
    return row;
  }

  function renderDiagnostics(trial) {
    const box = make('div', 'diag-box');
    box.dataset.failureDiag = 'true';
    box.appendChild(make('div', 'diag-item', 'Причина: ' + ((trial.result && trial.result.reason) || 'Сборка не прошла проверки')));
    for (const d of (trial.result && trial.result.diagnostics) || []) {
      box.appendChild(make('div', 'diag-item', '[' + (d.code || 'ERROR') + '] ' + (d.direction || 'Без указания направления')));
    }
    return box;
  }

  function buildPatchPillRow(effect) {
    const row = make('div', 'delta-strip');
    if (!effect) return row;
    row.appendChild(make('span', 'pill', 'patch от #' + effect.baseSlot));
    const dl = fmtDelta(effect.deltaLight, 'лк', false);
    const dp = fmtDelta(effect.deltaPrivacy, 'т.', true);
    const ds = effect.deltaScore !== null ? fmtDelta(Math.round(effect.deltaScore * 100), '%', false) : null;
    if (ds) row.appendChild(ds);
    if (dl) row.appendChild(dl);
    if (dp) row.appendChild(dp);
    for (const k of effect.gainedChecks || []) row.appendChild(make('span', 'pill pill-ok', '+ ' + checkLabel(k)));
    for (const k of effect.lostChecks || []) row.appendChild(make('span', 'pill pill-bad', '− ' + checkLabel(k)));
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
    if (trial.round) badges.appendChild(make('span', 'pill', 'Р' + trial.round));
    if (rankIndex === 0 && isRec) badges.appendChild(make('span', 'pill pill-accent', 'Топ-1'));
    if (inPortfolio) badges.appendChild(make('span', 'pill pill-ok', (task.portfolio || []).length === 1 ? 'Один вариант' : 'Портфель'));
    if (trial.invalidJson) badges.appendChild(make('span', 'pill pill-bad', 'JSON≠'));
    badges.appendChild(make('span', ok ? (trial.full ? 'pill pill-ok' : 'pill pill-warn') : 'pill pill-bad',
      ok ? (trial.full ? 'Все условия' : (trial.eligible ? 'Валиден' : 'Вне допуска')) : 'Отказ'));
    head.appendChild(badges);
    card.appendChild(head);

    const frame = make('div', 'svg-frame');
    if (ok && trial.svgViews) {
      const src = svgForWall(trial.svgViews, state.wallView);
      const img = make('img'); img.src = src; img.alt = 'Фасад слота ' + trial.slot; img.loading = 'lazy';
      img.addEventListener('click', () => openModal(src, 'Слот #' + trial.slot));
      frame.appendChild(img);
    } else frame.appendChild(make('div', 'empty-svg', trial.invalidJson ? 'Невалидный JSON от Teacher — чертёж не построен.' : 'Чертёж не построен: отказ валидатора.'));
    card.appendChild(frame);

    const metrics = make('div', 'metric-row');
    [['Доля брифа', ok ? fmtScore(trial.score) : '0%'], ['Свет мин.', fmtNum(trial.light, 'лк')], ['Видно из 201', fmtNum(trial.privacy, '')], ['Декор', ok ? String((trial.result.applied || []).length) : '—']]
      .forEach(([l, v]) => { const c = make('div', 'metric-chip'); c.appendChild(make('span', '', l)); c.appendChild(make('strong', '', v)); metrics.appendChild(c); });
    card.appendChild(metrics);

    if (trial.patchEffect) card.appendChild(buildPatchPillRow(trial.patchEffect));
    card.appendChild(renderChecks(trial));
    if (!ok) card.appendChild(renderDiagnostics(trial));

    const actions = make('div', 'concept-actions');
    if (ok && trial.result.project) {
      const link3d = make('a', 'btn btn-primary btn-sm link studio-link', 'Открыть 3D с участком ↗');
      link3d.href = studioHref(trial.result.project); link3d.target = '_blank'; link3d.rel = 'noopener';
      actions.appendChild(link3d);
      if (trial.svgViews) {
        const sb = make('button', 'btn btn-sm', 'Лист SVG');
        sb.type = 'button'; sb.addEventListener('click', () => openModal(trial.svgViews.sheet, 'Лист фасадов · слот #' + trial.slot));
        actions.appendChild(sb);
        trial.svgViews.floors.forEach((file, i) => {
          const btn = make('button', 'btn btn-sm', 'План · ' + (i + 1) + ' эт.');
          btn.dataset.floor = String(i + 1);
          btn.onclick = () => openModal(file, 'Слот #' + trial.slot + ' · этаж ' + (i + 1));
          actions.appendChild(btn);
        });

      }
    }
    card.appendChild(actions);

    if (trial.dsl !== null && trial.dsl !== undefined) {
      const dslDet = make('details', 'details-toggle');
      dslDet.appendChild(make('summary', '', 'Полный DSL JSON'));
      dslDet.appendChild(make('pre', 'json-pre', formatJson(trial.dsl)));
      card.appendChild(dslDet);
    }
    if (trial.patch) {
      const pDet = make('details', 'details-toggle');
      pDet.appendChild(make('summary', '', 'Точечный patch (база #' + trial.patch.base + ')'));
      pDet.appendChild(make('pre', 'json-pre', formatJson(trial.patch)));
      card.appendChild(pDet);
    }
    if (trial.passport) {
      const passDet = make('details', 'details-toggle');
      passDet.appendChild(make('summary', '', 'Покомнатный паспорт'));
      passDet.appendChild(buildPassportTable(trial.passport));
      card.appendChild(passDet);
    }
    const specDet = make('details', 'details-toggle');
    specDet.appendChild(make('summary', '', 'Паспорт программы и деталей'));
    specDet.appendChild(buildSpecList(trial));
    card.appendChild(specDet);
    return card;
  }

  function renderPortfolioView(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const trials = task.trials || [];
    const bySlot = new Map(trials.map((t) => [t.slot, t]));
    const portfolioTrials = (task.portfolio || []).map((s) => bySlot.get(s)).filter(Boolean);
    const frontTrials = (task.front || []).map((s) => bySlot.get(s)).filter(Boolean);
    const validTrials = trials.filter((t) => t.result && t.result.ok);

    el('cnt-portfolio').textContent = String(portfolioTrials.length);
    el('cnt-front').textContent = String(frontTrials.length);
    el('cnt-valid').textContent = String(validTrials.length);
    el('cnt-all').textContent = String(trials.length);
    el('lbl-all-trials').textContent = 'Все ' + trials.length + ' попыток';
    for (const btn of document.querySelectorAll('[data-subset]')) btn.setAttribute('aria-pressed', String(btn.dataset.subset === state.subset));

    const strip = el('tradeoff-strip');
    if (state.subset === 'portfolio' && portfolioTrials.length >= 2) {
      strip.hidden = false; strip.replaceChildren(make('strong', '', 'Компромиссы портфеля:'));
      const lights = portfolioTrials.filter((t) => t.light !== null).sort((a, b) => b.light - a.light);
      const privs = portfolioTrials.filter((t) => t.privacy !== null).sort((a, b) => a.privacy - b.privacy);
      if (lights.length) strip.appendChild(make('span', 'pill pill-ok', 'Макс. свет: #' + lights[0].slot + ' (' + fmtNum(lights[0].light, 'лк') + ')'));
      if (privs.length) strip.appendChild(make('span', 'pill pill-accent', 'Лучшая приватность: #' + privs[0].slot + ' (' + fmtNum(privs[0].privacy, 'т.') + ')'));
    } else strip.hidden = true;

    const banner = el('empty-portfolio-banner');
    const showBtn = el('show-valid-btn');
    if (task.status === 'valid_only') {
      banner.hidden = false;
      el('empty-banner-title').textContent = 'Портфель пуст — валидные сборки доступны';
      el('empty-banner-text').textContent = 'Доля рекомендации 0%, но ' + validTrials.length + ' из ' + trials.length + ' попыток геометрически валидны.';
      showBtn.textContent = 'Показать все валидные (' + validTrials.length + ')';
      showBtn.onclick = () => { state.subset = 'valid'; renderPortfolioView(detail); };
    } else if (task.status === 'all_failed') {
      banner.hidden = false;
      el('empty-banner-title').textContent = 'Все попытки отказали';
      el('empty-banner-text').textContent = 'Ни одна из ' + trials.length + ' попыток не прошла проверки.';
      showBtn.textContent = 'Показать все попытки (' + trials.length + ')';
      showBtn.onclick = () => { state.subset = 'all'; renderPortfolioView(detail); };
    } else banner.hidden = true;

    const active = state.subset === 'portfolio' ? portfolioTrials : state.subset === 'front' ? frontTrials : state.subset === 'valid' ? validTrials : trials;
    const grid = el('concepts-grid');
    grid.replaceChildren();
    if (!active.length) {
      const box = make('div', 'empty-filter-box');
      box.appendChild(make('strong', '', 'В этом срезе нет карточек.'));
      const b = make('button', 'btn btn-sm', validTrials.length ? 'Открыть все валидные (' + validTrials.length + ')' : 'Открыть все попытки (' + trials.length + ')');
      b.type = 'button'; b.addEventListener('click', () => { state.subset = validTrials.length ? 'valid' : 'all'; renderPortfolioView(detail); });
      box.appendChild(b); grid.appendChild(box); return;
    }
    active.forEach((t, i) => grid.appendChild(buildConceptCard(t, task, i)));
  }

  function preview(column,trial) {
    if (!trial?.svgViews) return;
    const image = make('img','patch-preview');
    image.loading = 'lazy';
    image.alt = 'Фасад варианта ' + trial.slot;
    image.src = svgForWall(trial.svgViews,state.wallView);
    image.onclick = () => openModal(image.src, image.alt);
    column.appendChild(image);
  }

  function renderRoundsView(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const trials = task.trials || [];
    const bySlot = new Map(trials.map((t) => [t.slot, t]));

    const baseStrip = el('rounds-baseline-strip');
    baseStrip.replaceChildren();
    if (task.vsBaselines) {
      for (const [key, label] of [['random', 'B_rand'], ['once', '1-shot'], ['b0', 'B0']]) {
        const cmp = task.vsBaselines[key];
        if (!cmp) continue;
        baseStrip.appendChild(make('span', vsPillClass(cmp.verdict), 'vs ' + label + ': ' + (VS_LABELS[cmp.verdict] || cmp.verdict) + ' (Δдоля ' + Math.round(cmp.deltaScore * 100) + '%)'));
      }
    }

    const sumStrip = el('rounds-summary-strip');
    sumStrip.replaceChildren();
    for (const rs of task.roundSummary || []) {
      const card = make('div', 'round-kpi-card');
      card.appendChild(make('strong', '', rs.round ? 'Раунд ' + rs.round : 'Без раунда'));
      card.appendChild(make('div', 'muted', 'Валидно: ' + rs.validCount + '/' + rs.total + ' · допущ.: ' + rs.eligibleCount + ' · патчи: ' + rs.patchedCount + (rs.invalidJsonCount ? ' · JSON≠: ' + rs.invalidJsonCount : '')));
      card.appendChild(make('div', '', 'Лучш. доля: ' + fmtScore(rs.bestScore) + ' · свет: ' + fmtNum(rs.bestLight, 'лк') + ' · прив.: ' + fmtNum(rs.bestPrivacy, 'т.')));
      sumStrip.appendChild(card);
    }

    const container = el('rounds-container');
    container.replaceChildren();
    const groups = new Map();
    for (const t of trials) {
      const r = Number.isInteger(t.round) ? t.round : 0;
      if (!groups.has(r)) groups.set(r, []);
      groups.get(r).push(t);
    }
    for (const [round, list] of [...groups.entries()].sort((a, b) => a[0] - b[0])) {
      const block = make('div', 'round-block');
      const head = make('div', 'round-block-head');
      head.appendChild(make('strong', '', round ? 'Раунд ' + round + ' (' + list.length + ' слота)' : 'Слоты (' + list.length + ')'));
      block.appendChild(head);

      for (const trial of list) {
        const eff = trial.patchEffect;
        const ok = Boolean(trial.result && trial.result.ok);
        const row = make('div', 'patch-row' + (eff ? (eff.improved ? ' is-improved' : ' is-regressed') : ''));
        const left = make('div', 'patch-col');
        left.appendChild(make('div', 'patch-col-label', eff ? 'ДО · слот #' + eff.baseSlot : 'БАЗА · старт раунда'));
        const base = eff ? bySlot.get(eff.baseSlot) : null;
        if (base && base.result && base.result.ok) {
          preview(left,base);
          left.appendChild(make('div', '', 'Доля: ' + fmtScore(base.score) + ' · свет ' + fmtNum(base.light, 'лк') + ' · прив. ' + fmtNum(base.privacy, 'т.')));
        } else left.appendChild(make('div', 'muted', eff ? (base?.result?.reason || 'Проект не собран') : (METHODS.find(m=>m.id===state.methodId)?.label || state.methodId)));
        row.appendChild(left);

        const mid = make('div', 'patch-col');
        mid.appendChild(make('div', 'patch-col-label', trial.patch ? 'ПРАВКА' : 'ИСХОДНЫЙ ПРОЕКТ'));
        mid.appendChild(make('pre', 'json-pre', formatJson(trial.patch ? trial.patch.changes : (trial.dsl ?? trial.program))));
        row.appendChild(mid);

        const right = make('div', 'patch-col');
        right.appendChild(make('div', 'patch-col-label', 'ПОСЛЕ · слот #' + trial.slot + (trial.invalidJson ? ' · JSON≠' : '')));
        if (ok) {
          preview(right,trial);
          right.appendChild(make('div', '', 'Доля: ' + fmtScore(trial.score) + ' · свет ' + fmtNum(trial.light, 'лк') + ' · прив. ' + fmtNum(trial.privacy, 'т.')));
          if (eff) right.appendChild(buildPatchPillRow(eff));
          const a = make('a', 'btn btn-primary btn-sm link studio-link', '3D ↗');
          a.href = studioHref(trial.result.project); a.target = '_blank'; a.rel = 'noopener';
          a.style.marginTop = '5px';
          right.appendChild(a);
        } else {
          right.appendChild(renderDiagnostics(trial));
        }
        row.appendChild(right);
        block.appendChild(row);
      }
      container.appendChild(block);
    }
  }

  function renderGraphView(detail) {
    const graph = detail.graph;
    const strip = el('graph-meta-strip');
    const container = el('graph-container');
    strip.replaceChildren();
    container.replaceChildren();
    if (!graph) {
      container.appendChild(make('div', 'empty-filter-box', 'Поле raw.graph отсутствует для этого дома.'));
      return;
    }
    const rooms = graph.rooms || [];
    const walls = graph.walls || [];
    const neighbours = graph.neighbours || [];
    const doors = graph.doors || [];
    strip.appendChild(make('span', 'pill pill-accent', 'Комнат: ' + rooms.length));
    strip.appendChild(make('span', 'pill', 'Стен: ' + walls.length));
    strip.appendChild(make('span', 'pill', 'Соседей: ' + neighbours.length));
    if (graph.baseline) {
      const mode=graph.baseline.source;
      const title={catalogue:'По каталогу',raw:'До привязки к каталогу',failed:'Нет исходных окон'};
      strip.appendChild(make('span', mode==='catalogue'?'pill pill-ok':'pill pill-warn',title[mode]||mode));
      if (graph.baseline.reason) container.appendChild(make('p','muted',graph.baseline.reason));
    }
    container.appendChild(make('p','muted','Стены на чертеже нумеруются с 1. В JSON у первой стены номер 0. Размеры указаны в метрах.'));
    container.appendChild(make('h3', '', 'Комнаты, стены комнат и окна'));
    const rWrap = make('div', 'table-wrap');
    const rTbl = make('table', 'mini-table');
    const rHead = make('thead');
    const rhr = make('tr');
    for (const h of ['ID', 'Этаж', 'Тип', 'Площадь', 'Стены / ориентация / окна']) rhr.appendChild(make('th', '', h));
    rHead.appendChild(rhr); rTbl.appendChild(rHead);
    const rBody = make('tbody');
    for (const room of rooms) {
      const tr = make('tr');
      tr.appendChild(make('td', '', room.id));
      tr.appendChild(make('td', '', String(room.floor ?? '—')));
      tr.appendChild(make('td', '', roomTypeText(room.type)));
      tr.appendChild(make('td', '', fmtNum(room.area, 'м²')));
      const desc = (room.walls || []).map((rw) => {
        const wins = (rw.windows || []).map((w) => '#' + w.ordinal + ' u=' + fmtNum(w.u) + ' w=' + fmtNum(w.width) + ' [' + fmtNum(w.b) + '–' + fmtNum(w.t) + ']').join(', ');
        const nbr = (rw.neighbours || []).length ? ' соседи:' + rw.neighbours.join(',') : '';
        return 'Ст.' + (rw.wall + 1) + ' (' + orientText(rw.orientation) + ', ' + fmtNum(rw.length, 'м') + nbr + ')' + (wins ? ' → ' + wins : ' (без окон)');
      }).join(' | ');
      tr.appendChild(make('td', '', desc || '—'));
      rBody.appendChild(tr);
    }
    rTbl.appendChild(rBody); rWrap.appendChild(rTbl); container.appendChild(rWrap);

    container.appendChild(make('h3', '', 'Внешние стены'));
    const wWrap = make('div', 'table-wrap');
    const wTbl = make('table', 'mini-table');
    const wHead = make('thead');
    const whr = make('tr');
    for (const h of ['Стена', 'Длина', 'Начало → конец', 'Ориентация', 'Соседи']) whr.appendChild(make('th', '', h));
    wHead.appendChild(whr); wTbl.appendChild(wHead);
    const wBody = make('tbody');
    for (const w of walls) {
      const tr = make('tr');
      tr.appendChild(make('td', '', 'Стена ' + ((w.wall ?? 0) + 1)));
      tr.appendChild(make('td', '', fmtNum(w.length, 'м')));
      tr.appendChild(make('td', '', JSON.stringify(w.start) + ' → ' + JSON.stringify(w.end)));
      tr.appendChild(make('td', '', orientText(w.orientation)));
      tr.appendChild(make('td', '', (w.neighbours || []).join(', ') || '—'));
      wBody.appendChild(tr);
    }
    wTbl.appendChild(wBody); wWrap.appendChild(wTbl); container.appendChild(wWrap);

    if (doors.length || neighbours.length) {
      const extra = make('details', 'details-toggle');
      extra.appendChild(make('summary', '', 'Соседи (' + neighbours.length + ') и двери (' + doors.length + ')'));
      extra.appendChild(make('pre', 'json-pre', formatJson({ neighbours, doors, baseline: graph.baseline ?? null })));
      container.appendChild(extra);
    }
  }

  function pickDisplayTrial(task) {
    const trials = (task && task.trials) || [];
    const bySlot = new Map(trials.map((t) => [t.slot, t]));
    for (const s of (task && task.portfolio) || []) { const t = bySlot.get(s); if (t && t.result && t.result.ok) return t; }
    return trials.find((t) => t.result && t.result.ok) || trials[0] || null;
  }

  function renderCompareSide(side, task, chosenSlot) {
    const sel = el('compare-' + side + '-slot'); sel.replaceChildren();
    const trials = (task && task.trials) || [];
    for (const t of trials) {
      const opt = make('option', '', 'слот ' + t.slot + (t.round ? ' (Р' + t.round + ')' : '') + ' · ' + (t.result && t.result.ok ? 'ок · ' + fmtScore(t.score) : (t.invalidJson ? 'JSON≠' : 'отказ')));
      opt.value = String(t.slot); sel.appendChild(opt);
    }
    const trial = trials.find((t) => t.slot === chosenSlot) || pickDisplayTrial(task);
    if (trial) sel.value = String(trial.slot);
    const meta = el('compare-' + side + '-meta'); const img = el('compare-' + side + '-img');
    const empty = el('compare-' + side + '-empty'); const actions = el('compare-' + side + '-actions'); const details = el('compare-' + side + '-details');
    meta.replaceChildren(); actions.replaceChildren(); details.replaceChildren();
    if (!trial) { img.hidden = true; empty.hidden = false; empty.textContent = 'Нет данных.'; return null; }
    const ok = Boolean(trial.result && trial.result.ok);
    meta.appendChild(make('span', ok ? 'pill pill-ok' : 'pill pill-bad', ok ? 'Валиден' : (trial.invalidJson ? 'JSON≠' : 'Отказ')));
    meta.appendChild(make('span', 'pill', 'Доля: ' + (ok ? fmtScore(trial.score) : '0%')));
    meta.appendChild(make('span', 'pill', 'Свет: ' + fmtNum(trial.light, 'лк')));
    meta.appendChild(make('span', 'pill', 'Прив.: ' + fmtNum(trial.privacy, 'т.')));
    if (ok && trial.svgViews) {
      const src = svgForWall(trial.svgViews, state.wallView);
      img.src = src; img.hidden = false; img.onclick = () => openModal(src, 'Слот #' + trial.slot); empty.hidden = true;
      const a = make('a', 'btn btn-primary btn-sm link studio-link', 'Открыть 3D ↗');
      a.href = studioHref(trial.result.project); a.target = '_blank'; a.rel = 'noopener'; actions.appendChild(a);
    } else {
      img.hidden = true; empty.hidden = false; empty.textContent = (trial.result && trial.result.reason) || 'Чертёж не построен.';
      details.appendChild(renderDiagnostics(trial));
    }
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
      if (sc) ds.appendChild(sc);
      if (dl) ds.appendChild(dl);
      if (dp) ds.appendChild(dp);
    }
    const diff = el('compare-program-diff'); diff.replaceChildren(make('strong', '', 'Отличия программ (A → B)'));
    const grid = make('div', 'diff-grid');
    const lp = (lt && lt.program) || {}; const rp = (rt && rt.program) || {};
    for (const [label, a, b] of [
      ['Стиль', styleText(lp.style), styleText(rp.style)],
      ['Кровля', roofText(lp.roof), roofText(rp.roof)],
      ['Отделка', (LABELS.finishes && LABELS.finishes[lp.finish]) || lp.finish || '—', (LABELS.finishes && LABELS.finishes[rp.finish]) || rp.finish || '—'],
      ['Ритм', (LABELS.rhythms && LABELS.rhythms[lp.rhythm]) || lp.rhythm || '—', (LABELS.rhythms && LABELS.rhythms[rp.rhythm]) || rp.rhythm || '—'],
    ]) {
      const item = make('div', 'diff-item');
      item.appendChild(make('div', 'field-label', label));
      item.appendChild(make('div', '', a === b ? a + ' (одинаково)' : a + ' → ' + b));
      grid.appendChild(item);
    }
    diff.appendChild(grid);
  }

  function renderPlanAndMatrix(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const rec = pickDisplayTrial(task);
    const planSrc = (rec && rec.svgViews && rec.svgViews.plan) || detail.defaultPlanSvg;
    const stage = el('plan-stage'); stage.replaceChildren();
    const img = make('img'); img.src = planSrc; img.alt = 'План дома ' + detail.id;
    img.addEventListener('click', () => openModal(planSrc, 'План · ' + detail.id));
    stage.appendChild(img);
    el('plan-meta').textContent = (detail.hasPlot ? 'с участком' : 'без участка') + ' · соседей: ' + (detail.neighboursCount ?? 0);

    const body = el('matrix-body'); body.replaceChildren();
    const entry = findHouseIndex(detail.id);
    const taskMap = (entry && entry.tasks && entry.tasks[state.briefId]) || {};
    for (const m of METHODS) {
      const s = taskMap[m.id] || {};
      const tr = make('tr', state.methodId === m.id ? 'is-active' : '');
      tr.addEventListener('click', () => { state.methodId = m.id; syncMethodUi(); renderHouse(detail); });
      tr.appendChild(make('td', '', m.short || m.label));
      const sc = make('td'); sc.appendChild(make('span', statusPillClass(s.status), statusLabel(s.status))); tr.appendChild(sc);
      tr.appendChild(make('td', '', (s.validCount ?? 0) + '/' + (s.totalTrials ?? 0)));
      tr.appendChild(make('td', '', String(s.portfolioCount ?? 0)));
      tr.appendChild(make('td', '', String(s.patchCount ?? 0)));
      tr.appendChild(make('td', '', String(s.invalidJsonCount ?? 0)));
      tr.appendChild(make('td', '', s.recommendedSlot ? fmtScore(s.bestScore) : '0%'));
      tr.appendChild(make('td', '', fmtNum(s.bestLight)));
      tr.appendChild(make('td', '', fmtNum(s.bestPrivacy)));
      const vc = make('td');
      if (m.id === 'agent' && s.agentVsRandom) {
        vc.appendChild(make('span', vsPillClass(s.agentVsRandom), 'B_rand: ' + (VS_LABELS[s.agentVsRandom] || s.agentVsRandom)));
      } else vc.textContent = '—';
      tr.appendChild(vc);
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
    if (state.methodId === 'agent' && s && s.agentVsRandom) badges.appendChild(make('span', vsPillClass(s.agentVsRandom), 'vs B_rand: ' + (VS_LABELS[s.agentVsRandom] || s.agentVsRandom)));
    if (state.methodId === 'agent' && s && s.agentVsOnce) badges.appendChild(make('span', vsPillClass(s.agentVsOnce), 'vs 1-shot: ' + (VS_LABELS[s.agentVsOnce] || s.agentVsOnce)));
    el('house-heading').textContent = detail.id + (detail.scheme ? ' · ' + detail.scheme : '');
    el('house-sub').textContent = 'Комнат: ' + ((detail.rooms || []).length) + ' · граф: ' + (detail.graph ? 'есть' : 'нет');
    renderWallButtons(detail.wallCount || 0);
    renderPlanAndMatrix(detail);
    renderPortfolioView(detail);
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

  function renderEstimates() {
    const values = INDEX.summary?.estimates;
    if (!values) return;
    el('estimates').hidden = false;
    const labels = {
      valid:'Валидные сборки',brief:'Доля условий',full:'Все условия',any:'Есть допуск',
      pair:'Портфель ≥2',triple:'Портфель из трёх',first:'До полного, попытки',pareto:'До фронта, попытки',
      physical:'Свет ↔ приватность',style:'Смена стиля',jointLight:'Свет и портфели',
      jointStyle:'Стиль и портфели',joint:'Общий успех',both:'Обе пары с портфелями'
    };
    for (const [key,label] of Object.entries(labels)) {
      const row = make('tr',key === 'joint' ? 'joint' : '');
      row.appendChild(make('th','',label));
      const slots = ['first','pareto'].includes(key);
      for (const name of ['b0','random','once','agent','agent-b0','agent-random','agent-once']) {
        const [mean,lower,upper] = values[name][key].map(x =>
          (x * (slots ? 1 : 100)).toFixed(slots ? 2 : 1).replace('.',','));
        const unit = slots ? '' : (name.startsWith('agent-') ? ' п.п.' : '%');
        const cell = make('td','',mean + unit);
        cell.appendChild(make('div','muted','[' + lower + ' … ' + upper + ']'));
        row.appendChild(cell);
      }
      el('estimate-rows').appendChild(row);
    }
  }

  function init() {
    if (!INDEX || !Array.isArray(INDEX.houses)) { setLoadState(LOAD_STATE.ERROR, 'NO_INDEX'); return; }
    const query = new URLSearchParams(location.search);
    if (findHouseIndex(query.get('house'))) state.houseId = query.get('house');
    if (BRIEFS.some(b => b.id === query.get('brief'))) state.briefId = query.get('brief');
    if (METHODS.some(m => m.id === query.get('method'))) state.methodId = query.get('method');
    if (['graph','rounds','compare'].includes(query.get('view'))) state.viewMode=query.get('view');
    if (['valid','all','front'].includes(query.get('subset'))) state.subset=query.get('subset');
    renderEstimates();
    renderKpis(); renderStaticSwitchers(); syncBriefUi(); syncMethodUi(); syncViewModeUi(); bindControls(); selectAndRenderHouse();
  }

  init();
})();
