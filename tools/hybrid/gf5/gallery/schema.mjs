export const GOALS = Object.freeze([
  { id: 'light', label: 'Свет', hint: 'Относительный рост минимального света по гостиным (L)' },
  { id: 'privacy', label: 'Приватность', hint: 'Доля убранных с улицы лучей к спальням (P)' },
  { id: 'balance', label: 'Баланс', hint: 'Среднее света и приватности ((L + P) / 2)' },
]);

export const GOAL_IDS = Object.freeze(new Set(GOALS.map((g) => g.id)));

export const FILTERS = Object.freeze([
  { id: 'all', label: 'Все дома' },
  { id: 'diff_result', label: 'Разный выбор' },
  { id: 'net_win', label: 'Сеть выиграла' },
  { id: 'prog_win', label: 'Программный выиграл' },
  { id: 'improved', label: 'Есть улучшение' },
  { id: 'no_gain', label: 'Оставлен исходник' },
  { id: 'has_refusals', label: 'Есть отказы' },
  { id: 'oracle_gap', label: 'Запас до перебора' },
]);

export const VIEW_SIDES = Object.freeze({
  street: { id: 'street', label: 'Улица', dx: 0, dy: 0 },
  garden: { id: 'garden', label: 'Сад', dx: Math.PI, dy: 0.08 },
});

export const FRAMING_MODES = Object.freeze({
  house: { id: 'house', label: 'Дом', focus: true, baseZoom: 1.65 },
  plot: { id: 'plot', label: 'Участок', focus: false, baseZoom: 1.0 },
});

export const ZOOM_STEPS = Object.freeze([0.75, 1.0, 1.25, 1.55, 1.9, 2.3]);

export const METHOD_ROLES = Object.freeze({
  BASE: 'base',
  NETWORK: 'network',
  OTHER_NET: 'other_net',
  PROGRAMMATIC: 'programmatic',
  ORACLE: 'oracle',
  RANDOM: 'random',
});

export const SCORE_EXPLANATION_RU =
  'Оценка (балл 0…100): L = min(1, Δ / исходное) — относительный рост минимального света гостиных с потолком L = 1; ' +
  'P — доля убранных с улицы лучей к спальням (при нуле лучей P = 0). ' +
  '«Свет» = L, «Приватность» = P, «Баланс» = (L + P) / 2. Исходник = 0, отказ проверки = 0. ' +
  'Итог умножен на 100.';

export const REFUSAL_CODES = Object.freeze({
  missing_input: 'Не найден входной файл для сборки галереи.',
  invalid_schema: 'Входные данные не соответствуют контракту.',
  missing_house: 'Дом отсутствует в index.json или файле замеров.',
  edit_failed: 'Не удалось применить правку edit.apply к исходному проекту.',
  load_failed: 'Не удалось загрузить данные дома в браузере.',
  webgl_error: 'Сбой 3D-рендера Студии 3.7 (WebGL).',
});

const NEURAL_METHODS = new Set(['mlp1', 'mlp2']);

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

export function validateGallery(raw) {
  if (!raw || typeof raw !== 'object') {
    throw refusal('invalid_schema', 'gallery.json must be an object');
  }
  if (typeof raw.title !== 'string' || typeof raw.summary !== 'string' || typeof raw.network !== 'string') {
    throw refusal('invalid_schema', 'gallery.json requires title, summary, network');
  }
  if (!Array.isArray(raw.methods) || raw.methods.length === 0) {
    throw refusal('invalid_schema', 'gallery.json requires non-empty methods array');
  }
  if (!Array.isArray(raw.cases) || raw.cases.length === 0) {
    throw refusal('invalid_schema', 'gallery.json requires non-empty cases array');
  }
  for (const m of raw.methods) {
    if (!m || typeof m.method !== 'string' || typeof m.label !== 'string') {
      throw refusal('invalid_schema', 'method entry requires method and label');
    }
    assertFinite(m.score, `methods[${m.method}].score`);
    assertFinite(m.improved, `methods[${m.method}].improved`);
  }
  for (const c of raw.cases) {
    validateCaseEntry(c);
  }
  return raw;
}

