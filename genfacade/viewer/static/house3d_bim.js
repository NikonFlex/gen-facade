// @ts-check
// Каталог BIM-метаданных 25 типов элементов 3D-модели, выбор по лучу и форматирование карточки (gf#654).
// Единый источник подписей для house3d.js и studio.js — без дублирования таблиц.

export const BIM_LABELS = {
  IfcWall: "Стена",
  IfcRoof: "Кровля",
  IfcWindow: "Окно",
  IfcDoor: "Дверь",
  GarageDoor: "Гаражные ворота",
  Skylight: "Мансардное окно",
  GableWindow: "Окно во фронтоне",
  Molding: "Наличник",
  Shutter: "Ставня",
  Sill: "Подоконник",
  Canopy: "Козырёк",
  Porch: "Крыльцо",
  Plinth: "Цоколь",
  Cornice: "Карниз",
  WallZone: "Зона отделки",
  WallDecor: "Декор стены",
  Gable: "Фронтон",
  RoofBoard: "Лобовая доска",
  Chimney: "Дымовая труба",
  Gutter: "Водосточный жёлоб",
  Downspout: "Водосточная труба",
  AwningRoof: "Кровля навеса",
  Deck: "Настил террасы",
  Column: "Колонна навеса",
  Railing: "Ограждение террасы",
};

// Вид части террасы (gf#539) → вид библиотеки для рельефа материала и BIM-карточки.
export const MEMBER_KIND = {
  post: "wood", "post-light": "plaster", "post-stone": "stone", "post-brace": "wood",
  metal: "metal", rail: "wood", "rail-pane": "glass",
};

const SHAPES = {
  louver: "Жалюзи", board: "Доска", batten_z: "Z-планка", panel: "Филёнка",
  shelf: "Полка", wedge: "С отливом", slab: "Плита", gable: "Двускатный",
  bracket: "На кронштейнах", arched: "Арочный", posts: "На столбах",
};
const ROLES = {
  main: "Основная", secondary: "Вторая отделка", accent: "Акцент", belt: "Пояс", plinth: "Цоколь",
};
const DECOR_KINDS = {
  half_timber: "Фахверк", timber: "Фахверк", quoins: "Угловой руст", pilasters: "Пилястры",
};
const DECOR_PARTS = {
  post: "Стойка", rail: "Ригель", brace: "Укосина", quoin: "Камень руста",
  base: "База", shaft: "Ствол", capital: "Капитель",
};
const MEMBER_PARTS = {
  post: "Деревянный столб", "post-light": "Колонна", "post-stone": "Каменный постамент",
  "post-brace": "Подкос", metal: "Металлическая стойка", rail: "Ограждение",
  "rail-pane": "Стеклянный экран", column: "Угловая колонна",
};
const LEAF_SIDES = { left: "Левая", right: "Правая" };
const RELIEF_TYPES = {
  plinth: "Plinth", cornice: "Cornice", sill: "Sill", canopy: "Canopy", porch: "Porch",
};
const OPENING_TYPES = {
  door: "IfcDoor", garage_door: "GarageDoor", window: "IfcWindow",
};

const r2 = (v) => (v == null || Number.isNaN(Number(v)) ? null : +Number(v).toFixed(2));
const kindOf = (kinds, id) => (id != null && kinds ? (kinds.get(id) ?? null) : null);

function footprintSpan(ring) {
  if (!ring?.length) return [null, null];
  const xs = ring.map(([x]) => x), ys = ring.map(([, y]) => y);
  return [r2(Math.max(...xs) - Math.min(...xs)), r2(Math.max(...ys) - Math.min(...ys))];
}

function poly3Span(points) {
  if (!points?.length) return [null, null];
  const xs = points.map(([x]) => x), ys = points.map(([, y]) => y), zs = points.map(([, , z]) => z);
  const dx = Math.max(...xs) - Math.min(...xs), dy = Math.max(...ys) - Math.min(...ys);
  const dz = Math.max(...zs) - Math.min(...zs);
  return [r2(Math.hypot(dx, dy)), r2(Math.hypot(dz, Math.min(dx, dy)))];
}

function segLen(a, za, b, zb) {
  if (!a || !b) return null;
  return r2(Math.hypot(b[0] - a[0], b[1] - a[1], (zb ?? 0) - (za ?? 0)));
}

export function bimWall(w, kinds) {
  return {
    type: "IfcWall", side: w.side, length_m: r2(w.length_m), height_m: r2(w.height_m),
    material: w.material ?? null, kind: kindOf(kinds, w.material), color: w.color ?? null,
  };
}

export function bimRoof(roof, eavesM, kinds) {
  return {
    type: "IfcRoof", material: roof.material ?? null, kind: kindOf(kinds, roof.material),
    color: roof.color ?? null, thickness_m: r2(roof.thickness_m), eaves_m: r2(eavesM),
  };
}

