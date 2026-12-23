(() => {
  'use strict';

  const METHODS = [
    { key: 'base', label: 'Исходный дом' },
    { key: 'edit', label: 'Правки GF9.1' },
    { key: 'design', label: 'Раскладки GF10' },
    { key: 'axes', label: 'Размеры на прежних осях' },
  ];
  const VIEWS = [
    { key: 'entry', label: 'Вход' },
    { key: 'living', label: 'Гостиная' },
    { key: 'sheet', label: 'Лист целиком' },
  ];
  const MAT_ORDER = { plaster: 0, brick: 1, wood: 2 };
  const MAT_LABEL = { plaster: 'штукатурка', brick: 'кирпич', wood: 'дерево' };
  const METHOD_LABEL = Object.fromEntries(METHODS.map((m) => [m.key, m.label]));
  const VIEW_LABEL = Object.fromEntries(VIEWS.map((v) => [v.key, v.label]));

  const FILTERS = [
    { key: 'all', label: 'Все задания', match: () => true },
    { key: 'design_only', label: 'GF10 да, GF9.1 нет', pair: ['edit', 'design'], match: (j) => j.methods.design.full && !j.methods.edit.full },
    { key: 'edit_only', label: 'GF9.1 да, GF10 нет', pair: ['edit', 'design'], match: (j) => j.methods.edit.full && !j.methods.design.full },
    { key: 'both_full', label: 'GF9.1 и GF10 да', pair: ['edit', 'design'], match: (j) => j.methods.edit.full && j.methods.design.full },
    { key: 'both_fail', label: 'GF9.1 и GF10 нет', pair: ['edit', 'design'], match: (j) => !j.methods.edit.full && !j.methods.design.full },
    { key: 'design_no_consent', label: 'GF10 без согласования', pair: ['edit', 'design'], match: (j) => j.methods.design.full && j.methods.design.outside === 0 },
  ];
  const FILTER_MAP = Object.fromEntries(FILTERS.map((f) => [f.key, f]));

  const state = {
    jobs: [],
    filtered: [],
    filterKey: 'all',
    cursor: 0,
    leftKey: 'edit',
    rightKey: 'design',
    viewKey: 'entry',
    lbSide: null,
  };

  const $ = (id) => document.getElementById(id);
  const fmt = (v) => Number(v.toFixed(1)).toLocaleString('ru-RU');
  const signed = (v) => (v > 0 ? '+' : '') + fmt(v);
  const houseOf = (job) => String(job.id).split('/')[0];
  const svgOf = (m, view) => (m.views && m.views[view]) || m.views?.sheet || '';

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function variantText(job) {
    const parts = [`+${job.goal}%`];
    if (job.material) parts.push(MAT_LABEL[job.material] ?? job.material);
    return parts.join(' · ');
  }

  function sortVariants(a, b) {
    if (a.goal !== b.goal) return a.goal - b.goal;
    return (MAT_ORDER[a.material] ?? 99) - (MAT_ORDER[b.material] ?? 99);
  }

  function readQuery() {
    const params = new URLSearchParams(window.location.search);
    const left = params.get('left');
    const right = params.get('right');
    const view = params.get('view');
    if (left && METHOD_LABEL[left]) state.leftKey = left;
    if (right && METHOD_LABEL[right]) state.rightKey = right;
    if (view && VIEW_LABEL[view]) state.viewKey = view;
  }

  function writeUrl(jobId) {
    const params = new URLSearchParams(window.location.search);
    params.set('left', state.leftKey);
    params.set('right', state.rightKey);
    params.set('view', state.viewKey);
    const target = `${window.location.pathname}?${params.toString()}#${encodeURIComponent(jobId)}`;
    if (`${window.location.pathname}${window.location.search}${window.location.hash}` !== target) {
      try {
        history.replaceState(null, '', target);
      } catch {
        // file:// origins may restrict history.replaceState; keep UI functional
      }
    }
  }

  function syncViewBtns() {
    for (const btn of $('view-switcher').querySelectorAll('button[data-view]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.view === state.viewKey));
    }
  }

  function renderSummary(summary) {
    const kpi = $('kpi-row');
    const tbody = $('summary-body');
    kpi.replaceChildren();
    tbody.replaceChildren();
    for (const row of summary) {
      const box = el('div', row.label, 'kpi');
      box.append(el('strong', `${row.full} / ${row.total}`));
      kpi.append(box);

      const tr = el('tr');
      tr.dataset.key = row.key;
      const tdName = el('td');
      const btn = el('button', row.label, 'row-button');
      btn.type = 'button';
      tdName.append(btn);
      tr.append(tdName);
      tr.append(el('td', `${row.full} / ${row.total}`));
      tr.append(el('td', String(row.consent)));
      tr.addEventListener('click', () => {
        state.rightKey = row.key;
        $('method-right').value = row.key;
        renderCurrent();
      });
      tbody.append(tr);
    }
  }

  function renderFilters() {
    const sel = $('filter-outcome');
    const chips = $('chips');
    sel.replaceChildren();
    chips.replaceChildren();
    for (const f of FILTERS) {
      const count = state.jobs.filter(f.match).length;
      const text = `${f.label} (${count})`;
      sel.add(new Option(text, f.key));
      const chip = el('button', text, 'chip');
      chip.type = 'button';
      chip.dataset.filter = f.key;
      chip.setAttribute('aria-pressed', String(f.key === state.filterKey));
      chip.addEventListener('click', () => applyFilter(f.key));
      chips.append(chip);
    }
    sel.value = state.filterKey;
  }

  function rebuildHouses() {
    const sel = $('house-select');
    sel.replaceChildren();
    for (const h of new Set(state.filtered.map(houseOf))) sel.add(new Option(h, h));
  }

  function rebuildVariants(job) {
    const sel = $('variant-select');
    sel.replaceChildren();
    const house = houseOf(job);
    const list = state.filtered.filter((j) => houseOf(j) === house).sort(sortVariants);
    for (const item of list) sel.add(new Option(variantText(item), item.id));
    sel.value = job.id;
  }

  function applyFilter(key, preferredId = null) {
    const cfg = FILTER_MAP[key] ? FILTER_MAP[key] : FILTER_MAP.all;
    state.filterKey = cfg.key;
    state.filtered = state.jobs.filter(cfg.match);
    if (cfg.pair) {
      [state.leftKey, state.rightKey] = cfg.pair;
      $('method-left').value = state.leftKey;
      $('method-right').value = state.rightKey;
    }
    $('filter-outcome').value = state.filterKey;
    for (const chip of $('chips').querySelectorAll('.chip')) {
      chip.setAttribute('aria-pressed', String(chip.dataset.filter === state.filterKey));
    }
    rebuildHouses();
    const idx = preferredId ? state.filtered.findIndex((j) => j.id === preferredId) : -1;
    state.cursor = idx >= 0 ? idx : 0;
    renderCurrent();
  }

  function renderPanel(side, methodKey, job) {
    const m = job.methods[methodKey];
    const url = svgOf(m, state.viewKey);
    const img = $(`svg-${side}`);
    img.src = url;
    img.alt = `${METHOD_LABEL[methodKey]} — ${VIEW_LABEL[state.viewKey]} — ${job.id}`;
    $(`open-${side}`).href = url;

    const metrics = $(`metrics-${side}`);
    metrics.replaceChildren();
    for (const [label, val, cls] of [
      ['Выполнено', m.full ? 'Да' : 'Нет', m.full ? 'metric metric-ok' : 'metric'],
      ['Прирост', `${signed(m.gain)}%`, 'metric'],
      ['Отделка', `${fmt(m.finish)}%`, 'metric'],
      ['Окна', String(m.windows), 'metric'],
      ['Другие комн.', String(m.outside), m.outside > 0 ? 'metric metric-warn' : 'metric'],
    ]) {
      const cell = el('div', label, cls);
      cell.append(el('strong', val));
      metrics.append(cell);
    }

    const warn = $(`consent-${side}`);
    warn.hidden = !(m.outside > 0);
    warn.textContent = m.outside > 0 ? `Требуется согласие, затронуты другие комнаты (${m.outside}).` : '';
    $(`action-${side}`).textContent = m.action;
  }

  function renderVerdict(leftM, rightM) {
    const badge = $('job-verdict');
    if (rightM.full && !leftM.full) {
      badge.className = 'pill pill-win';
      badge.textContent = `Выполнил только ${METHOD_LABEL[state.rightKey]}`;
    } else if (leftM.full && !rightM.full) {
      badge.className = 'pill pill-loss';
      badge.textContent = `Выполнил только ${METHOD_LABEL[state.leftKey]}`;
    } else if (leftM.full && rightM.full) {
      badge.className = 'pill pill-win';
      badge.textContent = 'Обе стороны выполнили';
    } else {
      badge.className = 'pill';
      badge.textContent = 'Ни одна сторона не выполнила';
    }
  }

  function renderCurrent() {
    const total = state.filtered.length;
    $('job-counter').textContent = total ? `${state.cursor + 1} / ${total}` : '0 / 0';
    $('btn-prev').disabled = total <= 1;
    $('btn-next').disabled = total <= 1;
    $('empty-box').hidden = total > 0;
    $('job-box').hidden = total === 0;
    if (!total) return;

    const job = state.filtered[state.cursor];
    const leftM = job.methods[state.leftKey];
    const rightM = job.methods[state.rightKey];
    $('job-id').textContent = job.id;
    $('job-variant').textContent = variantText(job);
    $('job-request').textContent = job.request;
    $('job-consent').hidden = !(leftM.outside > 0 || rightM.outside > 0);
    $('house-select').value = houseOf(job);
    rebuildVariants(job);
    renderVerdict(leftM, rightM);
    renderPanel('left', state.leftKey, job);
    renderPanel('right', state.rightKey, job);
    for (const tr of $('summary-body').querySelectorAll('tr')) {
      tr.classList.toggle('active', tr.dataset.key === state.rightKey);
    }
    writeUrl(job.id);
  }

  function openLightbox(side) {
    const job = state.filtered[state.cursor];
    if (!job) return;
    state.lbSide = side;
    const key = side === 'left' ? state.leftKey : state.rightKey;
    const url = svgOf(job.methods[key], state.viewKey);
    $('lightbox-caption').textContent = `${job.id} · ${METHOD_LABEL[key]} · ${VIEW_LABEL[state.viewKey]}`;
    $('lightbox-img').src = url;
    $('lightbox-open').href = url;
    $('lightbox').hidden = false;
  }

  function step(delta) {
    if (state.filtered.length <= 1) return;
    state.cursor = (state.cursor + delta + state.filtered.length) % state.filtered.length;
    renderCurrent();
  }

  function bindEvents() {
    $('filter-outcome').addEventListener('change', (e) => applyFilter(e.target.value));
    $('house-select').addEventListener('change', (e) => {
      const cur = state.filtered[state.cursor];
      let idx = state.filtered.findIndex((j) => houseOf(j) === e.target.value && j.goal === cur?.goal && j.material === cur?.material);
      if (idx < 0) idx = state.filtered.findIndex((j) => houseOf(j) === e.target.value);
      if (idx >= 0) { state.cursor = idx; renderCurrent(); }
    });
    $('variant-select').addEventListener('change', (e) => {
      const idx = state.filtered.findIndex((j) => j.id === e.target.value);
      if (idx >= 0) { state.cursor = idx; renderCurrent(); }
    });
    $('btn-prev').addEventListener('click', () => step(-1));
    $('btn-next').addEventListener('click', () => step(1));
    $('method-left').addEventListener('change', (e) => { state.leftKey = e.target.value; renderCurrent(); });
    $('method-right').addEventListener('change', (e) => { state.rightKey = e.target.value; renderCurrent(); });
    for (const btn of $('view-switcher').querySelectorAll('button[data-view]')) {
      btn.addEventListener('click', () => {
        state.viewKey = btn.dataset.view;
        syncViewBtns();
        renderCurrent();
        if (!$('lightbox').hidden && state.lbSide) openLightbox(state.lbSide);
      });
    }
    $('zoom-left').addEventListener('click', () => openLightbox('left'));
    $('zoom-right').addEventListener('click', () => openLightbox('right'));
    $('lightbox-close').addEventListener('click', () => { state.lbSide = null; $('lightbox').hidden = true; });
    $('lightbox-bg').addEventListener('click', () => { state.lbSide = null; $('lightbox').hidden = true; });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !$('lightbox').hidden) { state.lbSide = null; $('lightbox').hidden = true; return; }
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
      if (e.key === 'ArrowLeft') step(-1);
      if (e.key === 'ArrowRight') step(1);
    });
  }

  async function init() {
    readQuery();
    for (const id of ['method-left', 'method-right']) {
      for (const m of METHODS) $(id).add(new Option(m.label, m.key));
    }
    $('method-left').value = state.leftKey;
    $('method-right').value = state.rightKey;
    syncViewBtns();
    bindEvents();
    try {
      let data = globalThis.GF10_DATA;
      if (!data) {
        const res = await fetch('gallery.json');
        if (!res.ok) throw new Error(`Не удалось загрузить gallery.json (HTTP ${res.status}).`);
        data = await res.json();
      }
      if (!data || !Array.isArray(data.summary) || !Array.isArray(data.jobs) || !data.jobs.length) {
        throw new Error('Некорректный или пустой gallery.json.');
      }
      state.jobs = data.jobs;
      const houseCount = new Set(state.jobs.map(houseOf)).size;
      $('dataset-meta').textContent = `Синтетическая выборка, ${houseCount} домов и ${state.jobs.length} запросов · предел каталога, не рейтинг сетей`;
      renderSummary(data.summary);
      renderFilters();
      const rawHash = window.location.hash.replace(/^#/, '');
      applyFilter('all', rawHash ? decodeURIComponent(rawHash) : null);
    } catch (err) {
      $('dataset-meta').textContent = 'Ошибка загрузки';
      $('error-box').textContent = err instanceof Error ? err.message : String(err);
      $('error-box').hidden = false;
      $('toolbar').hidden = true;
      $('job-box').hidden = true;
    }
  }

  init();
})();
