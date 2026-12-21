const $ = id => document.getElementById(id);
const buttons = id => Array.from($(id).querySelectorAll('button'));
const source = $('source');
const catalog = new Map();
const decimal = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2});
const formats = {
  yaml: record => record.yaml,
  compact: record => record.compact,
  project: record => JSON.stringify(record.project, null, 2),
};
let format = 'yaml', current, previous, selected, busy = false;

function message(text, state = 'ok') {
  $('status').textContent = text;
  $('status').dataset.state = state;
  $('status').scrollTop = 0;
  source.setAttribute('aria-invalid', String(state === 'error' && changed()));
}
function changed() {
  return !!current && source.value !== formats[format](current);
}
function controls() {
  const block = changed() || busy;
  $('examples').disabled = $('restart').disabled = busy || !current;
  $('upload').disabled = $('apply').disabled = busy;
  $('undo').disabled = busy || (!previous && !changed());
  $('undo').textContent = changed() ? 'Сбросить правки' : 'Отменить сборку';
  for (const id of ['terrain','neighbours','formats']) {
    for (const button of buttons(id)) button.disabled = block;
  }
  source.readOnly = busy;
}
async function request(path, data) {
  const init = data ? {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(data),
  } : {};
  const response = await fetch(path, {...init, cache: 'no-store', signal: AbortSignal.timeout(45000)});
  const value = await response.json();
  if (!response.ok || value.error) throw Error(value.error || 'Ошибка сервера HTTP '+response.status);
  return value;
}
function explain(error) {
  if (error.name === 'TimeoutError') return 'Сервер не ответил вовремя. Повторите попытку.';
  if (error instanceof SyntaxError) return 'Не удалось прочитать ответ сервера.';
  if (error instanceof TypeError) return 'Не удалось получить данные. Проверьте соединение.';
  return error.message;
}

