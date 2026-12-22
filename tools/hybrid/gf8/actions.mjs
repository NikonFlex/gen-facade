import {catalog21} from '../fresh/synth/registry21.mjs';
import {styles as gardenStyles} from '../fresh/synth/yardGarden.mjs';
import {findRoom, roundMeters, streetWalls} from '../gf5/geometry.mjs';

const EPS = 1e-6;
const AXIS_TOL = 0.1500001;
const MIN_SILL_M = 0.15;
const MIN_WIN_HEIGHT_M = 0.30;

const THEME_ITEMS = [
 [0, 'Слоновая кость и антрацит'],
 [1, 'Жемчужно-серый и шоколад'],
 [3, 'Белый куб и чёрные рамы'],
 [4, 'Тёплый серый бетон и графит'],
 [6, 'Скандинавский светло-серый'],
 [7, 'Шведский Falu Red'],
 [8, 'Глухой графит и сосна'],
 [9, 'Nordic Black и лиственница'],
 [10, 'Графит RAL 7016 и сосна'],
 [12, 'Швейцарское шале'],
 [13, 'Тёмное дерево и сланец'],
 [15, 'Графит и тёплая штукатурка'],
 [16, 'Баварский кирпич и шоколад'],
 [17, 'Медовый сруб и белый наличник'],
 [21, 'Классический белый Farmhouse'],
 [24, 'Оливковый мох и камень'],
 [30, 'Прованс и Тоскана'],
 [33, 'Английский красный кирпич'],
];

const MATERIAL_ITEMS = [
 ['plaster', 'Штукатурка'],
 ['brick', 'Кирпич'],
 ['siding', 'Сайдинг'],
 ['wood', 'Дерево'],
 ['stone', 'Камень'],
 ['concrete', 'Бетон'],
 ['metal', 'Металл'],
 ['clinker', 'Клинкер'],
 ['brick_long', 'Длинный кирпич'],
 ['siding_narrow', 'Узкий сайдинг'],
 ['board_batten', 'Доска с нащельником'],
 ['ashlar', 'Тёсаный камень'],
 ['imitation_timber', 'Имитация бруса'],
 ['slats', 'Планкен (рейки)'],
];

const SECONDARY_ITEMS = [
 ['plaster', 'Штукатурка'],
 ['brick', 'Кирпич'],
 ['brick_long', 'Длинный кирпич'],
 ['wood', 'Дерево'],
 ['stone', 'Камень'],
 ['concrete', 'Бетон'],
 ['metal', 'Металл'],
 ['clinker', 'Клинкер'],
 ['board_batten', 'Доска с нащельником'],
 ['slats', 'Планкен (рейки)'],
];

const FINISH_ITEMS = [
 ['plain', 'Одно покрытие'],
 ['base', 'Акцент на первом этаже'],
 ['entry', 'Акцент по оси входа'],
 ['wings', 'Акцент на крыльях'],
];

const CASING_ITEMS = [
 ['plain', 'Только подоконник'],
 ['board', 'Прямой наличник'],
 ['crown', 'Верхняя доска'],
];

const GRID_ITEMS = [
 ['clear', 'Без поперечин'],
 ['fan', 'Верхняя фрамуга'],
 ['half', 'Два ряда'],
 ['thirds', 'Три ряда'],
];

const ROOF_ITEMS = [
 ['flat', 'Плоская кровля'],
 ['shed', 'Односкатная кровля'],
 ['gable', 'Двускатная кровля'],
 ['hip', 'Вальмовая кровля'],
];

const RISE_ITEMS = [0.6, 1.0, 1.6, 2.2, 3.0];

const DECK_ITEMS = [
 ['none', 'Крыльцо без террасы'],
 ['terrace', 'Терраса'],
 ['balcony', 'Балкон'],
 ['both', 'Терраса и балкон'],
];

const DECOR_CODES = [
 1, 5, 8, 9, 10, 11, 12, 13, 14, 18, 20, 37, 38, 39,
 41, 42, 45, 46, 54, 56, 69, 70, 71, 74, 75, 114, 116, 133,
];
const DECOR_NAMES = new Map(catalog21.map(([code, , , title]) => [code, title]));