function validateCaseEntry(c) {
  if (!c || typeof c.id !== 'string' || !GOAL_IDS.has(c.goal) || typeof c.method !== 'string') {
    throw refusal('invalid_schema', 'case entry requires valid id, goal, method');
  }
  if (!Number.isInteger(c.action) || c.action < 0) {
    throw refusal('invalid_schema', `cases[${c.id}].action must be integer >= 0`);
  }
  assertFinite(c.score, `cases[${c.id}].score`);
  if (c.attempts !== undefined) {
    if (!Array.isArray(c.attempts) || !c.attempts.every((a) => Number.isInteger(a) && a >= 1)) {
      throw refusal('invalid_schema', `cases[${c.id}].attempts must be array of positive integers`);
    }
  }
}

export function validateIndex(raw) {
  if (!Array.isArray(raw) || raw.length === 0) {
    throw refusal('invalid_schema', 'index.json must be non-empty array');
  }
  for (const item of raw) {
    if (!item || typeof item.id !== 'string' || typeof item.dir !== 'string') {
      throw refusal('invalid_schema', 'index entry requires id and dir');
    }
  }
  return raw;
}

export function validateActions(raw) {
  if (!Array.isArray(raw) || raw.length === 0) {
    throw refusal('invalid_schema', 'actions.json must be non-empty array');
  }
  for (const a of raw) {
    if (!a || !Number.isInteger(a.id) || a.id < 1) {
      throw refusal('invalid_schema', 'action requires integer id >= 1');
    }
    assertFinite(a.living, `action[${a.id}].living`);
    assertFinite(a.standard, `action[${a.id}].standard`);
    assertFinite(a.shift, `action[${a.id}].shift`);
  }
  return raw;
}

export function validateRow(raw, houseId) {
  if (!raw || typeof raw !== 'object' || !raw.base || !Array.isArray(raw.trials)) {
    throw refusal('invalid_schema', `rows/${houseId}.json requires base and trials`);
  }
  assertFinite(raw.base.living, `rows/${houseId}.base.living`);
  assertFinite(raw.base.privateRays, `rows/${houseId}.base.privateRays`);
  return raw;
}

export function classifyMethodRole(method, network) {
  if (method === 'base') return METHOD_ROLES.BASE;
  if (method === 'oracle') return METHOD_ROLES.ORACLE;
  if (method === 'random') return METHOD_ROLES.RANDOM;
  if (method === network) return METHOD_ROLES.NETWORK;
  if (NEURAL_METHODS.has(method)) return METHOD_ROLES.OTHER_NET;
  return METHOD_ROLES.PROGRAMMATIC;
}

export function pickStrongestProgrammatic(methods, caseMethods, network) {
  const candidates = methods.filter(
    (m) => classifyMethodRole(m.method, network) === METHOD_ROLES.PROGRAMMATIC && caseMethods.has(m.method)
  );
  if (candidates.length === 0) {
    const fallback = methods.find((m) => m.method !== 'base' && m.method !== network && caseMethods.has(m.method));
    return fallback ? fallback.method : 'base';
  }
  candidates.sort((a, b) => b.score - a.score);
  return candidates[0].method;
}

export function formatActionBodyRu(action) {
  if (!action || action.id === 0) return 'без правки';
  const parts = [];
  if (action.living !== 0) parts.push(`гостиные ${action.living > 0 ? '+' : ''}${action.living} см`);
  if (action.standard !== 0) parts.push(`прочие ${action.standard > 0 ? '+' : ''}${action.standard} см`);
  if (action.shift !== 0) parts.push(`сдвиг ${action.shift > 0 ? '+' : ''}${action.shift} см`);
  return parts.length ? parts.join(', ') : 'без смещения';
}

export function formatActionRu(action) {
  if (!action || action.id === 0) return 'Без правки';
  return `#${action.id}: ${formatActionBodyRu(action)}`;
}
