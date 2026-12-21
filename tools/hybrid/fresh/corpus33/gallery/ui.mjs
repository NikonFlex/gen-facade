const $ = id => document.getElementById(id);
const form = document.querySelector('form');
const dialog = document.querySelector('dialog');
const tabs = document.querySelector('.tabs');
const views = new Map(), reviews = new Map();
const grades = {'-1':'Спуск',0:'Ровный',1:'Подъём'};
const fields = {
  primary: {style:'Все профили',floors:'Этажность',roof:'Крыша'},
  extra: {plan:'План',material:'Материал',plot:'Участок',garden:'Сад',grade:'Рельеф',neighbours:'Соседи',
    applied:'Применённая деталь'},
};
const names = {
  style: p => p.label,
  floors: p => p.floors === 1 ? '1 этаж' : p.floors+' этажа',
  grade: p => grades[p.grade],
  neighbours: p => p.neighbours === 0 ? 'Без соседей' : 'Соседей · '+p.neighbours,
};
const dimensions = p => [p.width,p.depth].map(v=>v.toLocaleString('ru-RU')).join(' × ')+' м';
const summary = p => [names.floors(p),dimensions(p),p.material].join(' · ');
let list, index, filter = 'all';
const slot = p => 'gf33.review.1/'+p.id+'/'+p.hash;

function warn(message) {
  $('problem').hidden = false;
  $('problem').textContent = message;
}
function restore(p) {
  try {
    const raw = localStorage.getItem(slot(p));
    if (raw === null) return;
    const review = JSON.parse(raw);
    if (review.id !== p.id || review.hash !== p.hash || typeof review.comment !== 'string' ||
      !['favorite','rejected','unrated'].includes(review.status)) throw Error();
    reviews.set(p,review);
  } catch {
    warn('Не удалось прочитать все отметки. Для сохранения скачайте их в JSON.');
  }
}
function save(p,status,comment) {
  if (status === 'unrated' && !comment.trim()) reviews.delete(p);
  else reviews.set(p,{id:p.id,hash:p.hash,status,comment});
  try {
    if (reviews.has(p)) localStorage.setItem(slot(p),JSON.stringify(reviews.get(p)));
    else localStorage.removeItem(slot(p));
  } catch {
    warn('Хранилище недоступно. До закрытия вкладки скачайте отметки в JSON.');
  }
  refresh(p);
  if (!dialog.open) update();
}
function mark(p,button) {
  const review = reviews.get(p);
  const next = button.dataset.mark;
  save(p,review?.status === next ? 'unrated' : next,review?.comment ?? '');
}
function refresh(p) {
  const review = reviews.get(p);
  const {card} = views.get(p);
  card.querySelector('.commented').hidden = !review?.comment.trim();
  const containers = dialog.open ? [card,dialog] : [card];
  for (const box of containers) {
    for (const button of box.querySelectorAll('[data-mark]')) {
      button.setAttribute('aria-pressed',String(review?.status === button.dataset.mark));
    }
  }
  $('saveState').textContent = $('problem').hidden ?
    'Отметки сохраняются в этом браузере.' : $('problem').textContent;
  $('export').disabled = reviews.size === 0;
  $('amount').textContent = reviews.size ? '· '+reviews.size : '';
}
$('export').onclick = () => {
  const data = {version:'gf33-review-1',reviews:[...reviews.values()]};
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  link.download = 'genfacade-reviews.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
};

function photo(img,p) {
  img.onerror = () => img.replaceWith('Кадр недоступен');
  img.alt = p.label+' · '+p.id;
  img.src = p.image;
}
function cardView(p) {
  const card = document.querySelector('template').content.firstElementChild.cloneNode(true);
  const open = card.querySelector('.view');
  open.onclick = () => inspect(list.indexOf(p));
  photo(card.querySelector('img'),p);
  card.querySelector('strong').textContent = p.label;
  card.querySelector('.id').textContent = p.id;
  card.querySelector('.dimensions').textContent = summary(p);
  for (const button of card.querySelectorAll('[data-mark]')) {
    button.setAttribute('aria-label',button.title+' · '+p.id);
    button.onclick = () => mark(p,button);
  }
  const text = [p.id,p.label,p.plan,p.roof,p.plot,p.material,p.garden,
    ...p.applied.map(id=>p.labels[id])].join(' ').toLowerCase();
  views.set(p,{card,text});
  restore(p);
  refresh(p);
  return card;
}
function choices(rows,key) {
  const bins = new Map();
  for (const p of rows) {
    const values = key === 'applied' ? p.applied : [p[key]];
    for (const value of values) {
      const label = key === 'applied' ? p.labels[value]+' № '+value : names[key]?.(p) ?? value;
      const bin = bins.get(value) ?? {label,count:0};
      bin.count++;
      bins.set(value,bin);
    }
  }
  return [...bins].sort((a,b)=>a[1].label.localeCompare(b[1].label,'ru',{numeric:true}));
}
function optionFields(rows) {
  for (const [group,keys] of Object.entries(fields)) {
    for (const [key,label] of Object.entries(keys)) {
      const select = document.createElement('select');
      select.setAttribute('aria-label',label);
      select.name = key;
      select.add(new Option(label,''));
      for (const [value,bin] of choices(rows,key)) select.add(new Option(bin.label+' ('+bin.count+')',value));
      $(group).insertBefore(select,group === 'primary' ? $('more') : null);
    }
  }
}
function update() {
  const {query,...filters} = Object.fromEntries(new FormData(form));
  const terms = query.toLowerCase().trim().split(/\s+/);
  const fieldsOn = Object.entries(filters).filter(([,value])=>value);
  const extra = fieldsOn.length;
  $('extraCount').textContent = extra ? '· '+extra : '';
  $('reset').disabled = !query && !fieldsOn.length && filter === 'all';
  for (const button of tabs.children) button.setAttribute('aria-pressed',String(button.dataset.filter === filter));
  list = [];
  for (const [p,{card,text}] of views) {
    const review = reviews.get(p);
    const include = filter === 'all' || (filter === 'noted' ? review?.comment.trim() : review?.status === filter);
    card.hidden = !include || !terms.every(term=>text.includes(term)) ||
      fieldsOn.some(([k,v])=>k==='applied' ? !p.applied.includes(Number(v)) : String(p[k]) !== v);
    if (!card.hidden) list.push(p);
  }
  $('count').textContent = list.length ? 'Показано '+list.length+' из '+views.size :
    'Домов по этим условиям нет. Попробуйте сбросить фильтры.';
  $('hint').hidden = !list.length;
}
for (const button of tabs.children) {
  button.onclick = () => {
    filter = button.dataset.filter;
    update();
  };
}
form.onsubmit = event => event.preventDefault();
form.oninput = update;
function more(open) {
  $('extra').hidden = !open;
  $('more').setAttribute('aria-expanded',String(open));
}
$('more').onclick = () => more($('extra').hidden);
$('reset').onclick = () => {
  for (const field of form.querySelectorAll('[name]')) field.value = '';
  filter = 'all';
  more(false);
  update();
};