// The studio supplies an absolute orbit offset from its saved camera. It never writes the draft.
const viewport = $('viewport');
let orbit, drag;
function screen(text, loading = false, retry = false) {
  $('overlay').hidden = !text;
  $('sceneState').textContent = text;
  $('spinner').hidden = !loading;
  $('camera').hidden = !!text;
  $('reopen').hidden = !retry;
  viewport.tabIndex = text ? -1 : 0;
}
function stop() {
  if (orbit) {
    clearTimeout(orbit.timer);
    cancelAnimationFrame(orbit.tick);
  }
  orbit = drag = undefined;
  viewport.replaceChildren();
}
function render() {
  const view = orbit;
  if (!view?.draw || view.tick) return;
  view.tick = requestAnimationFrame(() => {
    view.tick = 0;
    try {
      view.draw(view.x, view.y);
      if (orbit === view) screen('');
    } catch { view.fail(); }
  });
}
function start() {
  stop();
  if (current.observed.mode === 'input') {
    screen('Здесь заданы только параметры генератора. Для просмотра в 3D выберите проект студии с садом.');
    return;
  }
  if (current.observed.mode === 'site') {
    screen('Здесь нет активного сада. Откройте проект в студии, чтобы посмотреть дом и схему участка.');
    return;
  }
  screen('Студия собирает сцену…', true);
  const frame = document.createElement('iframe');
  const view = orbit = {x: 0, y: 0, tick: 0};
  view.fail = () => {
    if (orbit !== view) return;
    stop();
    screen('Не удалось показать 3D. Можно открыть проект в студии.', false, true);
  };
  view.timer = setTimeout(view.fail, 45000);
  frame.addEventListener('orbiterror', view.fail);
  frame.addEventListener('orbitready', event => {
    if (orbit !== view) return;
    clearTimeout(view.timer);
    if (typeof event.detail !== 'function') return view.fail();
    view.draw = event.detail;
    render();
  });
  const url = new URL($('studio').href);
  url.search = '?orbit';
  frame.tabIndex = -1;
  frame.title = 'Проект GenFacade в студии 3D';
  frame.src = url.href;
  viewport.append(frame);
}
function rotate(dx,dy) {
  if (!orbit?.draw) return;
  orbit.x += dx;
  const initial = current.project.camera[1];
  orbit.y = Math.max(.07-initial, Math.min(1.48-initial, orbit.y+dy));
  render();
}
viewport.onpointerdown = event => {
  if (!orbit?.draw || !event.isPrimary || event.button !== 0) return;
  drag = event;
  viewport.setPointerCapture(event.pointerId);
};
viewport.onpointermove = event => {
  if (event.pointerId !== drag?.pointerId) return;
  rotate((event.clientX-drag.clientX)*2*Math.PI/viewport.clientWidth,
    (event.clientY-drag.clientY)*2/viewport.clientHeight);
  drag = event;
};
viewport.onlostpointercapture = viewport.onpointercancel = () => {drag = undefined};
const step = Math.PI/6;
viewport.onkeydown = event => {
  const delta = {ArrowLeft:[-step,0],ArrowRight:[step,0],ArrowDown:[0,-.12],ArrowUp:[0,.12]}[event.key];
  if (!delta || event.ctrlKey || event.metaKey || event.altKey) return;
  event.preventDefault();
  rotate(...delta);
};
$('left').onclick = () => rotate(-step,0);
$('right').onclick = () => rotate(step,0);
$('home').onclick = () => {if (orbit) {orbit.x = orbit.y = 0; render()}};
$('reopen').onclick = start;

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function facts(id, rows) {
  $(id).replaceChildren();
  for (const [label,value] of rows) {
    const row = document.createElement('div');
    row.append(element('dt',label),element('dd',value));
    $(id).append(row);
  }
}
function gardenInfo(data) {
  const garden = data.garden;
  $('sceneTitle').textContent = {input:'Вход генератора',site:'Участок без сада',garden:'Дом с участком'}[data.mode];
  for (const id of ['settings','gesture','yard','sun']) $(id).hidden = data.mode !== 'garden';
  if (data.mode !== 'garden') return;
  for (const button of buttons('terrain')) {
    button.setAttribute('aria-pressed',String(Number(button.dataset.grade) === current.project.yard.grade));
  }
  facts('yardFacts', [
    ['Участок',garden.plot],
    ['Площадь',decimal.format(garden.area)+' м²'],
    ['Сад',garden.style],
    ['Объектов',garden.items],
    ['Дорожка',decimal.format(garden.path)+' м'],
    ['Ступеней',garden.steps],
  ]);
  const {zones, lawn, items} = data.plan;
  const size = ([x,z,u,v]) => decimal.format(u-x)+' × '+decimal.format(v-z)+' м';
  facts('zones', [
    ['Площадка',size(zones.retreat)], ['Парковка',size(zones.parking)],
    ['Лужайка',size(lawn)],
  ]);
  const counts = new Map();
  for (const {id} of items) counts.set(id,(counts.get(id) || 0)+1);
  facts('plants', Array.from(counts, ([id,n])=>[catalog.get(id) || 'Код '+id,n]));
  $('sunTitle').textContent = 'Солнце на площадке №\u00a0'+garden.row;
  for (const [key,value] of [['actual',garden.sun],['bare',garden.sunWithoutNeighbours]]) {
    $(key).value = value;
    $(key+'Value').textContent = decimal.format(value)+' %';
  }
}
function neighbours(items) {
  const list = $('neighbours');
  list.replaceChildren();
  $('explain').hidden = !items.length;
  if (!items.length) list.textContent = 'Соседние здания не заданы.';
  for (const item of items) {
    const row = document.createElement('div');
    row.className = 'neighbour';
    const info = element('p', item.id+' · '+decimal.format(item.top)+' м');
    info.append(document.createElement('br'), element('small','Окон напротив · '+item.windows));
    const remove = element('button','Убрать');
    remove.setAttribute('aria-label','Убрать соседнее здание '+item.id);
    remove.onclick = () => changeProject(p => {
      const input = p.input ?? p;
      input.neighbours = input.neighbours.filter(n => n.id !== item.id);
      if (current.observed.garden) p.yard.row = current.observed.garden.row - 1;
    });
    row.append(info,remove);
    list.append(row);
  }
}
function report() {
  const data = current.observed, house = data.house;
  $('summary').textContent = data.summary;
  facts('houseFacts', [
    ['Этажей',house.floors],['Проёмов',house.openings],
    ['Применено деталей',house.applied.length],['Пропущено',house.skipped.length],
  ]);
  const list = codes => codes.map(id=>id+' · '+house.labels[id]).join('\n') || 'нет';
  $('applied').textContent = 'Применены\n'+list(house.applied);
  $('skipped').textContent = 'Пропущены\n'+list(house.skipped);
  gardenInfo(data);
  neighbours(data.neighbours);
}
function downloads() {
  const bare = current.observed.mode === 'input';
  $('compact').textContent = bare ? 'I1' : 'G1';
  $('compact').download = bare ? 'house.i1' : 'house.g1';
  $('json').textContent = bare ? 'Вход JSON' : 'Проект JSON';
  $('json').download = bare ? 'input.json' : 'project.json';
  const documents = {
    yaml:current.yaml, compact:current.compact, json:formats.project(current),
    observed:JSON.stringify(current.observed, null, 2),
  };
  for (const [id,text] of Object.entries(documents)) {
    const link = $(id);
    if (link.href) URL.revokeObjectURL(link.href);
    const type = link.download.endsWith('.json') ? 'application/json' : 'text/plain';
    link.href = URL.createObjectURL(new Blob([text],{type:type+';charset=utf-8'}));
  }
}
function edit(next) {
  format = next;
  for (const button of buttons('formats')) {
    button.setAttribute('aria-pressed',String(button.dataset.format === format));
  }
  source.value = formats[format](current);
  source.scrollTop = 0;
  controls();
}
function commit(value) {
  current = value;
  $('studio').hidden = value.observed.mode === 'input';
  const studio = new URL('./studio/',document.baseURI);
  studio.hash = 'gf25='+encodeURIComponent(JSON.stringify(value.project));
  $('studio').href = studio.href;
  $('project').hidden = false;
  $('loading').hidden = true;
  edit(format);
  downloads();
  report();
  start();
  message('Проект собран. Можно менять параметры.');
}
async function build(path, data, example) {
  if (busy) return;
  busy = true;
  controls();
  message('Проверяем параметры и собираем проект…');
  try {
    const value = await request(path, data);
    if (typeof value.yaml !== 'string' || typeof value.compact !== 'string' ||
      !value.project || !['garden','site','input'].includes(value.observed?.mode)) {
      throw Error('От сервера пришёл неполный проект.');
    }
    previous = example === undefined ? current : undefined;
    if (example !== undefined) selected = example;
    commit(value);
  } catch (error) {
    if (!current) throw error;
    $('examples').value = selected;
    message('Показана последняя успешная сборка. '+explain(error),'error');
  } finally {busy = false; controls()}
}
function changeProject(change) {
  if (busy || changed()) return;
  const copy = structuredClone(current.project);
  change(copy);
  return build('/api/convert',{source:'project',text:JSON.stringify(copy)});
}
for (const button of buttons('terrain')) {
  button.onclick = () => {
    if (button.getAttribute('aria-pressed') === 'true') return;
    changeProject(project => {
      project.yard.grade = Number(button.dataset.grade);
      delete project.yard.row;
    });
  };
}
for (const button of buttons('formats')) {
  button.onclick = () => {edit(button.dataset.format); message('Открыта запись текущего проекта.')};
}
function input() {
  controls();
  message(changed() ? 'Черновик. Пересоберите проект или сбросьте правки.' : 'Текст соответствует сборке.',
    changed() ? 'editing' : 'ok');
}
source.oninput = input;
$('apply').onclick = () => build('/api/convert',{source:format,text:source.value});
source.onkeydown = event => {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault();
    $('apply').click();
  }
};
$('undo').onclick = () => {
  if (changed()) {
    edit(format);
    message('Возвращена проверенная запись.');
  } else if (previous) {
    const value = previous;
    previous = undefined;
    commit(value);
  }
};
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(source.value);
    message('Текст скопирован.');
  } catch {
    source.focus();
    source.select();
    message('Текст выделен. Скопируйте его с клавиатуры или через меню устройства.');
  }
};
function discard() {
  return !changed() || confirm('Отменить несобранные правки?');
}
$('upload').onclick = () => $('file').click();
$('file').onchange = async event => {
  const file = event.target.files[0];
  event.target.value = '';
  if (!file || busy || !discard()) return;
  busy = true;
  controls();
  try {
    const text = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    const extension = file.name.split('.').at(-1).toLowerCase();
    edit(extension === 'json' ? 'project' : ['yaml','yml'].includes(extension) ? 'yaml' : 'compact');
    source.value = text;
    input();
  } catch {message('Не удалось прочитать текстовый файл UTF-8.','error')}
  finally {busy = false; controls()}
};
function example() {
  if (!discard()) {$('examples').value = selected; return}
  const id = $('examples').value;
  return build('/api/example?id='+encodeURIComponent(id),undefined,id);
}
$('restart').onclick = $('examples').onchange = example;
async function load() {
  $('retry').hidden = true;
  $('loading').textContent = 'Загружаем проекты…';
  $('loading').dataset.state = 'loading';
  try {
    const items = await request('/api/examples');
    if (!items.length) throw Error('В каталоге нет примеров.');
    const groups = new Map();
    $('examples').replaceChildren();
    for (const item of items) {
      if (item.id.startsWith('decor-')) catalog.set(Number(item.id.slice(6)),item.title);
      if (!groups.has(item.group)) {
        const group = document.createElement('optgroup');
        group.label = item.group;
        groups.set(item.group, group);
        $('examples').append(group);
      }
      groups.get(item.group).append(new Option(item.title, item.id));
    }
    await example();
  } catch (error) {
    $('loading').textContent = explain(error);
    $('loading').dataset.state = 'error';
    $('retry').hidden = false;
  }
}
$('retry').onclick = load;
load();
