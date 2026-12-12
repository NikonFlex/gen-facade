// Размеры и развёртка текстур дома объёмом (static/house3d_texture.js, gf#353).
import assert from "node:assert/strict";
import { test } from "node:test";

import { faceUV, muntinLines, offsetRing, pixels, surfaceOf, wallScale, worldUV } from "../../genfacade/viewer/static/house3d_texture.js";

const HOUSE = [[10, 3.25], [5, 3.25], [10, 3.25], [5, 3.25]];

test("wallScale: простой дом идёт желаемым шагом, пока влезает", () => {
  assert.equal(wallScale(HOUSE, 200, 4096, 8e6), 200);
});

test("wallScale: длинная стена не шире MAX_TEXTURE_SIZE", () => {
  const scale = wallScale([[30, 3], [10, 3]], 200, 4096, 1e9);
  assert.ok(30 * scale <= 4096 + 1e-9);
  assert.ok(Math.abs(30 * scale - 4096) < 1e-6);
});

test("wallScale: все стены вместе укладываются в бюджет пикселей", () => {
  const walls = [[16, 7], [16, 7], [12, 7], [12, 7]];
  const scale = wallScale(walls, 200, 8192, 8e6);
  const total = walls.reduce((s, [l, h]) => s + pixels(l, scale) * pixels(h, scale), 0);
  assert.ok(total <= 8e6 * 1.01, `${total} px`);
  assert.ok(scale < 200);
});

test("pixels: целое число, не меньше одного", () => {
  assert.equal(pixels(0.095, 200), 19);
  assert.equal(pixels(0.001, 200), 1);
});

test("worldUV: передняя грань — (x, y), верх — (x, z), торец — (z, y), в метрах", () => {
  // Три грани, по треугольнику: z = 2 (лицо), y = 3 (верх), x = 5 (торец)
  const tri = [
    1, 1, 2, 4, 1, 2, 1, 3, 2,
    1, 3, 1, 4, 3, 1, 1, 3, 4,
    5, 1, 1, 5, 1, 3, 5, 4, 1,
  ];
  assert.deepEqual([...worldUV(new Float32Array(tri))], [
    1, 1, 4, 1, 1, 3,
    1, 1, 4, 1, 1, 4,
    1, 1, 3, 1, 1, 4,
  ]);
});

test("faceUV: скат 45° — v растёт вверх по скату в метрах ячейки, u — вдоль карниза", () => {
  // Скат над стороной z = 0: низ карниза y = 0, конёк y = 2 на z = −2 (дом уходит в −z). Длина по скату √8.
  const points = [[0, 0, 0], [4, 0, 0], [4, 2, -2], [0, 2, -2]];
  const uv = faceUV(points, [2, 0, -2], [2, 1]);
  const along = Math.hypot(2, 2);
  assert.ok(Math.abs(uv[3][1] - along) < 1e-9);
  assert.ok(Math.abs(uv[1][0] - 2) < 1e-9 && uv[0][0] === 0 && uv[0][1] === 0);
});

test("faceUV: u идёт вправо, если смотреть на грань снаружи — для двух противоположных скатов", () => {
  const front = faceUV([[0, 0, 0], [4, 0, 0], [4, 2, -2], [0, 2, -2]], [2, 0, -2], [1, 1]);
  const back = faceUV([[4, 0, -4], [0, 0, -4], [0, 2, -2], [4, 2, -2]], [2, 0, -2], [1, 1]);
  assert.ok(front[1][0] > front[0][0], "передний скат: вправо — к +x");
  assert.ok(back[1][0] > back[0][0], "задний скат: вправо — к −x, вершины идут туда же");
});

test("faceUV: вертикальная грань над карнизом — v это высота", () => {
  const uv = faceUV([[0, 3, 0], [4, 3, 0], [2, 5, 0]], [2, 0, -3], [1, 0.5]);
  assert.ok(Math.abs(uv[2][1] - 4) < 1e-9);
});

test("surfaceOf: штукатурка, кирпич, камень и дерево матовые (gf#529)", () => {
  // Хозяин 11.12.2026: «материалы все бликуют» — у строительных материалов roughness ≥ 0.80.
  for (const kind of ["plaster", "concrete", "brick", "brick_1_5", "brick_long", "clinker",
    "stone", "ashlar", "wood", "log", "blockhouse", "imitation_timber", "board_batten",
    "siding", "tile_roof", "shingle_roof", "ondulin"]) {
    const surface = surfaceOf(kind);
    assert.ok(surface.roughness >= 0.8, `${kind}: ${surface.roughness}`);
    assert.equal(surface.metalness, 0, kind);
  }
});

