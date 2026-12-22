export const VIEW_SIDES = Object.freeze({
  street: { id: 'street', label: 'Улица', dx: 0, dy: 0 },
  garden: { id: 'garden', label: 'Сад', dx: Math.PI, dy: 0.08 },
});

export const FRAMING_MODES = Object.freeze({
  house: { id: 'house', label: 'Дом', focus: true, baseZoom: 1.65 },
  plot: { id: 'plot', label: 'Участок', focus: false, baseZoom: 1.0 },
});

export const ZOOM_STEPS = Object.freeze([0.75, 1.0, 1.25, 1.55, 1.9, 2.3]);

export const FAMILY_LABELS = Object.freeze({
  palette: 'Палитра',
  theme: 'Палитра',
  material: 'Основной материал',
  secondary: 'Дополнительный материал',
  accent: 'Акцент',
  finish: 'Отделка',
  plinth: 'Цоколь',
  entry: 'Входная группа',
  casing: 'Наличники',
  trim: 'Наличники и обрамление',
  grid: 'Раскладка окон',
  decor: 'Детали фасада',
  details: 'Детали фасада',
  windows: 'Окна',
  window: 'Окна',
  sill: 'Подоконник',
  roof: 'Кровля',
  roofPattern: 'Покрытие кровли',
  canopy: 'Козырёк',
  deck: 'Терраса',
  terrace: 'Терраса',
  yard: 'Участок',
  garden: 'Сад',
  style: 'Стиль дома',
});

export function formatFamilyRu(family) {
  if (!family) return 'Прочее';
  return FAMILY_LABELS[family] || family;
}

export const REASON_LABELS = Object.freeze({
  'unchanged-input': 'Исходный проект уже имеет это значение (не отказ)',
  'no-effect': 'Правка не изменила расчёт и вид дома',
  inapplicable: 'Действие неприменимо к этому дому',
});

const REASON_HINTS = [
  ['applied', 'Потеряны применённые коды деталей фасада'],
  ['детали профиля', 'Нарушена совместимость с деталями профиля дома'],
  ['свет', 'Упало минимальное освещение помещений'],
  ['обзор', 'Ухудшилась приватность (выросли лучи к спальням)'],
  ['оси', 'Нарушена соосность проёмов'],
  ['геометрия', 'Нарушена геометрия фасада или плана'],
];

export const REFUSAL_CODES = Object.freeze({
  load_failed: 'Не удалось загрузить каталог data.json.',
  webgl_error: 'Сбой 3D-рендера Студии 3.7 (WebGL).',
});

export function isSameOptionReason(reason) {
  return reason === 'unchanged-input';
}

export function formatReasonRu(reason) {
  if (!reason) return 'Отказ проверки';
  if (REASON_LABELS[reason]) return REASON_LABELS[reason];
  const lower = String(reason).toLowerCase();
  for (const [needle, desc] of REASON_HINTS) {
    if (lower.includes(needle)) return `${desc} (${reason})`;
  }
  return reason;
}
