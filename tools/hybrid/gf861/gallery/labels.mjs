import { catalog21 } from '../../fresh/synth/registry21.mjs';
import { profiles21, variants21 } from '../../fresh/synth/styles21.mjs';

export const METHODS = Object.freeze([
  Object.freeze({ id: 'b0', label: 'Штатный B0', short: 'B0', desc: 'Исходный генератор Студии 3.7 без levelled и нейросети' }),
  Object.freeze({ id: 'random', label: 'Случайный B_rand', short: 'B_rand', desc: 'Случайный поиск в том же DSL с levelled при равном бюджете' }),
  Object.freeze({ id: 'once', label: 'Агент без рефлексии', short: '1 проход', desc: 'Концепт-Архитектор в один проход без цикла критика' }),
  Object.freeze({ id: 'agent', label: 'Агент с рефлексией', short: 'Агент', desc: 'Концепт-Архитектор + солвер levelled + правки по датчикам' }),
]);

export const BRIEFS = Object.freeze([
  Object.freeze({ id: 'light', label: 'Свет', short: 'Свет', desc: 'Максимум дневного света в жилых комнатах' }),
  Object.freeze({ id: 'private', label: 'Приватность', short: 'Приват.', desc: 'Защита спален от просматривания с улицы' }),
  Object.freeze({ id: 'modern', label: 'Современный', short: 'Модерн', desc: 'Современная пластика, лаконичный декор и кровля' }),
  Object.freeze({ id: 'classic', label: 'Классика', short: 'Классика', desc: 'Классический образ с карнизами, наличниками и ритмом' }),
]);

export const TASK_STATUS = Object.freeze({
  PORTFOLIO: 'portfolio',
  SINGLE: 'single',
  VALID_ONLY: 'valid_only',
  ALL_FAILED: 'all_failed',
  MISSING: 'missing',
});

export const TASK_STATUS_LABELS = Object.freeze({
  [TASK_STATUS.PORTFOLIO]: 'Портфель',
  [TASK_STATUS.SINGLE]: 'Один вариант',
  [TASK_STATUS.VALID_ONLY]: 'Портфель пуст · есть валидные',
  [TASK_STATUS.ALL_FAILED]: 'Все попытки отказали',
  [TASK_STATUS.MISSING]: 'Нет данных задачи',
});

export const CHECK_LABELS = Object.freeze({
  livingLux: 'Свет гостиной ≥ 250 лк',
  wide: 'Окно гостиной ≥ 1,80 м',
  privateStreet: 'Улица ≤ 20/201 точек',
  privateNeighbours: 'Нет спален прямо на соседей',
  simpleRoof: 'Плоская или односкатная крыша',
  modernMaterial: 'Современный материал',
  noColumns: 'Без пилястр и колонн',
  pilasters: 'Есть пилястры (#5)',
  cornice: 'Есть карниз (#11/#109)',
  classicMaterial: 'Штукатурка или камень',
});

export const GATE_LABELS = Object.freeze({
  living: 'Гостиная ≥ 150 лк',
  other: 'Кухня/спальня ≥ 100 лк',
  street: 'Улица ≤ 47/201 точек',
  aligned: 'Выравнивание ≥ 75%',
  rhythm: 'Ритм ≥ 75%',
  proportions: 'Пропорции (брак ≤ 10%)',
});

export const ROOF_LABELS = Object.freeze({
  flat: 'Плоская',
  shed: 'Односкатная',
  gable: 'Двускатная',
  hip: 'Вальмовая',
});

export const ROOF_FORM_LABELS = Object.freeze({
  half: 'Полувальмовая',
  cross: 'Крестовая',
  compound: 'Составная',
});

export const FINISH_LABELS = Object.freeze({
  plain: 'Одно покрытие',
  base: 'Выделен цоколь / 1 этаж',
  entry: 'Акцент по оси входа',
  wings: 'Выделены крылья',
});

export const COMPOSITION_LABELS = Object.freeze({
  quiet: 'Сдержанный',
  balanced: 'С паузами',
  open: 'Больше света',
  legacy: 'Исходная сетка',
});

export const RHYTHM_LABELS = Object.freeze({
  regular: 'Регулярный',
  paired: 'Парный',
});

export const PROFILE_LABELS = Object.freeze({
  tall: 'Высокие окна',
  wide: 'Широкие окна',
  narrow: 'Узкие окна',
  band: 'Ленточные окна',
});

export const OP_LABELS = Object.freeze({
  split: 'Разделить окно',
  remove: 'Убрать окно',
  shift: 'Сдвинуть окно',
});

// Matches real outputs/gf861/panel.json: bar, compact, wing, t, bay, annex.
export const OUTLINE_LABELS = Object.freeze({
  bar: 'Прямоугольник',
  compact: 'Компактный',
  wing: 'Г-образный',
  t: 'Т-образный',
  bay: 'С эркером',
  annex: 'С пристройкой',
});

export const MATERIAL_LABELS = Object.freeze({
  plaster: 'Штукатурка',
  brick: 'Кирпич',
  siding: 'Сайдинг',
  wood: 'Дерево',
  stone: 'Камень',
  concrete: 'Бетон',
  metal: 'Металл',
  slats: 'Ламели',
  cassette: 'Кассеты',
  panel_grid: 'Панели',
  ashlar: 'Тёсаный камень',
  clinker: 'Клинкер',
});

