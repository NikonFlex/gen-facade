(() => {
  'use strict';

  const KIND_INFO = {
    pair: { label: 'Допустимая пара', cls: 'pill pill-ok', note: 'Найдены хотя бы две разные допустимые схемы окон.' },
    single: { label: 'Один вариант', cls: 'pill pill-warn', note: 'Нет второй отличающейся допустимой схемы.' },
    none: { label: 'Ни одного', cls: 'pill pill-bad', note: 'Ни одна схема не прошла проверку допуска.' },
  };
  const SERIES_ORDER = ['level', 'primary'];
  const SERIES_LABEL = {
    level: 'Единый верх · GF11.1',
    primary: 'Исходный опыт · GF11',
  };
  const SPLIT_LABEL = { main: 'Основной', repeat: 'Повтор' };
  const VIEW_LABEL = { wall: 'Стена', sheet: 'Лист целиком' };

  const state = {
    allHouses: [],
    series: 'primary',
    seriesHouses: [],
    filtered: [],
    kindFilter: 'all',
    splitFilter: 'all',
    cursor: 0,
    viewKey: 'wall',
    mode: 'pair',
    lbSide: null,
  };

  const $ = (id) => document.getElementById(id);
  const fmt = (v) => Number(v.toFixed(1)).toLocaleString('ru-RU');
  const seriesOf = (house) => (house.series === 'level' ? 'level' : 'primary');

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function writeUrl(houseId) {
    const params = new URLSearchParams(window.location.search);
    if (state.mode === 'before') {
      params.set('mode', 'before');
    } else {
      params.delete('mode');
    }
    const qs = params.toString();
    const target = `${window.location.pathname}${qs ? `?${qs}` : ''}#${encodeURIComponent(houseId)}`;
    if (`${window.location.pathname}${window.location.search}${window.location.hash}` !== target) {
      try {
        history.replaceState(null, '', target);
      } catch {
        // file:// origins may restrict history.replaceState; keep UI functional
      }
    }
  }

  function syncSeriesButtons() {
    for (const btn of $('series-switcher').querySelectorAll('button[data-series]')) {
      const key = btn.dataset.series;
      const count = state.allHouses.filter((h) => seriesOf(h) === key).length;
      btn.textContent = `${SERIES_LABEL[key]} (${count})`;
      btn.disabled = count === 0;
      btn.setAttribute('aria-pressed', String(key === state.series));
    }
  }

  function syncModeButtons() {
    for (const btn of $('mode-switcher').querySelectorAll('button[data-mode]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.mode === state.mode));
    }
  }

  function renderKpis(houses) {
    $('kpi-total').textContent = String(houses.length);
    $('kpi-pair').textContent = String(houses.filter((h) => h.kind === 'pair').length);
    $('kpi-single').textContent = String(houses.filter((h) => h.kind === 'single').length);
    $('kpi-none').textContent = String(houses.filter((h) => h.kind === 'none').length);
  }

  function renderFilterOptions(houses) {
    const kindSel = $('filter-kind');
    kindSel.replaceChildren();
    for (const [key, label] of [
      ['all', `Все (${houses.length})`],
      ['pair', `Допустимая пара (${houses.filter((h) => h.kind === 'pair').length})`],
      ['trade', `Выбор с компромиссом (${houses.filter((h) => h.trade === true).length})`],
      ['single', `Один вариант (${houses.filter((h) => h.kind === 'single').length})`],
      ['none', `Ни одного (${houses.filter((h) => h.kind === 'none').length})`],
    ]) {
      kindSel.add(new Option(label, key));
    }
    kindSel.value = state.kindFilter;

    const splitSel = $('filter-split');
    splitSel.replaceChildren();
    for (const [key, label] of [
      ['all', `Все наборы (${houses.length})`],
      ['main', `Основной (${houses.filter((h) => h.split === 'main').length})`],
      ['repeat', `Повтор (${houses.filter((h) => h.split === 'repeat').length})`],
    ]) {
      splitSel.add(new Option(label, key));
    }
    splitSel.value = state.splitFilter;
  }

  function rebuildHouses() {
    const sel = $('house-select');
    sel.replaceChildren();
    for (const h of state.filtered) {
      const kLabel = KIND_INFO[h.kind]?.label ?? h.kind;
      sel.add(new Option(`${h.id} · ${kLabel}`, h.id));
    }
  }

  function applySeries(seriesKey, preferredId = null) {
    state.series = SERIES_ORDER.includes(seriesKey) ? seriesKey : 'primary';
    state.seriesHouses = state.allHouses.filter((h) => seriesOf(h) === state.series);
    state.kindFilter = 'all';
    state.splitFilter = 'all';
    syncSeriesButtons();
    renderKpis(state.seriesHouses);
    renderFilterOptions(state.seriesHouses);
    applyFilters(preferredId);
  }

  function matchesKind(house, filterKey) {
    if (filterKey === 'all') return true;
    if (filterKey === 'trade') return house.trade === true;
    return house.kind === filterKey;
  }

  function applyFilters(preferredId = null) {
    state.filtered = state.seriesHouses.filter(
      (h) =>
        matchesKind(h, state.kindFilter) &&
        (state.splitFilter === 'all' || h.split === state.splitFilter),
    );
    rebuildHouses();
    const idx = preferredId ? state.filtered.findIndex((h) => h.id === preferredId) : -1;
    state.cursor = idx >= 0 ? idx : 0;
    renderCurrent();
  }

  function navigateToId(rawId) {
    const house = state.allHouses.find((h) => h.id === rawId);
    if (!house) return false;
    const targetSeries = seriesOf(house);
    if (targetSeries !== state.series) {
      applySeries(targetSeries, house.id);
      return true;
    }
    const existingIdx = state.filtered.findIndex((h) => h.id === house.id);
    if (existingIdx >= 0) {
      state.cursor = existingIdx;
      renderCurrent();
      return true;
    }
    state.kindFilter = 'all';
    state.splitFilter = 'all';
    renderFilterOptions(state.seriesHouses);
    applyFilters(house.id);
    return true;
  }

  function activeCards(house) {
    const inCompare = state.mode === 'before' && Boolean(house.compare);
    if (inCompare) {
      return {
        inCompare: true,
        leftTitle: 'До выравнивания',
        rightTitle: 'После выравнивания',
        leftCard: house.compare.left,
        rightCard: house.compare.right,
      };
    }
    return {
      inCompare: false,
      leftTitle: 'Вариант A',
      rightTitle: 'Вариант B',
      leftCard: house.left,
      rightCard: house.right,
    };
  }

  function renderMetrics(side, card) {
    const metrics = $(`metrics-${side}`);
    metrics.replaceChildren();
    if (!card) return;
    for (const [label, val] of [
      ['Окна', String(card.windows)],
      ['Гостиная мин.', `${fmt(card.living)} лк`],
      ['Другие мин.', `${fmt(card.other)} лк`],
      ['Лучи макс.', String(card.rays)],
    ]) {
      const cell = el('div', label, 'metric');
      cell.append(el('strong', val));
      metrics.append(cell);
    }
  }

  function renderVisibility(side, count) {
    const dense = $(`dense-${side}`);
    const present = Number.isInteger(count);
    const over = present && count > 47;
    dense.hidden = !present;
    dense.classList.toggle('dense-warn', over);
    dense.textContent = present ? `Число точек с обзором спальни — ${count} из 201.` : '';
    if (over) dense.textContent += ' При более частой проверке превышен порог видимости.';
  }

  function renderDrawing(side, card, houseId, title) {
    const img = $(`svg-${side}`);
    const url = card?.views?.[state.viewKey] || card?.views?.sheet;
    img.hidden = !url;
    if (url) img.src = url;
    else img.removeAttribute('src');
    img.alt = `${houseId} — ${title} — ${VIEW_LABEL[state.viewKey]}`;
    $(`empty-${side}`).hidden = Boolean(url);
    $(`zoom-${side}`).disabled = !url;
    const link = $(`open-${side}`);
    link.href = url || '#';
    link.classList.toggle('is-disabled', !url);
  }

  function renderCard(side, card, houseId, title) {
    $(`title-${side}`).textContent = title;
    renderDrawing(side, card, houseId, title);
    renderMetrics(side, card);
    renderVisibility(side, card?.denseRays);
    const status = $(`status-${side}`);
    status.className = card?.ok ? 'pill pill-ok' : 'pill pill-bad';
    status.textContent = !card ? 'Нет схемы' : card.ok ? 'Допущено' : 'Не допущено';
    const reason = $(`reason-${side}`);
    reason.textContent = card?.reason || (card && !card.ok ? 'Схема не прошла проверку допуска.' : '');
    reason.hidden = !reason.textContent;
    $(`action-${side}`).textContent = card?.action || '';
  }

  function renderCurrent() {
    const total = state.filtered.length;
    $('counter').textContent = total ? `${state.cursor + 1} / ${total}` : '0 / 0';
    $('btn-prev').disabled = total <= 1;
    $('btn-next').disabled = total <= 1;
    $('empty-box').hidden = total > 0;
    $('house-box').hidden = total === 0;
    if (!total) return;

    renderHouse(state.filtered[state.cursor]);
  }

  function renderHouse(house) {
    const hasCompare = Boolean(house.compare);
    $('mode-switcher').hidden = !hasCompare;
    if (!hasCompare && state.mode === 'before') state.mode = 'pair';
    syncModeButtons();

    const { inCompare, leftTitle, rightTitle, leftCard, rightCard } = activeCards(house);
    const kind = KIND_INFO[house.kind] ?? { label: house.kind, cls: 'pill', note: '' };
    $('house-id').textContent = house.id;
    $('house-split').textContent = SPLIT_LABEL[house.split] ?? house.split;
    $('house-kind').className = kind.cls;
    $('house-kind').textContent = kind.label;
    $('house-counts').textContent = inCompare
      ? 'Одна схема до и после'
      : `Допустимых ${house.valid} из ${house.count}`;
    $('house-note').textContent = inCompare
      ? house.compare.note || ''
      : [kind.note, house.note].filter(Boolean).join(' ');
    $('house-select').value = house.id;

    renderCard('left', leftCard, house.id, leftTitle);
    renderCard('right', rightCard, house.id, rightTitle);
    writeUrl(house.id);
  }

  function openLightbox(side) {
    const house = state.filtered[state.cursor];
    if (!house) return;
    const { leftTitle, rightTitle, leftCard, rightCard } = activeCards(house);
    const card = side === 'left' ? leftCard : rightCard;
    const title = side === 'left' ? leftTitle : rightTitle;
    if (!card) return;
    state.lbSide = side;
    const url = (card.views && card.views[state.viewKey]) || card.views?.sheet || '';
    if (!url) return;
    $('lightbox-caption').textContent = `${house.id} · ${title} · ${VIEW_LABEL[state.viewKey]}`;
    $('lightbox-img').src = url;
    $('lightbox-open').href = url;
    $('lightbox').hidden = false;
  }

  function syncViewBtns() {
    for (const btn of $('view-switcher').querySelectorAll('button[data-view]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.view === state.viewKey));
    }
  }

  function step(delta) {
    if (state.filtered.length <= 1) return;
    state.cursor = (state.cursor + delta + state.filtered.length) % state.filtered.length;
    renderCurrent();
  }

  function bindNavigation() {
    for (const btn of $('series-switcher').querySelectorAll('button[data-series]')) {
      btn.addEventListener('click', () => applySeries(btn.dataset.series));
    }
    for (const btn of $('mode-switcher').querySelectorAll('button[data-mode]')) {
      btn.addEventListener('click', () => {
        state.mode = btn.dataset.mode === 'before' ? 'before' : 'pair';
        syncModeButtons();
        renderCurrent();
      });
    }
    $('filter-kind').addEventListener('change', (e) => {
      state.kindFilter = e.target.value;
      applyFilters();
    });
    $('filter-split').addEventListener('change', (e) => {
      state.splitFilter = e.target.value;
      applyFilters();
    });
    $('house-select').addEventListener('change', (e) => {
      const idx = state.filtered.findIndex((h) => h.id === e.target.value);
      if (idx >= 0) {
        state.cursor = idx;
        renderCurrent();
      }
    });
    $('btn-prev').addEventListener('click', () => step(-1));
    $('btn-next').addEventListener('click', () => step(1));
  }

  function closeLightbox() {
    state.lbSide = null;
    $('lightbox').hidden = true;
  }

  function bindEvents() {
    bindNavigation();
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
    $('lightbox-close').addEventListener('click', closeLightbox);
    $('lightbox-bg').addEventListener('click', closeLightbox);
    window.addEventListener('hashchange', () => {
      const raw = window.location.hash.replace(/^#/, '');
      if (raw) navigateToId(decodeURIComponent(raw));
    });
    document.addEventListener('keydown', (e) => {
      if (!$('lightbox').hidden) {
        if (e.key === 'Escape') closeLightbox();
        return;
      }
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
      if (e.key === 'ArrowLeft') step(-1);
      if (e.key === 'ArrowRight') step(1);
    });
  }

  function init() {
    $('download-zip').hidden = window.location.protocol === 'file:';
    const params = new URLSearchParams(window.location.search);
    if (params.get('mode') === 'before') state.mode = 'before';
    syncViewBtns();
    syncModeButtons();
    bindEvents();
    const data = globalThis.GF11_DATA;
    if (!data || !Array.isArray(data.houses) || !data.houses.length) {
      $('brief').textContent = 'Ошибка загрузки';
      $('error-box').textContent = 'Данные gallery-data.js не загружены или пусты.';
      $('error-box').hidden = false;
      $('series-bar').hidden = true;
      $('toolbar').hidden = true;
      $('house-box').hidden = true;
      return;
    }
    $('brief').textContent = data.brief || '';
    state.allHouses = data.houses;

    const rawHash = window.location.hash.replace(/^#/, '');
    const initialId = rawHash ? decodeURIComponent(rawHash) : null;
    const hashHouse = initialId ? state.allHouses.find((h) => h.id === initialId) : null;
    const hasLevel = state.allHouses.some((h) => seriesOf(h) === 'level');
    const initialSeries = hashHouse ? seriesOf(hashHouse) : hasLevel ? 'level' : 'primary';
    applySeries(initialSeries, hashHouse ? hashHouse.id : null);
  }

  init();
})();
