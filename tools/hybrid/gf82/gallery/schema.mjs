export const JOB_LABELS = Object.freeze({
  roof: 'Крыша и дерево',
  color: 'Falu Red и дерево',
  garden: 'Свет и японский сад',
});

export const METHOD_LIST = Object.freeze([
  { id: 'customer', label: 'Заказчик (макс. S)', short: 'Заказчик' },
  { id: 'direct', label: 'Прямой ход', short: 'Прямой' },
  { id: 'weighted', label: 'Взвешенный (0.7S+0.3A)', short: '0.7S+0.3A' },
  { id: 'pareto', label: 'Парето', short: 'Парето' },
]);

export const METHOD_IDS = Object.freeze(new Set(METHOD_LIST.map((m) => m.id)));

export const VIEW_SIDES = Object.freeze({
  street: { id: 'street', label: 'Улица', dx: 0, dy: 0 },
  garden: { id: 'garden', label: 'Сад', dx: Math.PI, dy: 0.08 },
});

export const FRAMING_MODES = Object.freeze({
  house: { id: 'house', label: 'Дом', focus: true, baseZoom: 1.65 },
  plot: { id: 'plot', label: 'Участок', focus: false, baseZoom: 1.0 },
});

export const ZOOM_STEPS = Object.freeze([0.75, 1.0, 1.25, 1.55, 1.9, 2.3]);

export const RESEARCH_NOTE_RU =
  'Исследовательский вариант. Не является готовым проектом и не оценивает эстетику.';

export const NOT_CHECKED_NOTE_RU =
  'Автоматически не проверены расчёты конструкции, гидравлики, строительные нормы и независимая архитектурная оценка. В диагностике A учитываются 6 правил, отсутствие исходного пояса и входной вставки не штрафуется.';

export const ROOF_LABELS = Object.freeze({
  flat: 'плоская',
  shed: 'односкатная',
  hip: 'вальмовая',
  gable: 'двускатная',
});

export function formatRoofRu(roof) {
  if (!roof) return '—';
  return ROOF_LABELS[roof] || String(roof);
}

export function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export const REFUSAL_CODES = Object.freeze({
  load_failed: 'Не удалось загрузить data.json.',
  webgl_error: 'Сбой 3D-рендера Студии 3.7 (WebGL).',
});

const FIELD_LABELS = Object.freeze({
  'input.roof': 'тип крыши',
  'input.gableForm': 'конструкция скатов',
  'input.rise': 'высота кровли',
  'input.pitch': 'уклон кровли',
  'input.fold': 'излом скатов',
  'input.order': 'ориентир композиции',
  'input.theme': 'палитра',
  'input.material': 'основной материал',
  'input.secondary': 'дополнительная отделка',
  'input.finish': 'отделка',
  'input.decor': 'детали фасада',
  'input.fixed': 'окна',
  'input.bands': 'пояса фасада',
  'input.colors': 'цвета отделки',
  'yard.garden': 'стиль сада',
});

export function formatFieldRu(field) {
  if (!field) return '';
  if (FIELD_LABELS[field]) return FIELD_LABELS[field];
  if (field.startsWith('input.')) return 'параметр дома';
  if (field.startsWith('yard.')) return 'параметр участка';
  return field;
}

export function validateData(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error('invalid_schema: data.json must be an object');
  }
  if (!raw.summary || !raw.summary.known || !raw.summary.fresh) {
    throw new Error('invalid_schema: summary.known and summary.fresh are required');
  }
  if (!Array.isArray(raw.houses) || raw.houses.length === 0) {
    throw new Error('invalid_schema: houses must be a non-empty array');
  }
  for (const h of raw.houses) {
    if (!h || typeof h.id !== 'string' || !h.project || !Array.isArray(h.jobs)) {
      throw new Error('invalid_schema: invalid house entry');
    }
  }
  return raw;
}
