(function () {
  'use strict';

  const LOAD_STATE = Object.freeze({
    IDLE: 'idle',
    LOADING: 'loading',
    READY: 'ready',
    ERROR: 'error',
  });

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

  const VS_LABELS = Object.freeze({
    win: 'Победа',
    loss: 'Ниже',
    tie: 'Равенство',
  });

  const INDEX = globalThis.GF861_INDEX;
  const LABELS = INDEX && INDEX.labels ? INDEX.labels : {};
  const BRIEFS = INDEX && Array.isArray(INDEX.briefs) ? INDEX.briefs : [];
  const METHODS = INDEX && Array.isArray(INDEX.methods) ? INDEX.methods : [];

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
    subset: 'portfolio',
    wallView: '0',
    filter: 'all',
    search: '',
    houseId: (INDEX && INDEX.defaultHouseId) || null,
    filteredIds: [],
  };

  function el(id) {
    return document.getElementById(id);
  }

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function setLoadState(nextState, errorCode) {
    const allowed = TRANSITIONS[state.loadState] || [];
    if (!allowed.includes(nextState)) return;
    state.loadState = nextState;
    const workspace = el('workspace');
    if (workspace) workspace.dataset.loadState = nextState;
    const loading = el('loading-overlay');
    const errorBox = el('error-box');
    if (loading) loading.hidden = nextState !== LOAD_STATE.LOADING;
    if (errorBox) {
      if (nextState === LOAD_STATE.ERROR && errorCode) {
        el('error-text').textContent = REFUSAL_TEXT[errorCode] || errorCode;
        errorBox.hidden = false;
      } else {
        errorBox.hidden = true;
      }
    }
  }

  globalThis.GF861_RECEIVE_HOUSE = function receiveHouse(id, payload) {
    houseCache.set(id, payload);
    const waiter = pendingLoads.get(id);
    if (waiter) {
      pendingLoads.delete(id);
      waiter.resolve(payload);
    }
  };

  function loadHouseData(entry) {
    if (houseCache.has(entry.id)) {
      return Promise.resolve(houseCache.get(entry.id));
    }
    if (pendingLoads.has(entry.id)) {
      return pendingLoads.get(entry.id).promise;
    }
    let resolveFn;
    let rejectFn;
    const promise = new Promise((resolve, reject) => {
      resolveFn = resolve;
      rejectFn = reject;
    });
    pendingLoads.set(entry.id, { promise, resolve: resolveFn, reject: rejectFn });

    const script = document.createElement('script');
    script.src = entry.dataFile;
    script.dataset.houseScript = entry.id;
    script.async = true;
    script.addEventListener('error', () => {
      if (pendingLoads.has(entry.id)) {
        pendingLoads.delete(entry.id);
        rejectFn({code:'SCRIPT_LOAD_FAILED'});
      }
    });
    script.addEventListener('load', () => {
      if (!houseCache.has(entry.id) && pendingLoads.has(entry.id)) {
        pendingLoads.delete(entry.id);
        rejectFn({code:'NO_HOUSE_DATA'});
      }
    });
    document.head.appendChild(script);
    return promise;
  }

  function studioHref(project) {
    return 'studio/index.html#gf25=' + encodeURIComponent(JSON.stringify(project));
  }

  function briefLabel(briefId) {
    const info = (LABELS.briefs || []).find((b) => b.id === briefId);
    return info ? info.label : briefId;
  }

  function styleText(style) {
    if (!style || typeof style !== 'object') return 'Штатный стиль';
    const base = (LABELS.styles && LABELS.styles[String(style.id)]) || ('Стиль #' + style.id);
    return style.variant ? base + ' · ' + style.variant : base + ' (#' + style.id + ')';
  }

  function roofText(roof) {
    if (!roof || typeof roof !== 'object') return '—';
    const typeLabel = (LABELS.roofs && LABELS.roofs[roof.type]) || roof.type || '—';
    const formLabel = roof.form ? ((LABELS.roofForms && LABELS.roofForms[roof.form]) || roof.form) : '';
    return formLabel ? typeLabel + ' (' + formLabel + ')' : typeLabel;
  }

  function materialText(code) {
    if (!code) return '—';
    return (LABELS.materials && LABELS.materials[code]) || code;
  }

  function decorText(code) {
    const info = LABELS.decor && LABELS.decor[String(code)];
    return info ? '#' + code + ' ' + info.label : '#' + code;
  }

  function checkLabel(key) {
    return (LABELS.checks && LABELS.checks[key]) || key;
  }

  function gateLabel(key) {
    return (LABELS.gates && LABELS.gates[key]) || key;
  }

  function statusPillClass(status) {
    if (status === 'portfolio') return 'pill pill-ok';
    if (status === 'single') return 'pill pill-accent';
    if (status === 'valid_only') return 'pill pill-warn';
    if (status === 'all_failed') return 'pill pill-bad';
    return 'pill';
  }

  function statusLabel(status) {
    return (LABELS.statuses && LABELS.statuses[status]) || status || '—';
  }

  function fmtNum(value, suffix) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
    const num = Number(value);
    const str = Number.isInteger(num) ? String(num) : num.toFixed(1);
    return suffix ? str + ' ' + suffix : str;
  }

  function fmtScore(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
    return Math.round(Number(value) * 100) + '%';
  }

  function findHouseIndex(id) {
    return INDEX.houses.find((h) => h.id === id) || null;
  }

  function matchesFilter(house) {
    const needle = state.search.trim().toLowerCase();
    if (needle && !house.id.toLowerCase().includes(needle)) return false;
    const task = house.tasks && house.tasks[state.briefId] ? house.tasks[state.briefId] : {};
    const agent = task.agent;
    const current = task[state.methodId];
    if (state.filter === 'all') return true;
    if (state.filter === 'agent_beats_random') return Boolean(agent && agent.agentBeatsRandom);
    if (state.filter === 'agent_beats_b0') return Boolean(agent && agent.agentBeatsB0);
    if (state.filter === 'portfolio') return Boolean(agent && agent.status === 'portfolio');
    if (state.filter === 'single') return Boolean(agent && agent.status === 'single');
    if (state.filter === 'valid_only') {
      return current?.status === 'valid_only';
    }
    if (state.filter === 'all_failed') {
      return current?.status === 'all_failed';
    }
    if (state.filter === 'incomplete') {
      return current?.fullCount === 0;
    }
    return true;
  }

  function refreshFilteredHouses() {
    const matched = INDEX.houses.filter(matchesFilter);
    state.filteredIds = matched.map((h) => h.id);
    if (!state.filteredIds.includes(state.houseId)) {
      if (state.filter === 'all' && !state.search.trim() && INDEX.defaultHouseId && state.filteredIds.includes(INDEX.defaultHouseId)) {
        state.houseId = INDEX.defaultHouseId;
      } else {
        state.houseId = state.filteredIds[0] || null;
      }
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
    el('workspace').classList.toggle('no-match', !matched.length);
  }

  function renderKpis() {
    const k = INDEX.kpis || {};
    el('task-count').textContent = 'Агент · ' + k.totalAgentTasks + ' заданий';
    el('kpi-houses').textContent = String(k.houses ?? INDEX.houses.length);
    el('kpi-portfolio').textContent = String(k.agentPortfolioTasks ?? 0);
    el('kpi-single').textContent = String(k.agentSingleTasks ?? 0);
    el('kpi-beats-rand').textContent = String(k.agentBeatsRandom ?? 0);
    el('kpi-valid-only').textContent = String(k.agentValidOnlyTasks ?? 0);
    el('kpi-failed').textContent = String(k.agentAllFailedTasks ?? 0);
    const stats = INDEX.svgStats || {};
    el('foot-stats').textContent = 'Уникальных листов SVG: ' + (stats.uniqueSheets ?? 0) +
      ' · генераций: ' + (stats.generatedCount ?? 0) +
      ' · попаданий кэша: ' + (stats.cacheHits ?? 0);

    const warnBanner = el('hash-warning-banner');
    if (warnBanner && (INDEX.hashWarningsCount || 0) > 0) {
      warnBanner.hidden = false;
      el('hash-warning-text').textContent = 'Внимание: обнаружены расхождения хэша SVG (' + INDEX.hashWarningsCount + '). Данные показаны как есть, без подмены.';
    }
  }

  function renderStaticSwitchers() {
    const briefTabs = el('brief-tabs');
    briefTabs.replaceChildren();
    for (const brief of BRIEFS) {
      const btn = make('button', 'seg-btn', briefLabel(brief.id));
      btn.type = 'button';
      btn.dataset.briefBtn = brief.id;
      btn.setAttribute('aria-pressed', String(state.briefId === brief.id));
      btn.addEventListener('click', () => {
        state.briefId = brief.id;
        state.compareLeftSlot = null;
        state.compareRightSlot = null;
        syncBriefUi();
        selectAndRenderHouse();
      });
      briefTabs.appendChild(btn);
    }

    const methodTabs = el('method-tabs');
    methodTabs.replaceChildren();
    for (const method of METHODS) {
      const btn = make('button', 'seg-btn', method.short || method.label);
      btn.type = 'button';
      btn.dataset.methodBtn = method.id;
      btn.title = method.desc || method.label;
      btn.setAttribute('aria-pressed', String(state.methodId === method.id));
      btn.addEventListener('click', () => {
        state.methodId = method.id;
        syncMethodUi();
        selectAndRenderHouse();
      });
      methodTabs.appendChild(btn);
    }

    for (const selectId of ['compare-left-method', 'compare-right-method']) {
      const sel = el(selectId);
      sel.replaceChildren();
      for (const method of METHODS) {
        const opt = make('option', '', method.label);
        opt.value = method.id;
        sel.appendChild(opt);
      }
    }
    el('compare-left-method').value = state.compareLeft;
    el('compare-right-method').value = state.compareRight;
  }

  function syncBriefUi() {
    for (const btn of document.querySelectorAll('[data-brief-btn]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.briefBtn === state.briefId));
    }
    const brief = BRIEFS.find((b) => b.id === state.briefId);
    el('brief-description').textContent = brief ? 'Бриф «' + briefLabel(brief.id) + '»: ' + brief.text : '';
  }

  function syncMethodUi() {
    for (const btn of document.querySelectorAll('[data-method-btn]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.methodBtn === state.methodId));
    }
  }

  function syncViewModeUi() {
    for (const btn of document.querySelectorAll('[data-view-mode]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.viewMode === state.viewMode));
    }
    el('portfolio-view').hidden = state.viewMode !== 'portfolio';
    el('compare-view').hidden = state.viewMode !== 'compare';
    el('method-bar-wrap').hidden = state.viewMode === 'compare';
  }

  function openModal(src, title) {
    if (!src) return;
    const modal = el('svg-modal');
    el('modal-title').textContent = title || 'Чертёж';
    el('modal-img').src = src;
    if (typeof modal.showModal === 'function') modal.showModal();
  }

  function svgForWall(svgViews, wallView) {
    if (!svgViews) return null;
    if (wallView === 'sheet') return svgViews.sheet;
    const idx = Number(wallView);
    if (Number.isInteger(idx) && svgViews.walls && svgViews.walls[idx]) return svgViews.walls[idx];
    return svgViews.sheet;
  }

  function renderWallButtons(wallCount) {
    const boxes = [el('wall-tabs'), el('plan-wall-links')];
    for (const box of boxes) {
      box.replaceChildren();
      const isMain = box.id === 'wall-tabs';
      if (isMain) {
        const sheetBtn = make('button', 'wall-btn', 'Лист целиком');
        sheetBtn.type = 'button';
        sheetBtn.dataset.wallBtn = 'sheet';
        sheetBtn.setAttribute('aria-pressed', String(state.wallView === 'sheet'));
        sheetBtn.addEventListener('click', () => {
          state.wallView = 'sheet';
          if (state.houseId && houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId));
        });
        box.appendChild(sheetBtn);
      }
      for (let i = 0; i < wallCount; i += 1) {
        const btn = make('button', 'wall-btn', 'Стена ' + (i + 1));
        btn.type = 'button';
        btn.dataset.wallBtn = String(i);
        btn.setAttribute('aria-pressed', String(state.wallView === String(i)));
        btn.addEventListener('click', () => {
          state.wallView = String(i);
          if (state.houseId && houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId));
        });
        box.appendChild(btn);
      }
    }
  }

  function buildSpecList(trial) {
    const dl = make('dl', 'spec-dl');
    const prog = {...trial.result?.project?.input, ...trial.program};
    const addRow = (key, val) => {
      dl.appendChild(make('dt', '', key));
      dl.appendChild(make('dd', '', val));
    };
    addRow('Стиль', styleText(prog.style));
    addRow('Кровля', roofText(prog.roof));
    addRow('Отделка', (LABELS.finishes && LABELS.finishes[prog.finish]) || prog.finish || '—');
    addRow('Материалы', materialText(prog.material) + (prog.secondary ? ' + ' + materialText(prog.secondary) : ''));
    addRow('Композиция', (LABELS.compositions && LABELS.compositions[prog.composition]) || prog.composition || '—');
    addRow('Ритм', (LABELS.rhythms && LABELS.rhythms[prog.rhythm]) || prog.rhythm || '—');
    addRow('Окна', (LABELS.profiles && LABELS.profiles[prog.profile]) || prog.profile || '—');
    if (prog.bands && prog.bands.length) addRow('Пояса', prog.bands.map(b => 'стена ' + (b.wall + 1) + ' · ' +
      materialText(b.material) + ' · высота ' + b.bottom + '–' + b.top + ' м').join(', '));
    const ops = Array.isArray(prog.ops) ? prog.ops : [];
    if (ops.length) {
      addRow('Операции', ops.map((o) => {
        const opName = (LABELS.ops && LABELS.ops[o.op]) || o.op;
        const shift = o.dx ? ' (' + o.dx + ' м)' : '';
        return opName + ' · комн. ' + o.room + ', ст. ' + (o.wall + 1) + shift;
      }).join('; '));
    }
    if (trial.result && trial.result.ok) {
      const rooms = houseCache.get(state.houseId)?.rooms ?? [];
      for (const [id, light] of Object.entries(trial.result.lux ?? {})) {
        const name = rooms.find(r => r.id === id)?.name || 'Комната';
        const rays = trial.result.rays201?.[id];
        addRow(name + ' ' + id, fmtNum(light, 'лк') + (rays == null ? '' : ' · видно из ' + rays + '/201'));
      }
      const q = trial.result.quality;
      for (const [key,label] of [['rhythm','Ритм'],['aligned','Выравнивание']]) {
        if (q?.[key]?.[1]) addRow(label, q[key].join('/'));
      }
      const applied = trial.result.applied || [];
      const skipped = trial.result.skipped || [];
      addRow('Декор применён', applied.length ? applied.map(decorText).join(', ') : 'нет');
      if (skipped.length) addRow('Декор пропущен', skipped.map(code => {
        const reason = trial.result.log?.find(item => item.id === code && item.status === 'skip')?.reason;
        return decorText(code) + (reason ? ' (' + reason + ')' : '');
      }).join(', '));
      addRow('Вызовов движка', String(trial.result.calls ?? 0));
    }
    return dl;
  }

  function renderChecks(trial) {
    const row = make('div', 'checks-row');
    const checks = trial.checks || {};
    for (const [key, val] of Object.entries(checks)) {
      row.appendChild(make('span', val ? 'chk-badge chk-ok' : 'chk-badge chk-bad', (val ? '✓ ' : '✗ ') + checkLabel(key)));
    }
    const gates = trial.gates || {};
    for (const [key, val] of Object.entries(gates)) {
      if (val === false) {
        row.appendChild(make('span', 'chk-badge chk-bad', '✗ допуск: ' + gateLabel(key)));
      }
    }
    return row;
  }

  function renderDiagnostics(trial) {
    const box = make('div', 'diag-box');
    box.dataset.failureDiag = 'true';
    const reason = trial.result && trial.result.reason ? trial.result.reason : 'Сборка не прошла проверки';
    box.appendChild(make('div', 'diag-item', 'Причина: ' + reason));
    const diags = trial.result && Array.isArray(trial.result.diagnostics) ? trial.result.diagnostics : [];
    for (const d of diags) {
      box.appendChild(make('div', 'diag-item', '[' + (d.code || 'ERROR') + '] ' + (d.direction || 'Без указания направления')));
    }
    return box;
  }

  function buildConceptCard(trial, task, rankIndex) {
    const ok = Boolean(trial.result && trial.result.ok);
    const inPortfolio = (task.portfolio || []).includes(trial.slot);
    const inFront = (task.front || []).includes(trial.slot);
    const isRec = task.portfolio && task.portfolio[0] === trial.slot;

    const card = make('article', 'concept-card' + (isRec ? ' is-recommended' : '') + (ok ? '' : ' is-failed'));
    card.dataset.conceptCard = String(trial.slot);

    const head = make('div', 'concept-head');
    const titleWrap = make('div');
    titleWrap.appendChild(make('div', 'concept-title', 'Слот #' + trial.slot + (isRec ? ' · Рекомендация' : '')));
    titleWrap.appendChild(make('div', 'concept-sub', styleText(trial.program && trial.program.style)));
    head.appendChild(titleWrap);

    const badges = make('div', 'badges');
    if (rankIndex === 0 && isRec) badges.appendChild(make('span', 'pill pill-accent', 'Топ-1'));
    if (inPortfolio) {
      badges.appendChild(make('span', 'pill pill-ok', (task.portfolio || []).length === 1 ? 'Один вариант' : 'Портфель'));
    } else if (inFront) {
      badges.appendChild(make('span', 'pill pill-accent', 'Парето'));
    }
    if (trial.hashMismatch) {
      badges.appendChild(make('span', 'pill pill-bad', 'Хэш ≠'));
    }
    badges.appendChild(make('span', ok ? (trial.full ? 'pill pill-ok' : 'pill pill-warn') : 'pill pill-bad',
      ok ? (trial.full ? 'Все условия' : (trial.eligible ? 'Валиден' : 'Вне допуска')) : 'Отказ'));
    head.appendChild(badges);
    card.appendChild(head);

    const frame = make('div', 'svg-frame');
    if (ok && trial.svgViews) {
      const src = svgForWall(trial.svgViews, state.wallView);
      const img = make('img');
      img.src = src;
      img.alt = 'Фасад слота ' + trial.slot;
      img.loading = 'lazy';
      img.addEventListener('click', () => openModal(src, 'Слот #' + trial.slot + ' · ' + styleText(trial.program && trial.program.style)));
      frame.appendChild(img);
    } else {
      frame.appendChild(make('div', 'empty-svg', 'Чертёж не построен: сборка отклонена валидатором или солвером.'));
    }
    card.appendChild(frame);

    const metrics = make('div', 'metric-row');
    const addMetric = (lbl, val) => {
      const chip = make('div', 'metric-chip');
      chip.appendChild(make('span', '', lbl));
      chip.appendChild(make('strong', '', val));
      metrics.appendChild(chip);
    };
    addMetric('Доля брифа', ok ? fmtScore(trial.score) : '0%');
    addMetric('Гостиная', fmtNum(trial.light, 'лк'));
    addMetric('Видимость', ok ? trial.privacy + '/201' : '—');
    addMetric('Декор', ok ? String((trial.result.applied || []).length) : '—');
    card.appendChild(metrics);

    card.appendChild(renderChecks(trial));
    if (!ok) card.appendChild(renderDiagnostics(trial));

    const actions = make('div', 'concept-actions');
    if (ok && trial.result.project) {
      const link3d = make('a', 'btn btn-primary btn-sm link studio-link', 'Открыть 3D с участком ↗');
      link3d.href = studioHref(trial.result.project);
      link3d.target = '_blank';
      link3d.rel = 'noopener';
      actions.appendChild(link3d);
      if (trial.svgViews) {
        const sheetBtn = make('button', 'btn btn-sm', 'Лист SVG');
        sheetBtn.type = 'button';
        sheetBtn.addEventListener('click', () => openModal(trial.svgViews.sheet, 'Лист фасадов · слот #' + trial.slot));
        actions.appendChild(sheetBtn);
        trial.svgViews.floors.forEach((file, i) => {
          const btn = make('button', 'btn btn-sm', 'План · ' + (i + 1) + ' эт.');
          btn.dataset.floor = String(i + 1);
          btn.onclick = () => openModal(file, 'Слот #' + trial.slot + ' · этаж ' + (i + 1));
          actions.appendChild(btn);
        });
      }
    }
    card.appendChild(actions);

    const details = make('details', 'details-toggle');
    details.appendChild(make('summary', '', 'Паспорт программы и деталей'));
    details.appendChild(buildSpecList(trial));
    card.appendChild(details);
    return card;
  }

  function pickDisplayTrial(task) {
    if (!task || !Array.isArray(task.trials)) return null;
    const bySlot = new Map(task.trials.map((t) => [t.slot, t]));
    for (const slot of task.portfolio || []) {
      const t = bySlot.get(slot);
      if (t && t.result && t.result.ok) return t;
    }
    return task.trials.find((t) => t.result && t.result.ok) || task.trials[0] || null;
  }

  function renderTradeoffStrip(portfolioTrials) {
    const strip = el('tradeoff-strip');
    if (!strip) return;
    if (portfolioTrials.length < 2) {
      strip.hidden = true;
      strip.replaceChildren();
      return;
    }
    strip.hidden = false;
    strip.replaceChildren();
    strip.appendChild(make('strong', '', 'Компромиссы портфеля:'));
    const lights = portfolioTrials.filter((t) => t.light !== null).sort((a, b) => b.light - a.light);
    const privs = portfolioTrials.filter((t) => t.privacy !== null).sort((a, b) => a.privacy - b.privacy);
    if (lights.length) {
      strip.appendChild(make('span', 'pill pill-ok', 'Макс. свет: слот #' + lights[0].slot + ' (' + fmtNum(lights[0].light, 'лк') + ')'));
    }
    if (privs.length) {
      strip.appendChild(make('span', 'pill pill-accent', 'Лучшая приватность: слот #' + privs[0].slot + ' (' + privs[0].privacy + '/201' + ')'));
    }
    const styles = [...new Set(portfolioTrials.map((t) => styleText(t.program && t.program.style)))];
    strip.appendChild(make('span', 'muted', 'Стили: ' + styles.join(' / ')));
  }

  function renderMatrix(detail) {
    const matrixBody = el('matrix-body');
    matrixBody.replaceChildren();
    const indexEntry = findHouseIndex(detail.id);
    const taskMap = indexEntry && indexEntry.tasks && indexEntry.tasks[state.briefId] ? indexEntry.tasks[state.briefId] : {};
    for (const method of METHODS) {
      const s = taskMap[method.id] || {};
      const tr = make('tr', state.methodId === method.id ? 'is-active' : '');
      tr.addEventListener('click', () => {
        state.methodId = method.id;
        syncMethodUi();
        renderHouse(detail);
      });
      tr.appendChild(make('td', '', method.short || method.label));
      const statusCell = make('td');
      statusCell.appendChild(make('span', statusPillClass(s.status), statusLabel(s.status)));
      tr.appendChild(statusCell);
      tr.appendChild(make('td', '', (s.validCount ?? 0) + '/' + (s.totalTrials ?? 0)));
      tr.appendChild(make('td', '', String(s.portfolioCount ?? 0)));
      tr.appendChild(make('td', '', s.recommendedSlot ? '#' + s.recommendedSlot : '—'));
      tr.appendChild(make('td', '', s.recommendedSlot ? fmtScore(s.bestScore) : '0%'));
      tr.appendChild(make('td', '', fmtNum(s.bestLight)));
      tr.appendChild(make('td', '', fmtNum(s.bestPrivacy)));
      const vsCell = make('td');
      if (method.id === 'agent' && s.agentVsRandom) {
        const cls = s.agentVsRandom === 'win' ? 'pill pill-ok' : (s.agentVsRandom === 'loss' ? 'pill pill-bad' : 'pill');
        vsCell.appendChild(make('span', cls, 'vs B_rand: ' + (VS_LABELS[s.agentVsRandom] || s.agentVsRandom)));
      } else {
        vsCell.textContent = '—';
      }
      tr.appendChild(vsCell);
      matrixBody.appendChild(tr);
    }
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

    for (const btn of document.querySelectorAll('[data-subset]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.subset === state.subset));
    }

    renderTradeoffStrip(state.subset === 'portfolio' ? portfolioTrials : []);

    const decision = el('decision');
    decision.hidden = !task.rounds.length;
    decision.replaceChildren();
    task.rounds.forEach((digits, i) => {
      if (i && task.feedback) {
        decision.appendChild(make('div', 'feedback', 'Критик → ' + task.feedback));
      }
      const label = task.rounds.length === 1 ? 'Выбор Qwen · 9 попыток' :
        (i ? 'После диагноза · 6 попыток' : 'Выбор Qwen · 3 попытки');
      const row = make('div');
      row.appendChild(make('strong', '', label));
      for (const d of digits) row.appendChild(make('span', 'pill', d + ' · ' + task.directions[d]));
      decision.appendChild(row);
    });
    const banner = el('empty-portfolio-banner');
    const showValidBtn = el('show-valid-btn');
    if (task.status === 'valid_only') {
      banner.hidden = false;
      el('empty-banner-title').textContent = 'Портфель пуст — валидные сборки доступны';
      el('empty-banner-text').textContent = validTrials.length + ' из ' + trials.length + ' попыток прошли проверку геометрии. Ни одна не прошла все пороги допуска. Оценка брифа 0%.';
      showValidBtn.textContent = 'Показать все валидные (' + validTrials.length + ')';
      showValidBtn.hidden = false;
      showValidBtn.onclick = () => {
        state.subset = 'valid';
        renderPortfolioView(detail);
      };
    } else if (task.status === 'all_failed') {
      banner.hidden = false;
      el('empty-banner-title').textContent = 'Нет валидных сборок';
      el('empty-banner-text').textContent = 'Ни одна из ' + trials.length + ' попыток не собралась без брака. Причины указаны в каждой карточке.';
      showValidBtn.textContent = 'Показать все попытки (' + trials.length + ')';
      showValidBtn.hidden = false;
      showValidBtn.onclick = () => {
        state.subset = 'all';
        renderPortfolioView(detail);
      };
    } else {
      banner.hidden = true;
    }

    const active = state.subset === 'portfolio' ? portfolioTrials
      : state.subset === 'front' ? frontTrials
        : state.subset === 'valid' ? validTrials
          : trials;

    const grid = el('concepts-grid');
    grid.replaceChildren();
    if (!active.length && !banner.hidden) return;
    if (!active.length) {
      const empty = make('div', 'empty-filter-box');
      empty.appendChild(make('strong', '', 'В этом срезе нет карточек.'));
      if (validTrials.length) {
        const b = make('button', 'btn btn-sm', 'Открыть все валидные (' + validTrials.length + ')');
        b.type = 'button';
        b.addEventListener('click', () => {
          state.subset = 'valid';
          renderPortfolioView(detail);
        });
        empty.appendChild(b);
      } else if (trials.length) {
        const b = make('button', 'btn btn-sm', 'Открыть все попытки (' + trials.length + ')');
        b.type = 'button';
        b.addEventListener('click', () => {
          state.subset = 'all';
          renderPortfolioView(detail);
        });
        empty.appendChild(b);
      }
      grid.appendChild(empty);
      return;
    }
    active.forEach((trial, idx) => grid.appendChild(buildConceptCard(trial, task, idx)));
  }

  function renderCompareSide(side, task, chosenSlot) {
    const slotSel = el('compare-' + side + '-slot');
    slotSel.replaceChildren();
    const trials = task.trials || [];
    for (const t of trials) {
      const okTag = t.result && t.result.ok ? 'ок' : 'отказ';
      const opt = make('option', '', 'слот ' + t.slot + ' · ' + okTag + ' · ' + (t.result && t.result.ok ? fmtScore(t.score) : '0%'));
      opt.value = String(t.slot);
      slotSel.appendChild(opt);
    }
    const trial = trials.find((t) => t.slot === chosenSlot) || pickDisplayTrial(task);
    if (trial) slotSel.value = String(trial.slot);

    const meta = el('compare-' + side + '-meta');
    const img = el('compare-' + side + '-img');
    const empty = el('compare-' + side + '-empty');
    const actions = el('compare-' + side + '-actions');
    const details = el('compare-' + side + '-details');
    meta.replaceChildren();
    actions.replaceChildren();
    details.replaceChildren();

    if (!trial) {
      img.hidden = true;
      empty.hidden = false;
      empty.textContent = 'Нет данных попыток для выбранного метода.';
      return null;
    }

    const ok = Boolean(trial.result && trial.result.ok);
    meta.appendChild(make('span', ok ? 'pill pill-ok' : 'pill pill-bad', ok ? (trial.eligible ? 'Допуск' : 'Вне допуска') : 'Отказ'));
    meta.appendChild(make('span', 'pill', 'Доля: ' + (ok ? fmtScore(trial.score) : '0%')));
    meta.appendChild(make('span', 'pill', 'Свет: ' + fmtNum(trial.light, 'лк')));
    meta.appendChild(make('span', 'pill', 'Видимость ' + (ok ? trial.privacy + '/201' : '—')));

    if (ok && trial.svgViews) {
      const src = svgForWall(trial.svgViews, state.wallView);
      img.src = src;
      img.hidden = false;
      img.onclick = () => openModal(src, (side === 'left' ? 'База A' : 'Вариант B') + ' · слот ' + trial.slot);
      empty.hidden = true;
      const link3d = make('a', 'btn btn-primary btn-sm link studio-link', 'Открыть 3D ↗');
      link3d.href = studioHref(trial.result.project);
      link3d.target = '_blank';
      link3d.rel = 'noopener';
      actions.appendChild(link3d);
      const sheetBtn = make('button', 'btn btn-sm', 'Лист целиком');
      sheetBtn.type = 'button';
      sheetBtn.addEventListener('click', () => openModal(trial.svgViews.sheet, 'Лист фасадов · слот ' + trial.slot));
      actions.appendChild(sheetBtn);
    } else {
      img.hidden = true;
      empty.hidden = false;
      empty.textContent = (trial.result && trial.result.reason) || 'Чертёж не построен.';
      details.appendChild(renderDiagnostics(trial));
    }
    details.appendChild(buildSpecList(trial));
    return trial;
  }

  function renderCompareView(detail) {
    const leftTask = detail.tasks[state.briefId][state.compareLeft];
    const rightTask = detail.tasks[state.briefId][state.compareRight];
    const leftTrial = renderCompareSide('left', leftTask, state.compareLeftSlot);
    const rightTrial = renderCompareSide('right', rightTask, state.compareRightSlot);

    const deltaStrip = el('compare-delta-strip');
    deltaStrip.replaceChildren();
    if (leftTrial && rightTrial && leftTrial.light !== null && rightTrial.light !== null) {
      const dl = rightTrial.light - leftTrial.light;
      deltaStrip.appendChild(make('span', dl >= 0 ? 'pill pill-ok' : 'pill pill-warn', 'Δ свет: ' + (dl >= 0 ? '+' : '') + fmtNum(dl, 'лк')));
    }
    if (leftTrial && rightTrial && leftTrial.privacy !== null && rightTrial.privacy !== null) {
      const dp = rightTrial.privacy - leftTrial.privacy;
      deltaStrip.appendChild(make('span', dp <= 0 ? 'pill pill-ok' : 'pill pill-warn', 'Δ приват. (меньше лучше): ' + (dp >= 0 ? '+' : '') + fmtNum(dp, 'т.')));
    }
    if (leftTrial && rightTrial) {
      const ds = Math.round(((rightTrial.score ?? 0) - (leftTrial.score ?? 0)) * 100);
      deltaStrip.appendChild(make('span', ds >= 0 ? 'pill pill-ok' : 'pill pill-bad', 'Δ доля: ' + (ds >= 0 ? '+' : '') + ds + '%'));
    }

    const diffBox = el('compare-program-diff');
    diffBox.replaceChildren();
    diffBox.appendChild(make('strong', '', 'Отличия программ (A → B)'));
    const grid = make('div', 'diff-grid');
    const lp = (leftTrial && leftTrial.program) || {};
    const rp = (rightTrial && rightTrial.program) || {};
    const pairs = [
      ['Стиль', styleText(lp.style), styleText(rp.style)],
      ['Кровля', roofText(lp.roof), roofText(rp.roof)],
      ['Отделка', (LABELS.finishes && LABELS.finishes[lp.finish]) || lp.finish || '—', (LABELS.finishes && LABELS.finishes[rp.finish]) || rp.finish || '—'],
      ['Композиция', (LABELS.compositions && LABELS.compositions[lp.composition]) || lp.composition || '—', (LABELS.compositions && LABELS.compositions[rp.composition]) || rp.composition || '—'],
      ['Ритм', (LABELS.rhythms && LABELS.rhythms[lp.rhythm]) || lp.rhythm || '—', (LABELS.rhythms && LABELS.rhythms[rp.rhythm]) || rp.rhythm || '—'],
      ['Декор (прим.)', String(((leftTrial && leftTrial.result && leftTrial.result.applied) || []).length), String(((rightTrial && rightTrial.result && rightTrial.result.applied) || []).length)],
    ];
    for (const [label, a, b] of pairs) {
      const item = make('div', 'diff-item');
      item.appendChild(make('div', 'field-label', label));
      item.appendChild(make('div', '', a === b ? a + ' (одинаково)' : a + ' → ' + b));
      grid.appendChild(item);
    }
    diffBox.appendChild(grid);
  }

  function renderPlan(detail) {
    const task = detail.tasks[state.briefId][state.methodId];
    const rec = pickDisplayTrial(task);
    const planSrc = (rec && rec.svgViews && rec.svgViews.plan) || detail.defaultPlanSvg;
    const stage = el('plan-stage');
    stage.replaceChildren();
    const img = make('img');
    img.src = planSrc;
    img.alt = 'План участка дома ' + detail.id;
    img.addEventListener('click', () => openModal(planSrc, 'План участка · ' + detail.id));
    stage.appendChild(img);
    el('plan-meta').textContent = (detail.hasPlot ? 'с участком' : 'без участка') + ' · соседей: ' + (detail.neighboursCount ?? 0);
  }

  function renderHouse(detail) {
    const indexEntry = findHouseIndex(detail.id);
    const summary = indexEntry && indexEntry.tasks && indexEntry.tasks[state.briefId]
      ? indexEntry.tasks[state.briefId][state.methodId]
      : null;
    const task = detail.tasks[state.briefId][state.methodId];

    const badges = el('house-badges');
    badges.replaceChildren();
    badges.appendChild(make('span', 'mono-id', detail.id));
    badges.appendChild(make('span', 'pill', (LABELS.outlines && LABELS.outlines[detail.outline]) || detail.outline));
    badges.appendChild(make('span', 'pill', detail.floors + ' эт. · ' + detail.wallCount + ' стен'));
    badges.appendChild(make('span', statusPillClass(task.status), statusLabel(task.status)));
    if (state.methodId === 'agent' && summary && summary.agentVsRandom) {
      const cls = summary.agentVsRandom === 'win' ? 'pill pill-ok' : (summary.agentVsRandom === 'loss' ? 'pill pill-bad' : 'pill');
      badges.appendChild(make('span', cls, 'vs B_rand: ' + (VS_LABELS[summary.agentVsRandom] || summary.agentVsRandom)));
    }
    if (state.methodId === 'agent' && summary && summary.agentVsB0) {
      const cls = summary.agentVsB0 === 'win' ? 'pill pill-ok' : (summary.agentVsB0 === 'loss' ? 'pill pill-bad' : 'pill');
      badges.appendChild(make('span', cls, 'vs B0: ' + (VS_LABELS[summary.agentVsB0] || summary.agentVsB0)));
    }

    el('house-heading').textContent = detail.id + (detail.scheme ? ' · ' + detail.scheme : '');
    el('house-sub').textContent = 'Комнат на плане: ' + ((detail.rooms || []).length) + ' · нажмите на строку метода для переключения';

    renderWallButtons(detail.wallCount || 0);
    renderPlan(detail);
    renderMatrix(detail);
    renderPortfolioView(detail);
    renderCompareView(detail);
  }

  function selectAndRenderHouse() {
    refreshFilteredHouses();
    if (!state.houseId) {
      setLoadState(LOAD_STATE.READY);
      return;
    }
    const entry = findHouseIndex(state.houseId);
    if (!entry) {
      setLoadState(LOAD_STATE.ERROR, 'NO_HOUSE_DATA');
      return;
    }
    setLoadState(LOAD_STATE.LOADING);
    loadHouseData(entry)
      .then((detail) => {
        if (state.houseId !== entry.id) return;
        renderHouse(detail);
        setLoadState(LOAD_STATE.READY);
      })
      .catch((err) => {
        if (state.houseId !== entry.id) return;
        setLoadState(LOAD_STATE.ERROR, err?.code || 'NO_HOUSE_DATA');
      });
  }

  function bindControls() {
    el('filter-select').addEventListener('change', (ev) => {
      state.filter = ev.target.value;
      selectAndRenderHouse();
    });
    el('search-input').addEventListener('input', (ev) => {
      state.search = ev.target.value;
      selectAndRenderHouse();
    });
    el('house-select').addEventListener('change', (ev) => {
      state.houseId = ev.target.value;
      state.compareLeftSlot = null;
      state.compareRightSlot = null;
      selectAndRenderHouse();
    });
    el('prev-house').addEventListener('click', () => {
      const idx = state.filteredIds.indexOf(state.houseId);
      if (idx > 0) {
        state.houseId = state.filteredIds[idx - 1];
        selectAndRenderHouse();
      }
    });
    el('next-house').addEventListener('click', () => {
      const idx = state.filteredIds.indexOf(state.houseId);
      if (idx >= 0 && idx < state.filteredIds.length - 1) {
        state.houseId = state.filteredIds[idx + 1];
        selectAndRenderHouse();
      }
    });
    for (const btn of document.querySelectorAll('[data-view-mode]')) {
      btn.addEventListener('click', () => {
        state.viewMode = btn.dataset.viewMode;
        syncViewModeUi();
        if (state.houseId && houseCache.has(state.houseId)) renderHouse(houseCache.get(state.houseId));
      });
    }
    for (const btn of document.querySelectorAll('[data-subset]')) {
      btn.addEventListener('click', () => {
        state.subset = btn.dataset.subset;
        if (state.houseId && houseCache.has(state.houseId)) renderPortfolioView(houseCache.get(state.houseId));
      });
    }
    el('compare-left-method').addEventListener('change', (ev) => {
      state.compareLeft = ev.target.value;
      state.compareLeftSlot = null;
      if (state.houseId && houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId));
    });
    el('compare-right-method').addEventListener('change', (ev) => {
      state.compareRight = ev.target.value;
      state.compareRightSlot = null;
      if (state.houseId && houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId));
    });
    el('compare-left-slot').addEventListener('change', (ev) => {
      state.compareLeftSlot = Number(ev.target.value);
      if (state.houseId && houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId));
    });
    el('compare-right-slot').addEventListener('change', (ev) => {
      state.compareRightSlot = Number(ev.target.value);
      if (state.houseId && houseCache.has(state.houseId)) renderCompareView(houseCache.get(state.houseId));
    });
    el('retry-btn').addEventListener('click', () => selectAndRenderHouse());
    el('reset-filter-btn').addEventListener('click', () => {
      state.filter = 'all';
      state.search = '';
      el('filter-select').value = 'all';
      el('search-input').value = '';
      selectAndRenderHouse();
    });
    el('modal-close').addEventListener('click', () => el('svg-modal').close());
    el('svg-modal').addEventListener('click', (ev) => {
      if (ev.target === el('svg-modal')) el('svg-modal').close();
    });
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
    if (!INDEX || !Array.isArray(INDEX.houses)) {
      setLoadState(LOAD_STATE.ERROR, 'NO_INDEX');
      return;
    }
    const query = new URLSearchParams(location.search);
    if (findHouseIndex(query.get('house'))) state.houseId = query.get('house');
    if (BRIEFS.some(b => b.id === query.get('brief'))) state.briefId = query.get('brief');
    if (METHODS.some(m => m.id === query.get('method'))) state.methodId = query.get('method');
    renderEstimates();
    renderKpis();
    renderStaticSwitchers();
    syncBriefUi();
    syncMethodUi();
    syncViewModeUi();
    bindControls();
    selectAndRenderHouse();
  }

  init();
})();