const WINDOW_ITEMS = [
 {id: 'window_living_w+10', op: 'livingWidth', dWidth: 10, label: 'Окна гостиной: ширина +10 см'},
 {id: 'window_living_w+20', op: 'livingWidth', dWidth: 20, label: 'Окна гостиной: ширина +20 см'},
 {id: 'window_living_w+30', op: 'livingWidth', dWidth: 30, label: 'Окна гостиной: ширина +30 см'},
 {id: 'window_living_w-10', op: 'livingWidth', dWidth: -10, label: 'Окна гостиной: ширина −10 см'},
 {id: 'window_garden_w+20', op: 'livingGardenWidth', dWidth: 20, label: 'Окна гостиной в сад: ширина +20 см'},
 {id: 'window_garden_w+30', op: 'livingGardenWidth', dWidth: 30, label: 'Окна гостиной в сад: ширина +30 см'},
 {id: 'window_living_sill-10', op: 'livingSill', dSill: 10, label: 'Окна гостиной: подоконник −10 см'},
 {id: 'window_living_sill-15', op: 'livingSill', dSill: 15, label: 'Окна гостиной: подоконник −15 см'},
 {id: 'window_living_sill+10', op: 'livingSill', dSill: -10, label: 'Окна гостиной: подоконник +10 см'},
 {id: 'window_bedroom_shift+5', op: 'bedroomShift', dShift: 5, label: 'Спальня (улица, по осям): сдвиг +5 см'},
 {id: 'window_bedroom_shift-5', op: 'bedroomShift', dShift: -5, label: 'Спальня (улица, по осям): сдвиг −5 см'},
 {id: 'window_bedroom_shift+10', op: 'bedroomShift', dShift: 10, label: 'Спальня (улица, по осям): сдвиг +10 см'},
 {id: 'window_bedroom_shift-10', op: 'bedroomShift', dShift: -10, label: 'Спальня (улица, по осям): сдвиг −10 см'},
 {id: 'window_bedroom_shift+20', op: 'bedroomShift', dShift: 20, label: 'Спальня (улица, по осям): сдвиг +20 см'},
 {id: 'window_bedroom_shift-20', op: 'bedroomShift', dShift: -20, label: 'Спальня (улица, по осям): сдвиг −20 см'},
 {id: 'window_bedroom_shift+40', op: 'bedroomShift', dShift: 40, label: 'Спальня (улица, по осям): сдвиг +40 см'},
 {id: 'window_bedroom_shift-40', op: 'bedroomShift', dShift: -40, label: 'Спальня (улица, по осям): сдвиг −40 см'},
];

function buildActions() {
 const list = [];
 for (const [value, name] of THEME_ITEMS) {
  list.push({id: `theme_${value}`, family: 'theme', label: `Палитра: ${name}`, value});
 }
 for (const [value, name] of MATERIAL_ITEMS) {
  list.push({id: `material_${value}`, family: 'material', label: `Основной материал: ${name}`, value});
 }
 for (const [value, name] of SECONDARY_ITEMS) {
  list.push({id: `secondary_${value}`, family: 'secondary', label: `Акцентный материал: ${name}`, value});
 }
 for (const [value, name] of FINISH_ITEMS) {
  list.push({id: `finish_${value}`, family: 'finish', label: `Схема отделки: ${name}`, value});
 }
 for (const [value, name] of CASING_ITEMS) {
  list.push({id: `casing_${value}`, family: 'casing', label: `Наличник: ${name}`, value});
 }
 for (const [value, name] of GRID_ITEMS) {
  list.push({id: `grid_${value}`, family: 'grid', label: `Раскладка окон: ${name}`, value});
 }
 for (const [value, name] of ROOF_ITEMS) {
  list.push({id: `roof_${value}`, family: 'roof', label: name, value});
 }
 for (const value of RISE_ITEMS) {
  list.push({id: `rise_${value}`, family: 'rise', label: `Высота кровли: ${value} м`, value});
 }
 list.push({id: 'canopy_true', family: 'canopy', label: 'Козырёк над входом: да', value: true});
 list.push({id: 'canopy_false', family: 'canopy', label: 'Козырёк над входом: нет', value: false});
 for (const [value, name] of DECK_ITEMS) {
  list.push({id: `deck_${value}`, family: 'deck', label: `Пристройка: ${name}`, value});
 }
 gardenStyles.forEach((style, value) => {
  list.push({id: `garden_${value}`, family: 'garden', label: `Сад: ${style.name}`, value});
 });
 for (const code of DECOR_CODES) {
  const title = DECOR_NAMES.get(code);
  if (!title) throw new Error(`Неизвестный код декора 3.7: ${code}`);
  list.push({id: `decor_${code}`, family: 'decor', label: `Деталь: ${title}`, code});
 }
 for (const item of WINDOW_ITEMS) {
  list.push({family: 'window', ...item});
 }
 return list;
}

export const ACTIONS = buildActions();

