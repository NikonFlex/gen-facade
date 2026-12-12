// Размеры и развёртка текстур дома объёмом (gf#353): чистые функции без three.js и DOM — тесты
// tests/js/house3d_texture.test.mjs. Рисунок материала — тот же, что на листе: размеры швов в
// метрах лежат в [patterns] конфига библиотеки, сюда они приходят уже в SVG-ячейке.

const FLAT = 1e-6;  // |n.y| меньше — грань вертикальная: у стены над карнизом нет «вверх по скату»

// Пикселей на метр у текстур стен: желаемые px_per_m, но чтобы длинная стена влезла в
// `maxSide` (MAX_TEXTURE_SIZE у телефона бывает 4096, а [house3d] ещё и ставит свой потолок) и
// все стены вместе — в `budgetPx` (память: 4 байта на пиксель). Один шаг на все стены — плотность
// рисунка на всех сторонах дома одна.
export function wallScale(walls, pxPerM, maxSide, budgetPx) {
  const longest = Math.max(...walls.map(([length, height]) => Math.max(length, height)));
  const area = walls.reduce((sum, [length, height]) => sum + length * height, 0);
  return Math.min(pxPerM, maxSide / longest, Math.sqrt(budgetPx / area));
}

// Размер текстуры в пикселях: целый, не меньше одного.
export function pixels(sizeM, pxPerM) {
  return Math.max(1, Math.round(sizeM * pxPerM));
}

// Вид материала (config/library.toml) → рельеф поверхности для режима «Презентация» (gf#396):
// шероховатость, металличность, сила карты рельефа и характер зёрен. Видов много, а рельефов —
// шесть, поэтому таблиц две. Нет вида — гладкая штукатурка без рельефа.
const GRAIN = {
  brick: "brick", brick_1_5: "brick", brick_long: "brick", clinker: "brick", ashlar: "brick",
  stone: "stone", concrete: "plaster",
  wood: "wood", log: "wood", blockhouse: "wood", imitation_timber: "wood",
  siding: "wood", siding_narrow: "wood", siding_wide: "wood", siding_dutch: "wood",
  board_batten: "wood", board_batten_narrow: "wood",
  metal: "metal", profiled_sheet: "metal", metal_roof: "metal", metal_tile: "metal",
  tile_roof: "tile", shingle_roof: "tile", ondulin: "tile",
};
// gf#529, хозяин 11.12.2026: «материалы все бликуют» — штукатурка, кирпич, камень, дерево и
// черепица матовые (roughness 0.84–0.95, metalness 0), лёгкий отблеск остаётся только у металла.
const SURFACE = {
  brick: { roughness: 0.94, metalness: 0, bump: 1.0, normal: 1.0, rough: 0.35, tile_m: 0.5 },
  stone: { roughness: 0.93, metalness: 0, bump: 0.75, normal: 0.9, rough: 0.3, tile_m: 0.8 },
  wood: { roughness: 0.86, metalness: 0, bump: 0.6, normal: 0.7, rough: 0.2, tile_m: 0.5 },
  metal: { roughness: 0.45, metalness: 0.5, bump: 0.2, normal: 0.5, rough: 0.1, tile_m: 0.6 },
  tile: { roughness: 0.86, metalness: 0, bump: 0.65, normal: 0.8, rough: 0.2, tile_m: 0.7 },
  plaster: { roughness: 0.94, metalness: 0, bump: 0.18, normal: 0.25, rough: 0.12, tile_m: 1.0 },
};

// surfaceOf: рельеф по виду материала; вид не библиотечный (или None) — штукатурка.
export function surfaceOf(kind) {
  const grain = GRAIN[kind] ?? "plaster";
  return { ...SURFACE[grain], grain };
}

// UV по метрам для граней выступов: каждый треугольник кладётся в плоскость, к которой он ближе
// всего (по нормали): передние и задние — (x, y), верх и низ — (x, z), торцы — (z, y); единица UV —
// метр, поэтому рисунок идёт тем же шагом, что на стене, на любой грани. `positions` —
// плоский массив xyz, треугольник — три подряд идущие вершины (индексы развернуты заранее).
export function worldUV(positions) {
  const uv = new Float32Array((positions.length / 3) * 2);
  for (let t = 0; t + 8 < positions.length; t += 9) {
    const e1 = [0, 1, 2].map((k) => positions[t + 3 + k] - positions[t + k]);
    const e2 = [0, 1, 2].map((k) => positions[t + 6 + k] - positions[t + k]);
    const n = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]]
      .map(Math.abs);
    const [a, b] = n[2] >= n[0] && n[2] >= n[1] ? [0, 1] : n[1] >= n[0] ? [0, 2] : [2, 1];
    for (let v = 0; v < 3; v++) {
      uv[(t / 3 + v) * 2] = positions[t + v * 3 + a];
      uv[(t / 3 + v) * 2 + 1] = positions[t + v * 3 + b];
    }
  }
  return uv;
}

