export const TASK_STATEMENT_RU = 'Больше света в гостиной и меньше обзора спален с улицы';

export const SCORE_EXPLANATION_RU =
  'Балл (0…100): L = min(1, Δ / исходное) — рост минимального света самой тёмной гостиной с потолком L = 1; ' +
  'P — доля убранных лучей с улицы к спальням (при нуле лучей P = 0). ' +
  'Общий балл = 100 × (L + P) / 2. Исходник = 0; при отказе проверки или отсутствии улучшения сохраняется лучшее состояние.';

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
  agent: 'Локальная модель Qwen с проверкой каждого шага и возвратом к лучшему',
  blind: 'Та же LLM без обратной связи от геометрических и световых проверок',
  rules: 'Адаптивные программные правила под текущие метрики дома',
  net: 'Малая нейросеть ранжирует правки до проверок',
  greedy: 'Фиксированный порядок по обучающим домам с предварительной проверкой зазоров',
});

export const REFUSAL_CODES = Object.freeze({
  missing_input: 'Не найден входной файл для сборки демонстрации.',
  invalid_schema: 'Данные data.json не соответствуют контракту GF6.',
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
    if (!h || typeof h.id !== 'string' || typeof h.title !== 'string' || !h.base || !h.runs) {
      throw refusal('invalid_schema', 'house requires id, title, base, runs');
    }
    assertFinite(h.base.lux, `houses[${h.id}].base.lux`);
    assertFinite(h.base.rays, `houses[${h.id}].base.rays`);
    assertFinite(h.base.score, `houses[${h.id}].base.score`);
    if (!h.base.project || typeof h.base.project !== 'object') {
      throw refusal('invalid_schema', `houses[${h.id}].base.project required`);
    }
  }
  return raw;
}