function applyWindowAction(input, action) {
 const {fixed, rooms, roles, level} = input;
 if (!Array.isArray(fixed) || !Array.isArray(rooms) || !Array.isArray(roles)) {
  throw Error('Нет данных окон, комнат или ролей стен');
 }
 if (action.op === 'bedroomShift') {
  const streets = streetWalls(input);
  let anchor = null;
  for (let w = 0; w < fixed.length && !anchor; w++) {
   if (!streets.has(w)) continue;
   for (let i = 0; i < fixed[w].length; i++) {
    const o = fixed[w][i];
    if (o.kind !== 'window') continue;
    const zone = findRoom(rooms, level, w, o);
    if (zone.use === 'bedroom') {
     anchor = {wall: w, u: o.u};
     break;
    }
   }
  }
  if (!anchor) throw Error('Нет уличного окна спальни');
  const delta = action.dShift / 100;
  let moved = 0;
  for (let i = 0; i < fixed[anchor.wall].length; i++) {
   const o = fixed[anchor.wall][i];
   if (o.kind !== 'window' || Math.abs(o.u - anchor.u) > AXIS_TOL) continue;
   const nextWin = {...o, u: roundMeters(o.u + delta)};
   findRoom(rooms, level, anchor.wall, nextWin);
   fixed[anchor.wall][i] = nextWin;
   moved++;
  }
  if (moved === 0) throw Error('Сдвиг не затронул ни одного окна');
  return;
 }

 let changed = 0;
 for (let w = 0; w < fixed.length; w++) {
  if (action.op === 'livingGardenWidth' && roles[w] !== 'garden') continue;
  for (let i = 0; i < fixed[w].length; i++) {
   const o = fixed[w][i];
   if (o.kind !== 'window') continue;
   const zone = findRoom(rooms, level, w, o);
   if (zone.use !== 'living') continue;
   const nextWin = {...o};
   if (action.op === 'livingSill') {
    const floorIdx = Math.floor((o.b + EPS) / level);
    const minB = floorIdx * level + MIN_SILL_M;
    const nextB = roundMeters(o.b - action.dSill / 100);
    if (nextB < minB - EPS || o.t - nextB < MIN_WIN_HEIGHT_M - EPS) {
     throw Error('Недопустимая отметка подоконника');
    }
    nextWin.b = nextB;
   } else {
    const nextW = roundMeters(o.width + action.dWidth / 100);
    if (!(nextW > 0)) throw Error('Неположительная ширина окна');
    nextWin.width = nextW;
    findRoom(rooms, level, w, nextWin);
   }
   fixed[w][i] = nextWin;
   changed++;
  }
 }
 if (changed === 0) throw Error('Нет подходящих окон гостиной');
}

export function applyAction(project, action) {
 if (!project || typeof project !== 'object' || !project.input) {
  throw Error('Ожидается полный проект с полем input');
 }
 if (!action || typeof action !== 'object' || typeof action.family !== 'string') {
  throw Error('Некорректное описание действия');
 }
 const next = structuredClone(project);
 const inp = next.input;

 switch (action.family) {
  case 'theme':
   inp.theme = action.value;
   if (inp.colors && Object.keys(inp.colors).length > 0) {
    inp.colors = {};
   }
   return next;
  case 'material':
   inp.material = action.value;
   return next;
  case 'secondary':
   inp.secondary = action.value;
   return next;
  case 'finish':
   inp.finish = action.value;
   return next;
  case 'casing':
   inp.casing = action.value;
   return next;
  case 'grid':
   inp.grid = action.value;
   return next;
  case 'roof':
   inp.roof = action.value;
   if (action.value !== 'gable') delete inp.gableForm;
   return next;
  case 'rise':
   if (inp.roof === 'flat') throw Error('Плоская кровля не использует высоту ската');
   inp.rise = action.value;
   return next;
  case 'canopy':
   inp.canopy = action.value;
   return next;
  case 'deck':
   inp.deck = action.value;
   return next;
  case 'garden':
   next.yard = {...(next.yard ?? {}), garden: String(action.value)};
   return next;
  case 'decor': {
   const decor = inp.decor ? structuredClone(inp.decor) : {};
   if (Array.isArray(decor.forbid) && decor.forbid.includes(action.code)) {
    throw Error(`Деталь ${action.code} запрещена в проекте`);
   }
   const items = Array.isArray(decor.items) ? [...decor.items] : [];
   if (!items.includes(action.code)) items.push(action.code);
   decor.items = items;
   inp.decor = decor;
   return next;
  }
  case 'window':
   applyWindowAction(inp, action);
   return next;
  default:
   throw Error(`Неизвестное семейство действия: ${action.family}`);
 }
}