const sub = (p, q) => p.map((x, i) => x - q[i]);
const dot = (p, q) => p.reduce((s, x, i) => s + x * q[i], 0);
const cross = (p, q) => [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];
const unit = (p) => p.map((x) => x / Math.hypot(...p));

// Нормаль грани наружу. Скат смотрит вверх; вертикальная грань (стена над карнизом) — от центра дома.
function outward(points, center) {
  let n = [0, 0, 0];
  points.forEach((p, i) => {
    const q = points[(i + 1) % points.length];
    n = [n[0] + (p[1] - q[1]) * (p[2] + q[2]), n[1] + (p[2] - q[2]) * (p[0] + q[0]),
      n[2] + (p[0] - q[0]) * (p[1] + q[1])];
  });
  n = unit(n);
  const mid = points[0].map((_, k) => points.reduce((s, p) => s + p[k], 0) / points.length);
  const away = Math.abs(n[1]) > FLAT ? n[1] : dot(n, sub(mid, center));
  return away < 0 ? n.map((x) => -x) : n;
}

// UV граней ската и стены над карнизом: v идёт вверх по грани, u — вправо, если смотреть на неё
// снаружи, как ряды на стене листа; единица — размер ячейки рисунка (метры), начало — у нижнего
// левого угла грани. points — вершины в осях сцены (x, y вверх, z).
export function faceUV(points, center, [tileW, tileH]) {
  const n = outward(points, center);
  const up = [0, 1, 0];
  const d = unit(sub(up, n.map((x) => x * dot(up, n))));
  const right = cross(d, n);
  const u = points.map((p) => dot(p, right)), v = points.map((p) => dot(p, d));
  const u0 = Math.min(...u), v0 = Math.min(...v);
  return points.map((_, i) => [(u[i] - u0) / tileW, (v[i] - v0) / tileH]);
}

// Контур внутрь на d: каждая сторона сдвигается по своей внутренней нормали, соседние
// продолжаются до пересечения — рамка окна идут от края проёма с постоянной шириной, как на
// листе. points — обход против часовой стрелки (внутренняя нормаль — слева от стороны).
export function offsetRing(points, d) {
  const n = points.length;
  const lines = points.map((p, i) => {
    const q = points[(i + 1) % n];
    const len = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
    const nx = -(q[1] - p[1]) / len, ny = (q[0] - p[0]) / len;
    return { a: [p[0] + nx * d, p[1] + ny * d], u: [q[0] - p[0], q[1] - p[1]] };
  });
  return points.map((_, i) => {
    const l = lines[(i - 1 + n) % n], m = lines[i];
    const cross = l.u[0] * m.u[1] - l.u[1] * m.u[0];
    if (Math.abs(cross) < 1e-9) return m.a;
    const t = ((m.a[0] - l.a[0]) * m.u[1] - (m.a[1] - l.a[1]) * m.u[0]) / cross;
    return [l.a[0] + l.u[0] * t, l.a[1] + l.u[1] * t];
  });
}

// Линии переплёта в долях стекла [x0, y0, x1, y1] (gf#511): в 3D они выступают над стеклом, а
// стена рисует их же. Схему и её доли присылает house3d.py из derive.toml, без схемы — сетка
// cols × rows, как на листе без `muntin`.
export function muntinLines({ scheme = null, cols = 1, rows = 1,
  upper = 2 / 3, border = 0.25, transom_at = 0.72, rays = 5 } = {}) {
  const vs = (from, to) => Array.from({ length: cols - 1 }, (_, k) => [(k + 1) / cols, from, (k + 1) / cols, to]);
  const hs = (from, to) => Array.from({ length: rows - 1 }, (_, k) => [from, (k + 1) / rows, to, (k + 1) / rows]);
  switch (scheme) {
    case "none": return [];
    case "casement": return vs(0, 1);
    case "colonial": return [...vs(0, 1), ...hs(0, 1)];
    case "craftsman": return [[0, upper, 1, upper], ...vs(upper, 1)];
    case "prairie": return [[border, 0, border, 1], [1 - border, 0, 1 - border, 1],
      [0, border, 1, border], [0, 1 - border, 1, 1 - border]];
    case "transom": return [[0, transom_at, 1, transom_at], ...vs(0, transom_at)];
    case "arch_fan": {
      const raysFrom = Array.from({ length: rays }, (_, k) => k / (rays - 1));
      return [[0, 0.5, 1, 0.5], ...raysFrom.map((t) => [0.5, 0.5, 0.02 + 0.96 * t, 1])];
    }
    default: return [...vs(0, 1), ...hs(0, 1)];
  }
}
