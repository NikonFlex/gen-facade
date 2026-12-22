export const METHODS = Object.freeze([
  { id: 'strict', label: '1. Старый допуск', short: '1. Старый' },
  { id: 'flow', label: '2. + Водосток', short: '2. + Водосток' },
  { id: 'trim', label: '3. + Детали', short: '3. + Детали' },
  { id: 'color', label: '4. + Контраст', short: '4. + Контраст' },
]);

export const AGENT_MODES = Object.freeze([
  { id: 'solo', label: 'Универсал' },
  { id: 'team', label: 'Команда (4 роли)' },
  { id: 'rules', label: 'Правила' },
]);

export const ALL_MODE_IDS = Object.freeze(
  new Set([...METHODS.map((m) => m.id), ...AGENT_MODES.map((m) => m.id)])
);

export const FILTERS = Object.freeze([
  { id: 'all', label: 'Все' },
  { id: 'flow_win', label: 'Выигрыш водостока' },
  { id: 'trim_win', label: 'Выигрыш деталей' },
  { id: 'color_win', label: 'Выигрыш контраста' },
  { id: 'has_exception', label: 'С исключением' },
  { id: 'has_agents', label: 'Агентная проба' },
]);

export const EXCEPTION_LABELS = Object.freeze({
  none: 'Без исключений (стандартный допуск)',
  flow: 'Экспериментальное исключение по водостоку (проверен путь воды к нижней кромке)',
  trim: 'Экспериментальное исключение по фронтонным деталям 110/112 при исчезновении фронтона',
  both: 'Оба экспериментальных исключения (водосток и фронтонные детали 110/112)',
});

export const REQUEST_NOTE_RU =
  'Заказчик хочет поменять тип крыши и выделить вход деревом. S даёт по 50 баллов за каждое пожелание. A показывает долю выполненных рекомендаций из шести. При равном S выбираем большее A.';

export const RESEARCH_NOTE_RU =
  'Исследовательская проверка зависимостей крыши и видимости входа. Автоматическая выдача проекта заказчику заблокирована.';

export const AGENTS_NOTE_RU =
  'Одна локальная Qwen решает задачу в двух режимах. На каждом из трёх знакомых домов у каждого режима четыре попытки. Модель читает текстовые ответы движка. Изображения ей не передаём.';

export const STRICT_REASON_LABELS = Object.freeze({
  outlets: 'уменьшилось число выпусков водостока',
  applied: 'пропали детали фасада или фронтона',
  'drain-uncovered': 'часть нижних кромок осталась без водостока',
  'low-rise': 'недостаточная высота кровли',
});

export const NOT_CHECKED_NOTE_RU =
  'Упрощённая геометрическая проверка не устанавливает достаточность сечений, уклон желоба, расчётный расход, конструктивную прочность, соответствие нормам или эстетику.';

export function formatStrictReasonRu(raw) {
  if (!raw) return '';
  const parts = String(raw)
    .split(/[;,+]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  const translated = parts.map((p) => STRICT_REASON_LABELS[p]).filter(Boolean);
  return translated.join(', ');
}

export function formatFlowPathsRu(paths) {
  if (!Array.isArray(paths) || paths.length === 0) return '';
  return paths
    .map((p) => {
      const plane = p?.plane ?? '?';
      const walls = Array.isArray(p?.walls) && p.walls.length > 0 ? p.walls.join(', ') : 'нет';
      return `плоскость ${plane} → стены ${walls}`;
    })
    .join('; ');
}

export function formatExceptionLabel(exceptionKey, isOk) {
  const key = exceptionKey || 'none';
  if (key === 'none' && !isOk) {
    return 'Без исключений (вариант не допущен)';
  }
  return EXCEPTION_LABELS[key] || EXCEPTION_LABELS.none;
}

export const VIEW_SIDES = Object.freeze({
  street: { id: 'street', label: 'Улица', dx: 0, dy: 0 },
  garden: { id: 'garden', label: 'Сад', dx: Math.PI, dy: 0.08 },
});

export const FRAMING_MODES = Object.freeze({
  house: { id: 'house', label: 'Дом', focus: true, baseZoom: 1.65 },
  plot: { id: 'plot', label: 'Участок', focus: false, baseZoom: 1.0 },
});

export const ZOOM_STEPS = Object.freeze([0.75, 1.0, 1.25, 1.55, 1.9, 2.3]);

export const ROOF_LABELS = Object.freeze({
  flat: 'плоская',
  shed: 'односкатная',
  hip: 'вальмовая',
  gable: 'двускатная',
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

export const REFUSAL_CODES = Object.freeze({
  load_failed: 'Не удалось загрузить data.json.',
  webgl_error: 'Сбой 3D-рендера Студии 3.7 (WebGL).',
});

export function formatRoofRu(roof) {
  if (!roof) return '—';
  return ROOF_LABELS[roof] || String(roof);
}

export function formatFieldRu(field) {
  if (!field) return '';
  if (FIELD_LABELS[field]) return FIELD_LABELS[field];
  if (field.startsWith('input.')) return 'параметр дома';
  if (field.startsWith('yard.')) return 'параметр участка';
  return field;
}

export function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function validateData(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error('invalid_schema: data.json must be an object');
  }
  if (!raw.summary || !raw.summary.strict || !raw.summary.flow) {
    throw new Error('invalid_schema: summary must contain strict, flow, trim, color');
  }
  if (!Array.isArray(raw.houses) || raw.houses.length === 0) {
    throw new Error('invalid_schema: houses must be a non-empty array');
  }
  return raw;
}