export function bimGable(roof, kinds) {
  return {
    type: "Gable", material: roof.wall_material ?? null,
    kind: kindOf(kinds, roof.wall_material), color: roof.wall ?? null,
  };
}

export function bimRoofOpening(type, shape, color) {
  const [width_m, height_m] = poly3Span(shape);
  return { type, width_m, height_m, kind: "glass", color: color ?? null };
}

export function bimRoofBoard(part, lengthM, color) {
  return { type: "RoofBoard", part, length_m: r2(lengthM), color: color ?? null };
}

export function bimOpening(side, o) {
  const type = OPENING_TYPES[o.cls] ?? "IfcWindow";
  return {
    type, side, width_m: r2(o.x1 - o.x0), height_m: r2(o.y1 - o.y0),
    sill_m: type === "IfcWindow" ? r2(o.y0) : null, reveal_m: r2(o.reveal_m),
    frame_color: o.frame_color ?? null, door_style: o.door_style ?? null,
  };
}

export function bimTrim(side, t, kinds) {
  const isMolding = t.cls === "molding";
  return {
    type: isMolding ? "Molding" : "Shutter", side,
    width_m: r2(t.x1 - t.x0), height_m: r2(t.y1 - t.y0),
    depth_m: r2(t.project_m), frame_w_m: isMolding ? r2(t.width_m) : null,
    shape: isMolding ? null : (t.shape ?? null),
    leaf_side: isMolding ? null : (t.side ?? null),
    material: t.material ?? null, kind: kindOf(kinds, t.material), color: t.color ?? null,
  };
}

export function bimRelief(side, r, kinds) {
  const key = r.role ?? r.cls;
  const type = RELIEF_TYPES[key] ?? "Cornice";
  const span = r2(r.x1 - r.x0), height_m = r2(r.y1 - r.y0);
  const linear = type === "Plinth" || type === "Cornice" || type === "Sill";
  return {
    type, side,
    length_m: linear ? span : null, width_m: linear ? null : span, height_m,
    depth_m: r2(r.depth), shape: r.shape ?? null, steps: r.steps ?? null,
    material: r.material ?? null, kind: kindOf(kinds, r.material), color: r.color ?? null,
  };
}

export function bimWallZone(side, z) {
  return {
    type: "WallZone", side, role: z.role ?? null,
    material: z.material ?? null, kind: z.kind ?? null, color: z.color ?? null,
  };
}

export function bimWallDecor(side, decorKind, d) {
  return {
    type: "WallDecor", side, decor_kind: decorKind ?? null,
    part: d.part ?? null, depth_m: r2(d.depth), color: d.color ?? null,
  };
}

export function bimChimney(c) {
  const [width_m, depth_m] = footprintSpan(c.footprint);
  return {
    type: "Chimney", width_m, depth_m, z0_m: r2(c.z0), z1_m: r2(c.z1),
    height_m: r2((c.z1 ?? 0) - (c.z0 ?? 0)), color: c.color ?? null,
  };
}

export function bimGutter(g) {
  const za = g.za ?? g.z ?? 0, zb = g.zb ?? g.z ?? 0;
  return {
    type: "Gutter", length_m: segLen(g.a, za, g.b, zb),
    diameter_m: r2(g.size), kind: "metal", color: g.color ?? null,
  };
}

export function bimDownspout(p) {
  const zs = (p.path || []).map((pt) => pt[2]);
  const height_m = zs.length ? r2(Math.max(...zs) - Math.min(...zs)) : r2(p.z_top);
  const diameter_m = r2(p.diameter ?? (p.radius != null ? p.radius * 2 : null));
  return { type: "Downspout", height_m, diameter_m, kind: "metal", color: p.color ?? null };
}

export function bimAwningRoof(a, kinds, part = null) {
  return {
    type: "AwningRoof", part, length_m: r2(a?.length),
    material: a?.material ?? null, kind: kindOf(kinds, a?.material), color: a?.color ?? null,
  };
}

export function bimDeck(d) {
  const [width_m, depth_m] = footprintSpan(d.footprint);
  return {
    type: "Deck", width_m, depth_m, z0_m: r2(d.z0), z1_m: r2(d.z1),
    height_m: r2((d.z1 ?? 0) - (d.z0 ?? 0)), kind: d.kind ?? null, color: d.color ?? null,
  };
}

export function bimColumn(m) {
  return {
    type: "Column", part: m.part ?? "post",
    height_m: segLen(m.a, m.za, m.b, m.zb), section_m: r2(Math.max(m.ta ?? 0, m.tb ?? 0) || null),
    kind: MEMBER_KIND[m.part] ?? "wood", color: m.color ?? null,
  };
}

export function bimPost(p) {
  return {
    type: "Column", part: "post", height_m: r2(p.z1), section_m: r2(p.size),
    kind: "wood", color: p.color ?? null,
  };
}

