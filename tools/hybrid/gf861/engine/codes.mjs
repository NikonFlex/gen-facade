export const DIAGNOSTIC_DIRECTIONS = Object.freeze({
 INVALID_HOUSE: 'Передайте валидный house={id,outline,project,plan,doors} с input.fixed=null и rooms=plan.zones.',
 INVALID_PROGRAM: 'Передайте объект program с полями style, decor, finish, roof, composition, rhythm, ops.',
 STYLE_NULL_NON_NATIVE: 'Используйте style={id,variant} либо укажите native:true для штатной программы.',
 UNKNOWN_STYLE: 'Выберите style.id из диапазона 1…24 по profiles21.',
 UNKNOWN_STYLE_VARIANT: 'Укажите variant=null или точный label из variants21 для выбранного style.id.',
 INVALID_ROOF: 'Укажите roof.type из flat/shed/gable/hip и совместимый roof.form (null/half/cross/compound).',
 INVALID_FINISH: 'Выберите finish из lib.finishes; для finish="wings" дом должен иметь крылья.',
 INVALID_BANDS: 'Задайте bands массивом полос с полями wall, from, to, bottom, top, role, material без пересечений.',
 INVALID_DECOR: 'Проверьте структуру decor: items/required/forbid без дубликатов, density 0…4, валидные overrides.',
 INVALID_OP: 'Используйте op из split/remove/shift; для shift укажите dx=-0.4 или dx=0.4.',
 OP_NATIVE_FORBIDDEN: 'В режиме native:true уберите ops (должен быть пустой массив).',
 OP_TARGET_MISSING: 'Проверьте (room, floor, wall, ordinal) — окна с таким индексом не существует.',
 OP_GEOMETRY_CONFLICT: 'Измените оператор окна: недостаточно ширины простенка, выход за комнату или последнее окно комнаты.',
 HIDDEN_SEARCH_FORBIDDEN: 'Отключите lightGoal и roofView.target; на один слот допускается не более 2 вызовов generate.',
 DOOR_INVARIANT: 'Сохраните исходные двери house.doors без сдвига и изменения состава.',
 WINDOW_NOT_MATERIALIZED: 'Подгоните окна под ограничения движка, чтобы все запрошенные окна материализовались.',
 ROOM_BOUNDARY: 'Удерживайте проёмы строго внутри границ своей комнаты и этажа.',
 PLAN_CHECK: 'Проверьте соответствие комнат, проёмов и этажности плану house.plan.',
 GRID_CHECK: 'Выровняйте проёмы по сетке 5 см, осям и не более чем 3 типоразмерам окон.',
 OWNER_CHECK_FAILED: 'Удерживайте принадлежность каждого окна его комнате из plan.zones.',
 CHECK31_FAILED: 'Устраните геометрическое нарушение примыканий, стоек, неконечных координат или пустых проёмов.',
 DECOR_REQUIRED_SKIPPED: 'Уберите неразместимый код из decor.required или измените крышу/стену/проёмы под его условия.',
 DECOR_CUT_UNSUPPORTED: 'Уберите код детали с вырезом стены (21/30/35/175) при фиксированных проёмах.',
 DECOR_SKIPPED: 'Проверьте ограничения размещения (крыша, дека, стена, запрет или конфликт объёма) для пропущенного кода.',
 SHUTTER_GAP: 'Сдвиньте окно от угла/соседа или уберите ставни, чтобы зазор до края стены был ≥ 0.15 м.',
 LIGHT_COVERAGE: 'Проверьте наличие расчёта освещённости для всех living/kitchen/bedroom комнат.',
 VISIBILITY_COVERAGE: 'Проверьте наличие расчёта видимости (201 точка) для всех спален.',
 VISIBILITY_UNKNOWN: 'Проверьте геометрию участка и стен: лучи видимости не должны давать unknown > 0.',
 ENGINE_REFUSAL: 'Скорректируйте конфликтующие параметры программы согласно сообщению движка.',
 QUALITY_HEADS: 'Выровняйте верх окон в пределах одного этажа.',
 QUALITY_RHYTHM: 'Согласуйте шаг осей окон внутри фасадного ряда.',
});

export function makeDiagnostic(code, detail, direction) {
 const resolved = direction ?? DIAGNOSTIC_DIRECTIONS[code] ?? DIAGNOSTIC_DIRECTIONS.ENGINE_REFUSAL;
 return detail ? {code, direction: resolved, detail} : {code, direction: resolved};
}

export class RefusalError extends Error {
 constructor(code, message, direction) {
  super(message);
  this.name = 'RefusalError';
  this.code = code;
  this.direction = direction ?? DIAGNOSTIC_DIRECTIONS[code] ?? DIAGNOSTIC_DIRECTIONS.ENGINE_REFUSAL;
 }
}