function node(tag,text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}
function describe(p) {
  $('code').textContent = p.id;
  $('name').textContent = p.label;
  $('dimensions').textContent = summary(p);
  $('facts').replaceChildren();
  const rows = [
    ['План',p.plan],['Крыша',p.roof],['Проёмов',p.openings],
    ['Участок',p.plot],['Сад',p.garden],['Рельеф',names.grade(p)],['Соседей',p.neighbours],
  ];
  for (const [key,value] of rows) {
    const line = document.createElement('div');
    line.append(node('dt',key),node('dd',value));
    $('facts').append(line);
  }
  $('detailsCount').textContent = 'Применено деталей · '+p.applied.length;
  $('parts').replaceChildren();
  for (const [label,ids] of [['Применены',p.applied],['Пропущены',p.skipped]]) {
    $('parts').append(node('strong',label));
    if (!ids.length) $('parts').append(node('p','Нет'));
    for (const id of ids) $('parts').append(node('p',id+' · '+p.labels[id]));
  }
}
function inspect(i) {
  index = (i+list.length)%list.length;
  const p = list[index];
  history.replaceState(null,'','?house='+encodeURIComponent(p.id));
  $('prev').disabled = $('next').disabled = list.length < 2;
  $('position').textContent = (index+1)+' из '+list.length;
  const photoView = new Image();
  $('large').replaceChildren(photoView);
  photo(photoView,p);
  $('studio').setAttribute('href',p.href);
  const dir = 'houses/'+encodeURIComponent(p.id)+'/';
  $('sheet').href = dir+'sheet.svg';
  $('imageFile').href = p.image;
  $('imageFile').download = p.id+'.webp';
  for (const a of dialog.querySelectorAll('[data-file]')) {
    a.href = dir+a.dataset.file;
    a.download = p.id+'-'+a.dataset.file;
  }
  describe(p);
  $('comment').value = reviews.get(p)?.comment ?? '';
  if (!dialog.open) dialog.showModal();
  refresh(p);
  dialog.scrollTop = dialog.querySelector('.info').scrollTop = 0;
}
$('comment').oninput = () => {
  const p = list[index];
  save(p,reviews.get(p)?.status ?? 'unrated',$('comment').value);
};
for (const button of dialog.querySelectorAll('[data-mark]')) button.onclick = () => mark(list[index],button);
$('prev').onclick = () => inspect(index-1);
$('next').onclick = () => inspect(index+1);
$('close').onclick = () => dialog.close();
dialog.onkeydown = event => {
  if (event.target === $('comment') || event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault();
    inspect(index+(event.key === 'ArrowLeft' ? -1 : 1));
  }
};
// Keep the browsing order fixed until the dialog closes, even when a mark changes.
dialog.onclose = () => {
  history.replaceState(null,'',location.pathname);
  const p = list[index];
  update();
  if (list.includes(p)) views.get(p).card.querySelector('.view').focus();
};

async function load() {
  $('retry').hidden = true;
  $('count').textContent = 'Загружаем проекты…';
  try {
    const response = await fetch('projects.json',{signal:AbortSignal.timeout(20000)});
    if (!response.ok) throw Error('HTTP '+response.status);
    const rows = await response.json();
    if (!Array.isArray(rows) || !rows.length || new Set(rows.map(p=>p.id)).size !== rows.length ||
        rows.some(p=>!p.hash || !p.id || !p.href.startsWith('studio/#gf25=') || !p.image.startsWith('images/'))) {
      throw Error('Проверьте состав каталога и адреса проектов.');
    }
    optionFields(rows);
    $('grid').replaceChildren(...rows.map(cardView));
    form.hidden = tabs.hidden = false;
    update();
    const key = new URLSearchParams(location.search).get('house');
    const start = list.findIndex(p=>p.id === key);
    if (start >= 0) inspect(start);
  } catch (error) {
    $('count').textContent = 'Не удалось открыть каталог. '+error.message;
    $('retry').hidden = false;
  }
}
$('retry').onclick = load;
load();
// Распакованная галерея содержит все данные, но не копию собственного архива.
fetch('corpus.zip',{method:'HEAD'}).then(response => {
  $('archive').hidden = !response.ok;
}).catch(()=>{ $('archive').hidden = true; });
