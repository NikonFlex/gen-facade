import { attachOrbit, closeOrbit } from './orbit.mjs';
const fields = {
  primary: { style: 'Стиль', floors: 'Этажность', plan: 'План', roof: 'Крыша' },
  extra: { material: 'Материал', plot: 'Участок', garden: 'Двор', grade: 'Рельеф' },
};
const terrain = { '-1': 'Спуск к саду', 0: 'Ровный', 1: 'Подъём к саду' };
const floors = n => n === 1 ? '1 этаж' : n + ' этажа';
const captions = {
  style: p => p.label,
  floors: p => floors(p.floors),
  grade: p => terrain[p.grade],
};

export function describe(p) {
  return [p.width, p.depth].map(n => n.toLocaleString('ru-RU')).join(' × ') + ' м · ' + floors(p.floors);
}

export function filterOptions(projects, key) {
  const values = new Map(projects.map(p => [String(p[key]), captions[key]?.(p) ?? p[key]]));
  return new Map([...values].sort((a, b) => String(a[1]).localeCompare(String(b[1]), 'ru')));
}

export function filterProjects(projects, filters) {
  const active = Object.entries(filters).filter(([, value]) => value !== '');
  return projects.filter(p => active.every(([key, value]) => String(p[key]) === value));
}

const find = selector => document.querySelector(selector);

function card(p, index) {
  const link = find('template').content.firstElementChild.cloneNode(true);
  link.href = p.href;
  attachOrbit(link);
  const image = link.querySelector('img');
  image.onerror = () => image.replaceWith('Превью недоступно');
  image.src = p.image;
  link.querySelector('.number').textContent = '№ ' + String(index + 1).padStart(3, '0');
  link.querySelector('h2').textContent = p.label;
  link.querySelector('.dimensions').textContent = describe(p);
  link.querySelector('.house').textContent = [p.plan, p.roof, p.material, 'Проёмов ' + p.openings].join(' · ');
  link.querySelector('.site').textContent = [p.plot, p.garden, terrain[p.grade]].join(' · ');
  if (p.hits) {
    const details = document.createElement('p');
    details.textContent = 'Выпуски стока · ' + p.outlets + '  /  Применено деталей · ' + p.applied.length;
    link.append(details);
  }
  return link;
}

function addFilters(projects, params) {
  for (const [group, names] of Object.entries(fields)) {
    for (const [key, name] of Object.entries(names)) {
      const label = document.createElement('label');
      const select = document.createElement('select');
      select.name = key;
      select.add(new Option('Все', ''));
      for (const [value, text] of filterOptions(projects, key)) select.add(new Option(text, value));
      select.value = params.get(key) ?? '';
      if (select.selectedIndex < 0) select.selectedIndex = 0;
      label.append(name, select);
      find('#' + group).append(label);
    }
  }
  find('details').open = [...find('#extra').querySelectorAll('select')].some(s => s.value);
}

function saveFilters(filters) {
  const url = new URL(location.href);
  for (const [key, value] of Object.entries(filters)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  history.replaceState(null, '', url);
}

function show(projects) {
  if (projects[0].hits) {
    find('.stage').textContent = 'Исследовательская серия · Автоматический отбор 3.1';
    const compare = document.createElement('a');
    compare.href = '../compare/?block=2';
    compare.textContent = 'Сравнение';
    find('nav a:nth-child(2)').replaceWith(compare);
  }
  const form = find('form');
  const links = new Map(projects.map((p, index) => [p, card(p, index)]));
  addFilters(projects, new URLSearchParams(location.search));
  find('#summary').textContent = 'Проектов — ' + projects.length + ' · Стилей — ' + filterOptions(projects, 'style').size;
  form.hidden = false;

  function update() {
    closeOrbit();
    const filters = Object.fromEntries(new FormData(form));
    const matches = filterProjects(projects, filters);
    saveFilters(filters);
    const count = Object.keys(fields.extra).filter(key => filters[key]).length;
    find('summary').textContent = 'Ещё фильтры' + (count ? ' · ' + count : '');
    find('button').disabled = !Object.values(filters).some(Boolean);
    find('section').replaceChildren(...matches.map(p => links.get(p)));
    find('.bar span').hidden = !matches.length;
    find('[role=status]').textContent = matches.length
      ? 'Показано ' + matches.length + ' из ' + projects.length
      : 'Совпадений нет. Измените или сбросьте фильтры.';
  }
  form.onchange = update;
  find('button').onclick = () => {
    form.reset();
    update();
  };
  update();
}

async function start() {
  const status = find('[role=status]');
  try {
    const response = await fetch('./projects.json', { signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new Error(response.statusText);
    const projects = await response.json();
    if (!Array.isArray(projects)) throw new TypeError('Ожидался список проектов');
    if (projects.length) show(projects);
    else status.textContent = 'В каталоге пока нет проектов.';
  } catch (error) {
    console.error(error);
    status.textContent = 'Не удалось загрузить каталог. ';
    const retry = document.createElement('a');
    retry.href = location.href;
    retry.textContent = 'Повторить';
    status.append(retry);
  }
}

if (typeof document !== 'undefined') start();