export function bimRailing(m) {
  const h = r2(Math.abs((m.zb ?? 0) - (m.za ?? 0)) || null);
  const len = r2(Math.hypot((m.b?.[0] ?? 0) - (m.a?.[0] ?? 0), (m.b?.[1] ?? 0) - (m.a?.[1] ?? 0)) || null);
  return {
    type: "Railing", part: m.part ?? "rail", length_m: len, height_m: h,
    kind: MEMBER_KIND[m.part] ?? "wood", color: m.color ?? null,
  };
}

function isVisible(obj) {
  for (let cur = obj; cur; cur = cur.parent) {
    if (cur.visible === false) return false;
  }
  return true;
}

// Выбор по лучу: пропускаем линии и скрытые слои; если ближайший видимый меш — антураж (без bim),
// возвращаем null, не пробивая сквозь дерево или землю к стене за ними.
export function pickBim(hits) {
  for (const hit of hits || []) {
    const obj = hit?.object;
    if (!obj || !obj.isMesh || !isVisible(obj)) continue;
    let cur = obj;
    while (cur && !cur.userData?.bim) cur = cur.parent;
    return cur?.userData?.bim ? cur : null;
  }
  return null;
}

const TITLE_BY_PART = {
  RoofBoard: { fascia: "Лобовая доска", ridge: "Коньковая планка" },
  AwningRoof: { gable: "Фронтон навеса" },
};

function bimTitle(bim) {
  const base = TITLE_BY_PART[bim.type]?.[bim.part] ?? BIM_LABELS[bim.type] ?? bim.type;
  return `${base}${bim.side != null ? ` · сторона ${bim.side + 1}` : ""}`;
}

function sizeRows(bim, rows) {
  if (bim.type === "IfcWall" && bim.length_m != null && bim.height_m != null) {
    rows.push(["Стена", `${bim.length_m} × ${bim.height_m} м`]);
    return;
  }
  if (bim.z0_m != null && bim.width_m != null && bim.depth_m != null) {
    rows.push(["План", `${bim.width_m} × ${bim.depth_m} м`]);
    if (bim.height_m != null && bim.height_m > 0) rows.push(["Высота", `${bim.height_m} м`]);
    return;
  }
  if (bim.width_m != null && bim.height_m != null) {
    rows.push(["Размер", `${bim.width_m} × ${bim.height_m} м`]);
  } else {
    if (bim.length_m != null && bim.length_m > 0) rows.push(["Длина", `${bim.length_m} м`]);
    if (bim.height_m != null && bim.height_m > 0) rows.push(["Высота", `${bim.height_m} м`]);
  }
  if (bim.depth_m != null && bim.depth_m > 0) rows.push(["Вынос", `${bim.depth_m} м`]);
}

export function formatBimCard(bim, options = null) {
  const kindLabel = (k) => (k ? (options?.kind?.[k] ?? k) : null);
  const rows = [];
  if (bim.role) rows.push(["Роль", ROLES[bim.role] ?? bim.role]);
  if (bim.decor_kind) rows.push(["Стиль декора", DECOR_KINDS[bim.decor_kind] ?? bim.decor_kind]);
  if (bim.part && !TITLE_BY_PART[bim.type]?.[bim.part]) {
    const table = bim.type === "WallDecor" ? DECOR_PARTS : MEMBER_PARTS;
    rows.push(["Элемент", table[bim.part] ?? bim.part]);
  }
  if (bim.shape) rows.push(["Форма", SHAPES[bim.shape] ?? bim.shape]);
  if (bim.leaf_side) rows.push(["Створка", LEAF_SIDES[bim.leaf_side] ?? bim.leaf_side]);
  sizeRows(bim, rows);
  if (bim.frame_w_m != null) rows.push(["Ширина рамки", `${bim.frame_w_m} м`]);
  if (bim.section_m != null) rows.push(["Сечение", `${bim.section_m} м`]);
  if (bim.diameter_m != null) rows.push(["Диаметр", `${bim.diameter_m} м`]);
  if (bim.sill_m != null && bim.sill_m > 0) rows.push(["Подоконник", `+${bim.sill_m} м`]);
  if (bim.reveal_m != null) rows.push(["Откос", `${bim.reveal_m} м`]);
  if (bim.steps != null) rows.push(["Ступеней", String(bim.steps)]);
  if (bim.thickness_m != null) rows.push(["Толщина", `${bim.thickness_m} м`]);
  if (bim.eaves_m != null) rows.push(["Карниз", `+${bim.eaves_m} м`]);
  if (bim.z0_m != null && bim.z1_m != null) rows.push(["Отметки", `${bim.z0_m}…${bim.z1_m} м`]);
  if (bim.kind) rows.push(["Материал", kindLabel(bim.kind)]);
  if (bim.door_style) rows.push(["Полотно", options?.door?.[bim.door_style] ?? bim.door_style]);
  if (bim.color || bim.frame_color) rows.push(["Цвет", bim.color || bim.frame_color]);
  return { title: bimTitle(bim), rows };
}