const STYLE_BY_ID = new Map(profiles21.map((item) => [item.id, item.label]));
const VARIANT_BY_KEY = new Map(variants21.map((item) => [`${item.id}:${item.label}`, item.label]));
const DECOR_BY_CODE = new Map(catalog21.map(([code, group, priority, label]) => [code, { code, group, priority, label }]));

export const DECOR_CATALOG_MAP = Object.freeze(
  Object.fromEntries(catalog21.map(([code, group, _prio, label]) => [String(code), { group, label }])),
);

export const STYLE_MAP = Object.freeze(
  Object.fromEntries(profiles21.map((item) => [String(item.id), item.label])),
);

export const UI_LABELS = Object.freeze({
  methods: METHODS,
  briefs: BRIEFS,
  statuses: TASK_STATUS_LABELS,
  checks: CHECK_LABELS,
  gates: GATE_LABELS,
  roofs: ROOF_LABELS,
  roofForms: ROOF_FORM_LABELS,
  finishes: FINISH_LABELS,
  compositions: COMPOSITION_LABELS,
  rhythms: RHYTHM_LABELS,
  profiles: PROFILE_LABELS,
  ops: OP_LABELS,
  outlines: OUTLINE_LABELS,
  materials: MATERIAL_LABELS,
  styles: STYLE_MAP,
  decor: DECOR_CATALOG_MAP,
});

export function formatCheckLabel(key) {
  return CHECK_LABELS[key] ?? key;
}

export function formatGateLabel(key) {
  return GATE_LABELS[key] ?? key;
}

export function formatStyleLabel(style) {
  if (!style || typeof style !== 'object') return 'Штатный стиль';
  const base = STYLE_BY_ID.get(style.id) ?? `Стиль #${style.id}`;
  if (!style.variant) return `${base} (#${style.id})`;
  const key = `${style.id}:${style.variant}`;
  const variant = VARIANT_BY_KEY.get(key) ?? style.variant;
  return `${base} · ${variant}`;
}

export function formatDecorLabel(code) {
  const num = Number(code);
  const entry = DECOR_BY_CODE.get(num);
  return entry ? `#${num} ${entry.label}` : `#${num}`;
}

export function safeSlug(value) {
  const raw = String(value ?? '').trim();
  const slug = raw
    .replaceAll('..', '-')
    .replace(/[^a-zA-Z0-9_-]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '');
  if (!slug) {
    throw new Error(`Некорректный идентификатор для имени файла: ${raw}`);
  }
  return slug;
}

export function buildStudioHref(project, query = '') {
  if (!project || typeof project !== 'object' || !project.input) {
    throw new Error('Для ссылки на 3D Studio 3.7 требуется валидный snapshot25 с полем input');
  }
  const encoded = encodeURIComponent(JSON.stringify(project));
  return `studio/index.html${query}#gf25=${encoded}`;
}

export function decodeStudioHref(href) {
  if (typeof href !== 'string' || !href.includes('#gf25=')) {
    throw new Error(`Некорректная ссылка Studio 3.7: ${href}`);
  }
  const payload = href.split('#gf25=', 2)[1];
  return JSON.parse(decodeURIComponent(payload));
}

export function isValidTrial(trial) {
  return Boolean(trial && trial.result && trial.result.ok === true && trial.result.project && trial.result.project.input);
}

export function validPortfolioSlots(task) {
  if (!task || !Array.isArray(task.portfolio) || !Array.isArray(task.trials)) return [];
  const bySlot = new Map(task.trials.map((t) => [t.slot, t]));
  return task.portfolio.filter((slot) => {
    const trial = bySlot.get(slot);
    return isValidTrial(trial) && trial.eligible !== false;
  });
}

// Strict: an empty portfolio NEVER falls back to non-portfolio valid trials.
export function pickRecommended(task) {
  const slots = validPortfolioSlots(task);
  if (slots.length === 0) return null;
  const bySlot = new Map(task.trials.map((t) => [t.slot, t]));
  return bySlot.get(slots[0]) ?? null;
}

export function classifyTask(task) {
  if (!task || !Array.isArray(task.trials) || task.trials.length === 0) {
    return TASK_STATUS.MISSING;
  }
  const portfolioSlots = validPortfolioSlots(task);
  if (portfolioSlots.length >= 2) return TASK_STATUS.PORTFOLIO;
  if (portfolioSlots.length === 1) return TASK_STATUS.SINGLE;
  const validTrials = task.trials.filter(isValidTrial);
  if (validTrials.length > 0) return TASK_STATUS.VALID_ONLY;
  return TASK_STATUS.ALL_FAILED;
}

// Strict win rule: empty portfolio always loses to non-empty;
// otherwise higher brief score wins, or larger portfolio on equal score.
export function compareRecommendations(leftTask, rightTask) {
  const aRec = pickRecommended(leftTask);
  const bRec = pickRecommended(rightTask);
  if (!aRec) return false;
  if (!bRec) return true;
  const aScore = Number(aRec.score ?? 0);
  const bScore = Number(bRec.score ?? 0);
  if (Math.abs(aScore - bScore) > 1e-9) return aScore > bScore;
  const aPort = validPortfolioSlots(leftTask).length;
  const bPort = validPortfolioSlots(rightTask).length;
  return aPort > bPort;
}
