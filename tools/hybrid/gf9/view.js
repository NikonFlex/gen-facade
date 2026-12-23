(() => {
  'use strict';

  const METHODS = [
    { key: 'base', label: 'Исходный дом' },
    { key: 'rule', label: 'Правило' },
    { key: 'net', label: 'Нейросеть' },
    { key: 'hybrid', label: 'Гибрид' },
    { key: 'fixed', label: 'Единый порядок' },
  ];

  const VIEWS = [
    { key: 'entry', label: 'Вход' },
    { key: 'living', label: 'Гостиная' },
    { key: 'sheet', label: 'Лист целиком' },
  ];

  const MATERIAL_ORDER = { brick: 0, plaster: 1, wood: 2 };
  const MATERIAL_LABEL = {
    brick: 'кирпич',
    plaster: 'штукатурка',
    wood: 'дерево',
  };

  const METHOD_LABEL = Object.fromEntries(METHODS.map((m) => [m.key, m.label]));
  const VIEW_LABEL = Object.fromEntries(VIEWS.map((v) => [v.key, v.label]));

  const FILTERS = [
    { key: 'all', label: 'Все задания', match: () => true },
    { key: 'win', label: 'Победы сети над правилом', match: (j) => j.methods.net.s > j.methods.rule.s },
    { key: 'loss', label: 'Поражения сети правилу', match: (j) => j.methods.net.s < j.methods.rule.s },
    { key: 'draw', label: 'Ничьи сети с правилом', match: (j) => j.methods.net.s === j.methods.rule.s },
    { key: 'hybrid_win', label: 'Победы гибрида над сетью', match: (j) => j.methods.hybrid.s > j.methods.net.s },
    {
      key: 'net_full_over_fixed',
      label: 'Полные победы сети над единым порядком',
      match: (j) => j.methods.net.s === 100 && j.methods.fixed.s < 100,
    },
    {
      key: 'fixed_full_over_net',
      label: 'Полные победы единого порядка над сетью',
      match: (j) => j.methods.fixed.s === 100 && j.methods.net.s < 100,
    },
    { key: 'consent', label: 'Требуется согласие (любой метод)', match: needsConsent },
  ];

  const FILTER_MAP = Object.fromEntries(FILTERS.map((f) => [f.key, f]));

  const state = {
    data: null,
    jobs: [],
    filtered: [],
    filterKey: 'all',
    cursor: 0,
    leftKey: 'base',
    rightKey: 'net',
    viewKey: 'entry',
    lightboxSide: null,
    houses: [],
  };

  const byId = (id) => document.getElementById(id);
  const fmt = (value) => Number(value.toFixed(1)).toLocaleString('ru-RU');
  const signed = (value) => (value > 0 ? '+' : '') + fmt(value);
  const houseOf = (job) => String(job.id).split('/')[0];

  function needsConsent(job) {
    return METHODS.some((m) => job.methods[m.key].outside > 0);
  }

  function svgFor(method, viewKey) {
    if (method.views && method.views[viewKey]) return method.views[viewKey];
    return method.svg;
  }

  function variantLabel(job) {
    const mat = MATERIAL_LABEL[job.material] ?? job.material ?? '';
    const parts = [`+${job.goal}%`];
    if (mat) parts.push(mat);
    if (job.locked) parts.push('только гостиные');
    return parts.join(' · ');
  }

  function compareVariants(a, b) {
    if (a.goal !== b.goal) return a.goal - b.goal;
    const matA = MATERIAL_ORDER[a.material] ?? 99;
    const matB = MATERIAL_ORDER[b.material] ?? 99;
    if (matA !== matB) return matA - matB;
    return Number(Boolean(a.locked)) - Number(Boolean(b.locked));
  }

  function makeEl(tag, text, className) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }

  function showError(message) {
    const banner = byId('error-banner');
    banner.textContent = message;
    banner.hidden = false;
    byId('controls-card').hidden = true;
    byId('job-card').hidden = true;
  }

  function validatePayload(payload) {
    if (!payload || !Array.isArray(payload.summary) || !Array.isArray(payload.jobs)) {
      throw new Error('Некорректный формат gallery.json: ожидаются массивы summary и jobs.');
    }
    if (payload.jobs.length === 0) {
      throw new Error('В gallery.json нет ни одного задания.');
    }
  }

  function populateMethodSelects() {
    for (const id of ['method-left', 'method-right']) {
      const sel = byId(id);
      sel.replaceChildren();
      for (const m of METHODS) sel.add(new Option(m.label, m.key));
    }
    byId('method-left').value = state.leftKey;
    byId('method-right').value = state.rightKey;
  }

  function renderSummary(summary) {
    const kpi = byId('kpi-strip');
    const tbody = byId('summary-body');
    kpi.replaceChildren();
    tbody.replaceChildren();

    for (const row of summary) {
      const item = makeEl('div', row.label, 'kpi-item');
      item.append(makeEl('strong', `${row.full} / ${row.total}`));
      kpi.append(item);

      const tr = makeEl('tr');
      tr.dataset.key = row.key;
      if (row.key === 'fixed') tr.className = 'row-control';
      const nameTd = makeEl('td');
      const btn = makeEl('button', row.label, 'row-button');
      btn.type = 'button';
      nameTd.append(btn);
      if (row.key === 'fixed') nameTd.append(makeEl('span', 'доп. проверка', 'row-tag'));
      tr.append(nameTd);

      const cells = [
        `${row.full} / ${row.total}`,
        String(row.consent),
        String(row.first),
        `${fmt(row.s)}%`,
        `${fmt(row.a)}%`,
        String(row.calls),
      ];
      for (const text of cells) tr.append(makeEl('td', text));
      tr.addEventListener('click', () => selectRightMethod(row.key));
      tbody.append(tr);
    }
  }

  function renderFilterControls() {
    const select = byId('filter-outcome');
    const chips = byId('filter-chips');
    select.replaceChildren();
    chips.replaceChildren();

    for (const f of FILTERS) {
      const count = state.jobs.filter(f.match).length;
      const label = `${f.label} (${count})`;
      select.add(new Option(label, f.key));

      const chip = makeEl('button', label, 'chip');
      chip.type = 'button';
      chip.dataset.filter = f.key;
      chip.setAttribute('aria-pressed', String(f.key === state.filterKey));
      chip.addEventListener('click', () => applyFilter(f.key));
      chips.append(chip);
    }
    select.value = state.filterKey;
  }

  function rebuildHouseOptions() {
    const houseSet = new Set(state.filtered.map(houseOf));
    state.houses = [...houseSet];
    const houseSel = byId('house-select');
    houseSel.replaceChildren();
    for (const h of state.houses) houseSel.add(new Option(h, h));
  }

  function rebuildVariantOptions(activeJob) {
    const variantSel = byId('variant-select');
    variantSel.replaceChildren();
    const house = houseOf(activeJob);
    const variants = state.filtered
      .filter((job) => houseOf(job) === house)
      .sort(compareVariants);
    for (const job of variants) {
      variantSel.add(new Option(variantLabel(job), job.id));
    }
    variantSel.value = activeJob.id;
  }

  function applyFilter(filterKey, preferredJobId = null) {
    state.filterKey = FILTER_MAP[filterKey] ? filterKey : 'all';
    state.filtered = state.jobs.filter(FILTER_MAP[state.filterKey].match);

    if (
      state.filterKey === 'net_full_over_fixed' ||
      state.filterKey === 'fixed_full_over_net'
    ) {
      state.leftKey = 'fixed';
      state.rightKey = 'net';
      byId('method-left').value = state.leftKey;
      byId('method-right').value = state.rightKey;
    }

    byId('filter-outcome').value = state.filterKey;
    for (const chip of byId('filter-chips').querySelectorAll('.chip')) {
      chip.setAttribute('aria-pressed', String(chip.dataset.filter === state.filterKey));
    }

    rebuildHouseOptions();
    if (preferredJobId) {
      const idx = state.filtered.findIndex((j) => j.id === preferredJobId);
      state.cursor = idx >= 0 ? idx : 0;
    } else {
      state.cursor = 0;
    }
    renderCurrent();
  }

  function selectRightMethod(key) {
    if (!METHOD_LABEL[key]) return;
    state.rightKey = key;
    byId('method-right').value = key;
    renderCurrent();
  }

  function syncViewButtons() {
    for (const btn of byId('view-switcher').querySelectorAll('button[data-view]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.view === state.viewKey));
    }
  }

  function applyQueryParams() {
    const params = new URLSearchParams(window.location.search);
    const left = params.get('left');
    const right = params.get('right');
    const view = params.get('view');
    if (left && METHOD_LABEL[left]) state.leftKey = left;
    if (right && METHOD_LABEL[right]) state.rightKey = right;
    if (view && VIEW_LABEL[view]) state.viewKey = view;
  }

  function setView(viewKey) {
    if (!VIEW_LABEL[viewKey]) return;
    state.viewKey = viewKey;
    syncViewButtons();
    renderCurrent();
    if (!byId('lightbox').hidden && state.lightboxSide) {
      openLightbox(state.lightboxSide);
    }
  }

  function setVerdictBadge(leftKey, rightKey, job) {
    const badge = byId('job-verdict');
    const leftS = job.methods[leftKey].s;
    const rightS = job.methods[rightKey].s;
    if (rightS > leftS) {
      badge.className = 'badge badge-win';
      badge.textContent = `Лидер по S — ${METHOD_LABEL[rightKey]}`;
    } else if (leftS > rightS) {
      badge.className = 'badge badge-loss';
      badge.textContent = `Лидер по S — ${METHOD_LABEL[leftKey]}`;
    } else {
      badge.className = 'badge badge-draw';
      badge.textContent = 'Ничья по S';
    }
  }

  function renderMetricCells(container, method) {
    container.replaceChildren();
    const entries = [
      ['S (свет и отделка)', `${fmt(method.s)}%`, false],
      ['A (рекомендации)', `${fmt(method.a)}%`, false],
      ['Отделка', `${fmt(method.finish)}%`, false],
      ['Прирост света', `${signed(method.gain)}%`, false],
      ['Освещённость', `${fmt(method.lux)} лк`, false],
      ['Другие комнаты', String(method.outside), method.outside > 0],
    ];
    for (const [label, value, warn] of entries) {
      const cell = makeEl('div', label, warn ? 'metric-cell metric-warn' : 'metric-cell');
      cell.append(makeEl('strong', value));
      container.append(cell);
    }
  }

  function renderAttempts(side, attempts) {
    const title = byId(`attempts-title-${side}`);
    const list = byId(`attempts-${side}`);
    list.replaceChildren();
    const items = Array.isArray(attempts) ? attempts : [];
    title.textContent = `Попытки и причины отказа (${items.length})`;
    if (items.length === 0) {
      list.append(makeEl('li', 'Записей о попытках нет.'));
      return;
    }
    for (const text of items) list.append(makeEl('li', text));
  }

  function renderPanel(side, methodKey, job) {
    const method = job.methods[methodKey];
    const url = svgFor(method, state.viewKey);
    const img = byId(`svg-${side}`);
    img.src = url;
    img.alt = `${METHOD_LABEL[methodKey]} — ${VIEW_LABEL[state.viewKey]} — ${job.id}`;

    byId(`open-${side}`).href = url;

    const consent = byId(`consent-${side}`);
    if (method.outside > 0) {
      consent.textContent = `Требуется согласие, затронуты другие комнаты (${method.outside}).`;
      consent.hidden = false;
    } else {
      consent.textContent = '';
      consent.hidden = true;
    }

    renderMetricCells(byId(`metrics-${side}`), method);
    byId(`action-${side}`).textContent = method.action;
    renderAttempts(side, method.attempts);
  }

  function highlightSummaryRows() {
    for (const tr of byId('summary-body').querySelectorAll('tr')) {
      tr.classList.toggle('active', tr.dataset.key === state.rightKey);
    }
  }

  function updateUrl(jobId) {
    const params = new URLSearchParams(window.location.search);
    params.set('left', state.leftKey);
    params.set('right', state.rightKey);
    params.set('view', state.viewKey);
    const target = `${window.location.pathname}?${params.toString()}#${encodeURIComponent(jobId)}`;
    const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    if (current !== target) {
      history.replaceState(null, '', target);
    }
  }

  function renderCurrent() {
    const total = state.filtered.length;
    byId('job-counter').textContent = total ? `${state.cursor + 1} / ${total}` : '0 / 0';
    byId('btn-prev').disabled = total <= 1;
    byId('btn-next').disabled = total <= 1;

    if (total === 0) {
      byId('job-card').hidden = true;
      byId('empty-state').hidden = false;
      return;
    }

    byId('empty-state').hidden = true;
    byId('job-card').hidden = false;

    const job = state.filtered[state.cursor];
    byId('job-id').textContent = job.id;
    byId('job-goal-badge').textContent = variantLabel(job);
    byId('job-request').textContent = job.request;
    const leftM = job.methods[state.leftKey];
    const rightM = job.methods[state.rightKey];
    byId('job-consent-badge').hidden = !(leftM.outside > 0 || rightM.outside > 0);
    byId('house-select').value = houseOf(job);
    rebuildVariantOptions(job);

    setVerdictBadge(state.leftKey, state.rightKey, job);

    byId('pair-diff').textContent =
      `Δ S ${signed(rightM.s - leftM.s)} п.п. · Δ A ${signed(rightM.a - leftM.a)} п.п.`;

    renderPanel('left', state.leftKey, job);
    renderPanel('right', state.rightKey, job);
    highlightSummaryRows();
    updateUrl(job.id);
  }

  function stepCursor(delta) {
    if (state.filtered.length <= 1) return;
    state.cursor = (state.cursor + delta + state.filtered.length) % state.filtered.length;
    renderCurrent();
  }

  function selectHouse(house) {
    const current = state.filtered[state.cursor];
    let idx = state.filtered.findIndex(
      (j) =>
        houseOf(j) === house &&
        j.goal === current?.goal &&
        j.material === current?.material &&
        Boolean(j.locked) === Boolean(current?.locked),
    );
    if (idx < 0) idx = state.filtered.findIndex((j) => houseOf(j) === house);
    if (idx >= 0) {
      state.cursor = idx;
      renderCurrent();
    }
  }

  function selectVariant(jobId) {
    const idx = state.filtered.findIndex((j) => j.id === jobId);
    if (idx >= 0) {
      state.cursor = idx;
      renderCurrent();
    }
  }

  function openLightbox(side) {
    const job = state.filtered[state.cursor];
    if (!job) return;
    state.lightboxSide = side;
    const methodKey = side === 'left' ? state.leftKey : state.rightKey;
    const method = job.methods[methodKey];
    const url = svgFor(method, state.viewKey);
    byId('lightbox-caption').textContent =
      `${job.id} · ${METHOD_LABEL[methodKey]} · ${VIEW_LABEL[state.viewKey]}`;
    byId('lightbox-img').src = url;
    byId('lightbox-img').alt = `${METHOD_LABEL[methodKey]} — ${VIEW_LABEL[state.viewKey]}`;
    byId('lightbox-open').href = url;
    byId('lightbox').hidden = false;
  }

  function closeLightbox() {
    state.lightboxSide = null;
    byId('lightbox').hidden = true;
  }

  function bindEvents() {
    byId('filter-outcome').addEventListener('change', (e) => applyFilter(e.target.value));
    byId('house-select').addEventListener('change', (e) => selectHouse(e.target.value));
    byId('variant-select').addEventListener('change', (e) => selectVariant(e.target.value));
    byId('btn-prev').addEventListener('click', () => stepCursor(-1));
    byId('btn-next').addEventListener('click', () => stepCursor(1));

    for (const btn of byId('view-switcher').querySelectorAll('button[data-view]')) {
      btn.addEventListener('click', () => setView(btn.dataset.view));
    }

    byId('method-left').addEventListener('change', (e) => {
      state.leftKey = e.target.value;
      renderCurrent();
    });
    byId('method-right').addEventListener('change', (e) => selectRightMethod(e.target.value));

    byId('zoom-left').addEventListener('click', () => openLightbox('left'));
    byId('zoom-right').addEventListener('click', () => openLightbox('right'));
    byId('lightbox-close').addEventListener('click', closeLightbox);
    byId('lightbox-backdrop').addEventListener('click', closeLightbox);

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !byId('lightbox').hidden) {
        closeLightbox();
        return;
      }
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
      if (e.key === 'ArrowLeft') stepCursor(-1);
      if (e.key === 'ArrowRight') stepCursor(1);
    });
  }

  function readInitialHash() {
    const raw = window.location.hash.replace(/^#/, '');
    return raw ? decodeURIComponent(raw) : null;
  }

  async function init() {
    applyQueryParams();
    bindEvents();
    populateMethodSelects();
    syncViewButtons();
    try {
      const response = await fetch('gallery.json');
      if (!response.ok) {
        throw new Error(`Не удалось загрузить gallery.json (HTTP ${response.status}).`);
      }
      const payload = await response.json();
      validatePayload(payload);
      state.data = payload;
      state.jobs = payload.jobs;
      byId('dataset-badge').textContent = `Заданий: ${state.jobs.length}`;
      renderSummary(payload.summary);
      renderFilterControls();
      applyFilter('all', readInitialHash());
    } catch (err) {
      byId('dataset-badge').textContent = 'Ошибка загрузки';
      showError(err instanceof Error ? err.message : String(err));
    }
  }

  init();
})();
