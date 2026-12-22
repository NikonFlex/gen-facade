export const GOALS = Object.freeze([
  { id: 'light', label: 'Свет гостиной', short: 'Свет' },
  { id: 'privacy', label: 'Приватность спальни', short: 'Приватность' },
  { id: 'garden', label: 'Панорама в сад', short: 'Сад' },
]);

export const GOAL_LABELS = Object.freeze({
  light: 'Свет гостиной',
  privacy: 'Приватность спальни',
  garden: 'Панорама в сад',
  balance: 'Универсальный баланс',
});

export const GOAL_IDS = Object.freeze(new Set(GOALS.map((g) => g.id)));

export const GARDEN_METRIC_NOTE_RU =
  'Метрика «сад» = площадь окон гостиных на стороне сада (м²), а не оценка вида.';

export const SCORE_EXPLANATION_RU =
  'Балл — процент улучшения по настоящей цели заказчика относительно исходного дома. ' +
  'Метод сохраняет лучшее состояние по своей целевой метрике, поэтому при ошибке понимания ' +
  'процент по настоящей цели может снижаться. Отказ проверки не перезаписывает лучший проект.';

export const EXTRA_MODE_BANNER_RU =
  'Ещё 36 домов · тот же набор просьб · без повторного вызова Qwen';

export const FINE_MODE_BANNER_RU =
  'Дополнительная проверка · 48 домов · сдвиги окна спальни +5, −5 и +10 см · Qwen выбирает только цель';

export const PRECISION_LABELS = Object.freeze({
  int8: 'Первичный опыт · Qwen INT8',
  reference: 'Дополнительный опыт · Qwen без INT8',
});

export const PRECISION_SWITCH_LABELS = Object.freeze({
  int8: 'Версия без INT8',
  reference: 'Версия INT8',
});

export const STEP_OUTCOMES = Object.freeze({
  BASE: 'base',
  ACCEPTED: 'accepted',
  REFUSED: 'refused',
  REJECTED: 'rejected',
});

export const VIEW_SIDES = Object.freeze({
  street: { id: 'street', label: 'Улица', dx: 0, dy: 0 },
  garden: { id: 'garden', label: 'Сад', dx: Math.PI, dy: 0.08 },
});

export const FRAMING_MODES = Object.freeze({
  house: { id: 'house', label: 'Дом', focus: true, baseZoom: 1.65 },
  plot: { id: 'plot', label: 'Участок', focus: false, baseZoom: 1.0 },
});

export const ZOOM_STEPS = Object.freeze([0.75, 1.0, 1.25, 1.55, 1.9, 2.3]);

export const METHOD_HINTS = Object.freeze({
  agent: 'Локальная модель Qwen: определяет цель по тексту и выбирает второй инструмент после ответа движка',
  fixed: 'Универсальный алгоритм без текста: проверяет три разных инструмента (0, 5, 7) и оставляет лучший по среднему трёх метрик',
  keyword: 'Правила по ключевым словам текста: фиксируют цель и проверяют три варианта одного инструмента',
  blind: 'Qwen выбирает цель один раз и проверяет три варианта без перепланирования',
  oracle: 'Эталонная цель: заранее известная настоящая цель заказчика (контроль правильного понимания, не верхняя граница)',
});

export const REFUSAL_CODES = Object.freeze({
  missing_input: 'Не найден входной файл для сборки показа.',
  invalid_schema: 'Данные data.json не соответствуют контракту GF7.',
  load_failed: 'Не удалось загрузить data.json в браузере.',
  webgl_error: 'Сбой 3D-рендера Студии 3.7 (WebGL).',
});

export function refusal(code, detail) {
  const err = new Error(`${code}: ${detail}`);
  err.code = code;
  return err;
}

function assertFinite(value, label) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw refusal('invalid_schema', `${label} must be finite number`);
  }
}

export function classifyStepOutcome(step) {
  if (!step) return STEP_OUTCOMES.BASE;
  if (!step.ok) return STEP_OUTCOMES.REFUSED;
  if (step.accepted) return STEP_OUTCOMES.ACCEPTED;
  return STEP_OUTCOMES.REJECTED;
}

export function validateData(raw) {
  if (!raw || typeof raw !== 'object') {
    throw refusal('invalid_schema', 'data.json must be an object');
  }
  if (typeof raw.summary !== 'string') {
    throw refusal('invalid_schema', 'data.json requires string summary');
  }
  if (!Array.isArray(raw.methods) || raw.methods.length === 0) {
    throw refusal('invalid_schema', 'data.json requires non-empty methods array');
  }
  if (!Array.isArray(raw.houses) || raw.houses.length === 0) {
    throw refusal('invalid_schema', 'data.json requires non-empty houses array');
  }
  for (const m of raw.methods) {
    if (!m || typeof m.id !== 'string' || typeof m.label !== 'string') {
      throw refusal('invalid_schema', 'method requires id and label');
    }
    assertFinite(m.mean, `methods[${m.id}].mean`);
    assertFinite(m.improved, `methods[${m.id}].improved`);
  }
  for (const h of raw.houses) {
    validateHouse(h);
  }
  return raw;
}

function validateHouse(h) {
  if (!h || typeof h.id !== 'string' || typeof h.title !== 'string' || !h.base || !Array.isArray(h.jobs)) {
    throw refusal('invalid_schema', 'house requires id, title, base, jobs');
  }
  if (!h.base.project || !h.base.result) {
    throw refusal('invalid_schema', `houses[${h.id}].base requires project and result`);
  }
  assertFinite(h.base.result.living, `houses[${h.id}].base.result.living`);
  assertFinite(h.base.result.privateRays, `houses[${h.id}].base.result.privateRays`);
  assertFinite(h.base.result.garden, `houses[${h.id}].base.result.garden`);
  for (const job of h.jobs) {
    if (!job || !GOAL_IDS.has(job.goal) || typeof job.text !== 'string' || !job.runs) {
      throw refusal('invalid_schema', `houses[${h.id}] contains invalid job`);
    }
  }
}