test("surfaceOf: металл — единственный матовый материал с отблеском (gf#529)", () => {
  const metal = surfaceOf("metal");
  assert.ok(metal.roughness >= 0.4 && metal.roughness <= 0.5, `${metal.roughness}`);
  assert.ok(metal.metalness >= 0.45 && metal.metalness <= 0.6, `${metal.metalness}`);
});

test("surfaceOf: штукатурка и бетон гладкие матовые без карт рельефа (gf#563)", () => {
  for (const kind of ["plaster", "concrete", null, undefined]) {
    const surface = surfaceOf(kind);
    assert.equal(surface.smooth, true, String(kind));
    assert.ok(surface.roughness >= 0.9, `${kind}: ${surface.roughness}`);
    assert.equal(surface.metalness, 0, String(kind));
    assert.equal(surface.normal, 0, `${kind}: normal`);
    assert.equal(surface.bump, 0, `${kind}: bump`);
    assert.equal(surface.rough, 0, `${kind}: rough`);
  }
});

test("surfaceOf: рельефные стены и кровля имеют единый масштаб в метрах и PBR-силы (gf#534, gf#563)", () => {
  for (const kind of ["brick", "clinker", "stone", "wood", "log", "siding", "board_batten",
    "tile_roof", "shingle_roof", "metal_roof", "metal_tile"]) {
    const surface = surfaceOf(kind);
    assert.equal(surface.smooth, false, `${kind}: smooth`);
    assert.ok(surface.normal > 0, `${kind}: normal`);
    assert.ok(surface.rough > 0, `${kind}: rough`);
    assert.ok(surface.tile_m > 0, `${kind}: tile_m`);
    assert.ok(surface.tile_w_m > 0 && surface.tile_h_m > 0, `${kind}: tile_w_m/tile_h_m`);
  }
  assert.notEqual(surfaceOf("wood").grain, surfaceOf("board_batten").grain);
  assert.equal(surfaceOf("metal_roof").grain, "metal_seam");
});

test("offsetRing: прямоугольник ужимается на d со всех сторон, углы остаются углами", () => {
  const ring = [[0, 0], [2, 0], [2, 1], [0, 1]];
  const want = [[0.1, 0.1], [1.9, 0.1], [1.9, 0.9], [0.1, 0.9]];
  offsetRing(ring, 0.1).forEach(([x, y], i) => {
    assert.ok(Math.abs(x - want[i][0]) < 1e-9 && Math.abs(y - want[i][1]) < 1e-9, `${x} ${y}`);
  });
});

test("offsetRing: арка сохраняет дугу, все точки внутри контура (рамка окна)", () => {
  const arch = [[0, 0], [1, 0], [1, 0.5], [0.5, 1], [0, 0.5]];
  const inner = offsetRing(arch, 0.08);
  assert.equal(inner.length, arch.length);
  for (const [x, y] of inner) assert.ok(x >= 0.07 && x <= 0.93 && y >= 0.07 && y <= 0.93, `${x} ${y}`);
});

test("muntinLines: схема без линий, casement — вертикали, colonial — сетка", () => {
  assert.deepEqual(muntinLines({ scheme: "none", cols: 3, rows: 2 }), []);
  assert.deepEqual(muntinLines({ scheme: "casement", cols: 3, rows: 1 }),
    [[1 / 3, 0, 1 / 3, 1], [2 / 3, 0, 2 / 3, 1]]);
  assert.deepEqual(muntinLines({ scheme: "colonial", cols: 2, rows: 2 }),
    [[0.5, 0, 0.5, 1], [0, 0.5, 1, 0.5]]);
});

test("muntinLines: без схемы — сетка cols × rows, craftsman и transom режут по своим долям", () => {
  assert.deepEqual(muntinLines({ cols: 1, rows: 1 }), []);
  assert.deepEqual(muntinLines({ scheme: "transom", cols: 2, rows: 1, transom_at: 0.7 }),
    [[0, 0.7, 1, 0.7], [0.5, 0, 0.5, 0.7]]);
  const craftsman = muntinLines({ scheme: "craftsman", cols: 2, rows: 1, upper: 0.6 });
  assert.deepEqual(craftsman[0], [0, 0.6, 1, 0.6]);
  assert.deepEqual(craftsman[1], [0.5, 0.6, 0.5, 1]);
});
