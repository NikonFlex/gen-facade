// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Предсцена режима «Презентация» дома объёмом (gf#396): газон, отмостка по контуру цоколя,
// дорожка от входа, несколько низкополигональных деревьев и градиентное небо. Всё лёгкое —
// плоскости, низкополигональные геометрии и canvas-текстуры 256 px: режим включается
// переключателем, 60 кадров в секунду на ноутбуке с презентацией.
// Метры плана → сцена (x, высота, −y), как у дома (house3d.js). Материалы — MeshStandardMaterial:
// предсцена видна только с солнцем и тенями.

import { offsetRing } from "./house3d_texture.js";

const SEED = 2654435761;  // простой хеш углов контура → seed: участок один и тот же от загрузки к загрузке

// Детерминированный генератор 0..1 (mulberry32): деревья и зёрна травы не «прыгают» между
// перезагрузками, хотя draw — случайный.
function seeded(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function seedOf(corners) {
  return corners.reduce((h, [x, y]) => Math.imul(h ^ Math.round(x * 100), SEED)
    + Math.round(y * 100), 7) >>> 0;
}

// Холст size × size и его контекст: предсцене хватает процедурных текстур 64–256 px.
function squareCanvas(size, readback = false) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  return { canvas, ctx: canvas.getContext("2d", { willReadFrequently: readback }) };
}

// Текстура из canvas с повтором: рисунок газона и мощения идёт плиткой, без швов на весь участок.
function canvasTexture(THREE, canvas, srgb) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

// Небо — вертикальный градиент: фон сцены растягивает его на весь холст.
export function skyTexture(THREE, top, bottom) {
  const canvas = document.createElement("canvas");
  canvas.width = 4;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  const grad = ctx.createLinearGradient(0, 0, 0, canvas.height);
  grad.addColorStop(0, top);
  grad.addColorStop(0.62, bottom);
  grad.addColorStop(1, bottom);
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  return canvasTexture(THREE, canvas, true);
}

// Единая согласованная PBR-тройка (colorMap + normalMap + roughnessMap) 256×256 в одном масштабе
// в метрах для режима «Презентация» (gf#534, gf#563): высота и нейтральный тон рисуются в одном
// проходе (без второй SVG-штриховки поверх), а `material.color` окрашивает карту в цвет палитры.
const PBR_SIZE = 256;
const PBR_PAIRS = new Map();
const COLORS = new Map();
const BUMPS = new Map();
const NORMALS = new Map();
const ROUGHS = new Map();

const gray = (v) => {
  const n = Math.max(0, Math.min(255, Math.round(v)));
  return `rgb(${n},${n},${n})`;
};

function cellHash(a, b, seed) {
  let h = (Math.imul(a + 17, 374761393) ^ Math.imul(b + 31, 668265263) ^ seed) >>> 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177) >>> 0;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function paintBrick(hCtx, cCtx, size) {
  const cols = 4, rows = 8, bw = size / cols, bh = size / rows, gap = 3;
  hCtx.fillStyle = gray(52);
  hCtx.fillRect(0, 0, size, size);
  cCtx.fillStyle = gray(188);
  cCtx.fillRect(0, 0, size, size);
  for (let r = 0; r < rows; r++) {
    const offset = r % 2 === 1 ? bw * 0.5 : 0;
    for (let c = -1; c <= cols; c++) {
      const tone = cellHash((c + cols) % cols, r, 101) - 0.5;
      const x = c * bw + offset, y = r * bh;
      hCtx.fillStyle = gray(182 + tone * 26);
      hCtx.fillRect(x + gap / 2, y + gap / 2, bw - gap, bh - gap);
      cCtx.fillStyle = gray(232 + tone * 28);
      cCtx.fillRect(x + gap / 2, y + gap / 2, bw - gap, bh - gap);
    }
  }
}

function paintStone(hCtx, cCtx, size) {
  const heights = [72, 54, 68, 62];
  const cuts = [[0, 92, 178], [38, 126, 214], [18, 110, 194], [54, 150, 226]];
  const gap = 4;
  hCtx.fillStyle = gray(46);
  hCtx.fillRect(0, 0, size, size);
  cCtx.fillStyle = gray(178);
  cCtx.fillRect(0, 0, size, size);
  let y = 0;
  heights.forEach((rh, r) => {
    const js = cuts[r];
    js.forEach((x0, idx) => {
      const next = idx + 1 < js.length ? js[idx + 1] : js[0] + size;
      const w = next - x0;
      const tone = cellHash(idx, r, 211) - 0.5;
      for (const ox of [0, -size]) {
        hCtx.fillStyle = gray(176 + tone * 38);
        hCtx.fillRect(x0 + ox + gap / 2, y + gap / 2, w - gap, rh - gap);
        cCtx.fillStyle = gray(224 + tone * 36);
        cCtx.fillRect(x0 + ox + gap / 2, y + gap / 2, w - gap, rh - gap);
      }
    });
    y += rh;
  });
}

function paintWoodH(hCtx, cCtx, size) {
  const rows = 6, bh = size / rows, random = seeded(307 * SEED);
  for (let r = 0; r < rows; r++) {
    const y = r * bh, tone = cellHash(0, r, 307) - 0.5;
    const hGrad = hCtx.createLinearGradient(0, y, 0, y + bh);
    hGrad.addColorStop(0, gray(198));
    hGrad.addColorStop(0.84, gray(162));
    hGrad.addColorStop(0.92, gray(66));
    hGrad.addColorStop(1, gray(66));
    hCtx.fillStyle = hGrad;
    hCtx.fillRect(0, y, size, bh);
    const cGrad = cCtx.createLinearGradient(0, y, 0, y + bh);
    cGrad.addColorStop(0, gray(238 + tone * 18));
    cGrad.addColorStop(0.84, gray(224 + tone * 18));
    cGrad.addColorStop(0.92, gray(178));
    cGrad.addColorStop(1, gray(178));
    cCtx.fillStyle = cGrad;
    cCtx.fillRect(0, y, size, bh);
    for (let k = 0; k < 14; k++) {
      const gy = y + 3 + random() * (bh - 8);
      cCtx.fillStyle = `rgba(0,0,0,${0.03 + random() * 0.04})`;
      cCtx.fillRect(0, gy, size, 1 + random());
    }
  }
}

function paintWoodV(hCtx, cCtx, size) {
  const cols = 4, bw = size / cols, batten = 10, random = seeded(409 * SEED);
  for (let c = 0; c < cols; c++) {
    const x = c * bw, tone = cellHash(c, 0, 409) - 0.5;
    hCtx.fillStyle = gray(155);
    hCtx.fillRect(x, 0, bw, size);
    cCtx.fillStyle = gray(228 + tone * 16);
    cCtx.fillRect(x, 0, bw, size);
    hCtx.fillStyle = gray(74);
    hCtx.fillRect(x, 0, batten + 4, size);
    hCtx.fillStyle = gray(234);
    hCtx.fillRect(x + 2, 0, batten, size);
    cCtx.fillStyle = gray(184);
    cCtx.fillRect(x, 0, batten + 4, size);
    cCtx.fillStyle = gray(242 + tone * 10);
    cCtx.fillRect(x + 2, 0, batten, size);
    for (let k = 0; k < 10; k++) {
      const gx = x + batten + 5 + random() * (bw - batten - 7);
      cCtx.fillStyle = `rgba(0,0,0,${0.03 + random() * 0.04})`;
      cCtx.fillRect(gx, 0, 1, size);
    }
  }
}

function paintTile(hCtx, cCtx, size) {
  const rows = 6, cols = 6, rh = size / rows, cw = size / cols;
  for (let r = 0; r < rows; r++) {
    const y = r * rh, shift = (r % 2) * (cw / 2);
    for (let c = -1; c <= cols; c++) {
      const id = ((c % cols) + cols) % cols;
      const tone = cellHash(id, r, 503) - 0.5;
      const x = c * cw + shift;
      const hGrad = hCtx.createLinearGradient(x, 0, x + cw, 0);
      hGrad.addColorStop(0, gray(115));
      hGrad.addColorStop(0.5, gray(212));
      hGrad.addColorStop(1, gray(115));
      hCtx.fillStyle = hGrad;
      hCtx.fillRect(x, y, cw, rh - 3);
      const cGrad = cCtx.createLinearGradient(x, 0, x + cw, 0);
      cGrad.addColorStop(0, gray(206 + tone * 20));
      cGrad.addColorStop(0.5, gray(242 + tone * 20));
      cGrad.addColorStop(1, gray(206 + tone * 20));
      cCtx.fillStyle = cGrad;
      cCtx.fillRect(x, y, cw, rh - 3);
    }
    hCtx.fillStyle = gray(52);
    hCtx.fillRect(0, y + rh - 3, size, 3);
    cCtx.fillStyle = gray(172);
    cCtx.fillRect(0, y + rh - 3, size, 3);
  }
}

function paintMetalSeam(hCtx, cCtx, size) {
  const seams = 2, step = size / seams;
  hCtx.fillStyle = gray(140);
  hCtx.fillRect(0, 0, size, size);
  cCtx.fillStyle = gray(236);
  cCtx.fillRect(0, 0, size, size);
  for (let i = 0; i < seams; i++) {
    const x = i * step;
    hCtx.fillStyle = gray(84);
    hCtx.fillRect(x, 0, 10, size);
    hCtx.fillStyle = gray(242);
    hCtx.fillRect(x + 2, 0, 6, size);
    cCtx.fillStyle = gray(190);
    cCtx.fillRect(x, 0, 10, size);
    cCtx.fillStyle = gray(248);
    cCtx.fillRect(x + 2, 0, 6, size);
  }
}

// Карты высоты и отражённого света имеют общий профиль и масштаб в метрах.
function ribbedRoof(hCtx, cCtx, size, ribs, rows, trapezoid) {
  const pitch = size / ribs;
  for (let x = 0; x < size; x++) {
    const t = (x / pitch) % 1;
    const wave = trapezoid
      ? Math.min(1, Math.max(0, (0.25 - Math.abs(t - 0.5)) * 9))
      : (1 + Math.cos(t * Math.PI * 2)) / 2;
    const slope = trapezoid ? (wave > 0 && wave < 1 ? Math.sign(0.5 - t) : 0)
      : Math.sin(t * Math.PI * 2);
    hCtx.fillStyle = gray(45 + 178 * wave);
    cCtx.fillStyle = gray(211 + 24 * wave + slope * 20);
    hCtx.fillRect(x, 0, 1, size);
    cCtx.fillRect(x, 0, 1, size);
  }
  for (let row = 0; row < rows; row++) {
    const y = size * row / rows;
    for (const ctx of [hCtx, cCtx]) {
      const shade = ctx.createLinearGradient(0, y, 0, y + size / rows);
      shade.addColorStop(0, "rgba(0,0,0,.60)");
      shade.addColorStop(.13, "rgba(0,0,0,.18)");
      shade.addColorStop(.55, "rgba(0,0,0,0)");
      shade.addColorStop(.96, "rgba(255,255,255,.15)");
      shade.addColorStop(1, "rgba(0,0,0,.28)");
      ctx.fillStyle = shade;
      ctx.fillRect(0, y, size, size / rows);
    }
  }
}

function paintShingles(hCtx, cCtx, size) {
  const w = size / 4, h = size / 8;
  for (const ctx of [hCtx, cCtx]) {
    ctx.fillStyle = gray(65);
    ctx.fillRect(0, 0, size, size);
  }
  for (let row = 0; row < 8; row++) {
    for (let col = -1; col < 4; col++) {
      const x = w * (col + (row % 2) / 2), y = h * row;
      const tone = cellHash((col + 4) % 4, row, 613);
      hCtx.fillStyle = gray(132 + 24 * tone);
      cCtx.fillStyle = gray(172 + 72 * tone);
      for (const ctx of [hCtx, cCtx]) ctx.fillRect(x, y, w - 3, h - 4);
    }
  }
}

function pbrPair(grain) {
  if (PBR_PAIRS.has(grain)) return PBR_PAIRS.get(grain);
  const h = squareCanvas(PBR_SIZE, true), c = squareCanvas(PBR_SIZE, false);
  const painters = {
    metal_tile: (h, c, n) => ribbedRoof(h, c, n, 6, 4, false),
    corrugated: (h, c, n) => ribbedRoof(h, c, n, 7, 0, true),
    ondulin: (h, c, n) => ribbedRoof(h, c, n, 10, 0, false),
    shingles: paintShingles,
    brick: paintBrick, stone: paintStone, wood: paintWoodH,
    wood_v: paintWoodV, tile: paintTile, metal_seam: paintMetalSeam,
  };
  const paint = painters[grain];
  if (paint) {
    paint(h.ctx, c.ctx, PBR_SIZE);
    // Нормализуем среднюю яркость карты тона к ~248 (gf#776), чтобы PBR-текстура
    // сохраняла контраст швов/фактуры, но не затемняла базовый цвет относительно 2D-чертежа.
    const img = c.ctx.getImageData(0, 0, PBR_SIZE, PBR_SIZE);
    const data = img.data;
    let sum = 0;
    for (let i = 0; i < data.length; i += 4) sum += data[i];
    const mean = sum / (data.length / 4);
    if (mean > 1 && mean < 248) {
      const gain = 248 / mean;
      for (let i = 0; i < data.length; i += 4) {
        const v = Math.min(255, Math.round(data[i] * gain));
        data[i] = data[i + 1] = data[i + 2] = v;
      }
      c.ctx.putImageData(img, 0, 0);
    }
  } else {
    h.ctx.fillStyle = gray(128);
    h.ctx.fillRect(0, 0, PBR_SIZE, PBR_SIZE);
    c.ctx.fillStyle = gray(255);
    c.ctx.fillRect(0, 0, PBR_SIZE, PBR_SIZE);
  }
  const pair = { height: h.canvas, color: c.canvas };
  PBR_PAIRS.set(grain, pair);
  return pair;
}

// Пиксели карты высот — normalMap и roughnessMap строятся из одного чтения холста.
function heightPixels(grain) {
  const source = pbrPair(grain).height, size = source.width;
  return { size, data: source.getContext("2d").getImageData(0, 0, size, size).data };
}

// Холст и его ImageData под карту: normalMap и roughnessMap пишут пиксели одинаково.
function pixelsCanvas(size) {
  const { canvas, ctx } = squareCanvas(size);
  return { canvas, ctx, out: ctx.createImageData(size, size) };
}

// Готовая карта: пиксели на холст, холст в текстуру, текстура в кэш вида.
function finishMap(THREE, grain, { canvas, ctx, out }, cache) {
  ctx.putImageData(out, 0, 0);
  const texture = canvasTexture(THREE, canvas, false);
  cache.set(grain, texture);
  return texture;
}

// Текстура базового тона PBR (sRGB): нейтральный рисунок в одном масштабе с normalMap и
// roughnessMap, окрашивается цветом палитры дома через `material.color` (gf#563).
export function colorTexture(THREE, grain) {
  if (!COLORS.has(grain)) {
    const texture = canvasTexture(THREE, pbrPair(grain).color, true);
    COLORS.set(grain, texture);
  }
  return COLORS.get(grain);
}

export function bumpTexture(THREE, grain) {
  if (!BUMPS.has(grain)) {
    const texture = canvasTexture(THREE, pbrPair(grain).height, false);
    BUMPS.set(grain, texture);
  }
  return BUMPS.get(grain);
}

// Карта по карте высот: чтение, отрисовка пикселей и кэш — одни и те же у normalMap и roughnessMap.
function makeMap(THREE, grain, cache, paint) {
  if (cache.has(grain)) return cache.get(grain);
  const { size, data } = heightPixels(grain);
  const target = pixelsCanvas(size);
  paint({ size, src: data, out: target.out });
  return finishMap(THREE, grain, target, cache);
}

// normalMap по карте высот: наклон яркости соседних точек — нормаль, карта отвечает за свет и
// тень швов кладки, фасок досок и волн черепицы (gf#534).
export function normalTexture(THREE, grain) {
  return makeMap(THREE, grain, NORMALS, ({ size, src, out }) => {
    const at = (x, y) => src[(((y + size) % size) * size + ((x + size) % size)) * 4];
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const dx = (at(x + 1, y) - at(x - 1, y)) / 255, dy = (at(x, y + 1) - at(x, y - 1)) / 255;
        const n = [dx * 2.2, dy * 2.2, 1];
        const len = Math.hypot(...n);
        const i = (y * size + x) * 4;
        out.data[i] = (n[0] / len * 0.5 + 0.5) * 255;
        out.data[i + 1] = (n[1] / len * 0.5 + 0.5) * 255;
        out.data[i + 2] = (n[2] / len * 0.5 + 0.5) * 255;
        out.data[i + 3] = 255;
      }
    }
  });
}

// roughnessMap по карте высот: шов и фаска чуть шершавее поля, металл ровнее — блик не идёт
// одинаково по всей стене (gf#534).
export function roughnessTexture(THREE, grain) {
  return makeMap(THREE, grain, ROUGHS, ({ src, out }) => {
    for (let i = 0; i < src.length; i += 4) {
      const v = 242 - (src[i] / 255) * 52;
      out.data[i] = out.data[i + 1] = out.data[i + 2] = v;
      out.data[i + 3] = 255;
    }
  });
}

// ——— биом (gf#560): чистые рецепты сцены ———
// Вид земли и покрытия — закрытые наборы из схемы (GroundCover, Surface): рисунок текстуры
// выбирается по виду, цвет приходит из среды. Рецепты отделены от canvas и three.js, чтобы
// шаблоны биомов проверялись в node без WebGL.

const GROUND = {
  lawn: { blades: 2600 },
  dark_lawn: { blades: 1800, dark: true },
  snow: { snow: true, sparkle: 900, patches: 18 },
  meadow: { blades: 1400, tufts: 90, flowers: 70 },
  forest: { blades: 600, needles: 300 },
  steppe: { blades: 500, tufts: 60, dry: true },
  dry: { blades: 220, cracks: 18, dry: true },
};

const SURFACE = {
  paving: { slab: 32, joint: 1, shift: true },
  concrete: { slab: 64, joint: 2 },
  brick: { slab: 32, joint: 2, shift: true, warm: true },
  terracotta: { slab: 32, joint: 2, warm: true },
  flagstone: { irregular: true, stones: 24 },
  cobble: { stones: 80, round: true },
  gravel: { dots: 600 },
  wood: { planks: 8 },
};

// Дерево — ствол и кроны из низкополигональных примитивов: конус (ель, кипарис) или шар
// (лиственное). `snow` — белые ярусы ели, `bark` и `stripes` — белый ствол берёзы с полосками.
const TREE = {
  spruce: {
    material: "leaf",
    trunk: { r0: 0.09, r1: 0.15, h: 1.6 },
    crowns: [{ shape: "cone", y: 1.35, r: 0.95, h: 1.5 },
      { shape: "cone", y: 2.1, r: 0.7, h: 1.3 }],
  },
  snow_spruce: {
    material: "leaf", snow: 0.3,
    trunk: { r0: 0.09, r1: 0.15, h: 1.5 },
    crowns: [{ shape: "cone", y: 1.3, r: 0.98, h: 1.45, snow: 0.34 },
      { shape: "cone", y: 2.1, r: 0.72, h: 1.3, snow: 0.3 }],
  },
  birch: {
    material: "leaf_alt", bark: true, stripes: 5,
    trunk: { r0: 0.06, r1: 0.09, h: 2.3 },
    crowns: [{ shape: "ball", y: 2.5, r: 0.85 }, { shape: "ball", y: 2.95, r: 0.6 }],
  },
  pine: {
    material: "leaf",
    trunk: { r0: 0.07, r1: 0.18, h: 3.1 },
    crowns: [{ shape: "cone", y: 3.25, r: 0.95, h: 1.4 },
      { shape: "ball", y: 3.0, r: 0.7 }, { shape: "ball", y: 3.5, r: 0.55 }],
  },
  broadleaf: {
    material: "leaf",
    trunk: { r0: 0.12, r1: 0.22, h: 1.8 },
    crowns: [{ shape: "ball", y: 2.35, r: 1.25 }, { shape: "ball", y: 2.9, r: 0.95 },
      { shape: "ball", y: 2.1, r: 0.85 }],
  },
  cypress: {
    material: "leaf_alt", tall: 4.4, narrow: true,
    trunk: { r0: 0.05, r1: 0.09, h: 0.7 },
    crowns: [{ shape: "cone", y: 2.5, r: 0.58, h: 3.9 }],
  },
};

export function groundRecipe(kind) {
  return GROUND[kind] ?? GROUND.lawn;
}

export function surfaceRecipe(kind) {
  return SURFACE[kind] ?? SURFACE.concrete;
}

export function treeParts(kind) {
  return TREE[kind] ?? TREE.broadleaf;
}

// План биома: что строить на участке. Деревья — с готовыми рецептами, чтобы сцена и тест
// читали одно и то же описание.
export function biomePlan(environment) {
  const env = environment ?? {};
  const kinds = Array.isArray(env.trees) && env.trees.length ? env.trees : ["broadleaf"];
  return {
    ground: env.ground_kind ?? "lawn",
    path: env.path_kind ?? "paving",
    apron: env.apron_kind ?? "concrete",
    trees: kinds.map((kind) => ({ kind, parts: treeParts(kind) })),
    hedge: env.hedge ?? "none",
    boulders: env.boulders ?? 0,
    hills: env.hills === true,
  };
}

function filledCanvas(size, color) {
  const { canvas, ctx } = squareCanvas(size);
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, size, size);
  return { canvas, ctx };
}

function drawStrokes(ctx, count, style, step, random) {
  ctx.strokeStyle = style;
  for (let i = 0; i < count; i++) {
    const x = random() * 256, y = random() * 256;
    const [dx, dy] = step(random);
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + dx, y + dy);
    ctx.stroke();
  }
}

// Земля: основа и короткие штрихи по виду — травинки газона, искры и проплешины снега, сухие
// былинки луга и степи, иглы хвойной поляны.
function groundTexture(THREE, color, kind, random) {
  const recipe = groundRecipe(kind);
  const { canvas, ctx } = filledCanvas(256, color);
  const dot = (x, y, w, h, alpha) => {
    const v = random() > 0.5 ? 255 : 0;
    ctx.fillStyle = `rgba(${v},${v},${v},${alpha})`;
    ctx.fillRect(x, y, w, h);
  };
  const stroke = (x, y, len, alpha) => {
    ctx.strokeStyle = `rgba(255,255,255,${alpha})`;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + (random() - 0.5) * 1.6, y - len);
    ctx.stroke();
  };
  if (recipe.snow) {
    for (let i = 0; i < recipe.sparkle; i++) dot(random() * 256, random() * 256, 1, 1, 0.12);
    for (let i = 0; i < recipe.patches; i++) {  // талый грунт у стволов и на солнце
      ctx.fillStyle = `rgba(120,130,138,${0.05 + random() * 0.05})`;
      ctx.beginPath();
      ctx.ellipse(random() * 256, random() * 256, 8 + random() * 22, 4 + random() * 10,
        random() * Math.PI, 0, Math.PI * 2);
      ctx.fill();
    }
  } else {
    for (let i = 0; i < recipe.blades; i++) {
      stroke(random() * 256, random() * 256, 1 + random() * 3, 0.05 + random() * 0.06);
    }
  }
  if (recipe.dark) {
    for (let i = 0; i < 500; i++) dot(random() * 256, random() * 256, 1, 2, 0.1);
  }
  if (recipe.tufts) {  // сухие пучки луга и степи
    drawStrokes(ctx, recipe.tufts, "rgba(196,176,104,0.35)", (r) => [-1 + r() * 2, -3 - r() * 4], random);
  }
  if (recipe.flowers) {
    for (let i = 0; i < recipe.flowers; i++) {
      ctx.fillStyle = random() > 0.5 ? "rgba(240,226,150,0.55)" : "rgba(244,244,236,0.5)";
      ctx.beginPath();
      ctx.arc(random() * 256, random() * 256, 0.8 + random() * 1.1, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  if (recipe.needles) {  // хвоя под деревьями
    drawStrokes(ctx, recipe.needles, "rgba(48,54,38,0.35)", (r) => [2 + r() * 2, 1], random);
  }
  if (recipe.cracks) {  // сухая земля юга: тонкие трещины
    drawStrokes(ctx, recipe.cracks, "rgba(96,74,52,0.18)", (r) => [6 + r() * 14, (r() - 0.5) * 10], random);
  }
  return canvasTexture(THREE, canvas, true);
}

function grassTexture(THREE, color, random, kind = "lawn") {
  return groundTexture(THREE, color, kind, random);
}

// Дорожка и отмостка: плиты, кладка, плитняк, булыжник, гравий, доски и терракота — одним
// рисунком по виду покрытия, цвет из среды.
function surfaceTexture(THREE, color, kind, random) {
  const recipe = surfaceRecipe(kind);
  const { canvas, ctx } = filledCanvas(256, color);
  const tone = (alpha) => `rgba(${random() > 0.5 ? "255,255,255" : "0,0,0"},${alpha})`;
  if (recipe.dots) {  // гравий и щебень
    for (let i = 0; i < recipe.dots; i++) {
      ctx.fillStyle = tone(0.05 + random() * 0.12);
      const r = 0.6 + random() * 1.8;
      ctx.beginPath();
      ctx.arc(random() * 256, random() * 256, r, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (recipe.planks) {  // деревянный настил: доски со швами
    const step = 256 / recipe.planks;
    for (let x = 0; x < 256; x += step) {
      ctx.fillStyle = tone(0.05 + random() * 0.06);
      ctx.fillRect(x + 1, 0, step - 2, 256);
      ctx.fillStyle = "rgba(0,0,0,0.22)";
      ctx.fillRect(x, 0, 1, 256);
      for (let i = 0; i < 8; i++) {
        ctx.fillStyle = tone(0.05);
        ctx.fillRect(x + 2 + random() * (step - 4), random() * 256, 1, 4 + random() * 14);
      }
    }
  } else if (recipe.irregular) {  // плитняк: камни неправильной формы
    for (let i = 0; i < recipe.stones; i++) {
      const x = random() * 256, y = random() * 256, r = 8 + random() * 12;
      ctx.fillStyle = tone(0.05 + random() * 0.1);
      ctx.strokeStyle = "rgba(0,0,0,0.2)";
      ctx.beginPath();
      ctx.ellipse(x, y, r, r * (0.6 + random() * 0.4), random() * Math.PI, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  } else if (recipe.stones) {  // булыжник: круглые камни в швах
    for (let i = 0; i < recipe.stones; i++) {
      const x = random() * 256, y = random() * 256, r = 4 + random() * 7;
      ctx.fillStyle = tone(0.06 + random() * 0.1);
      ctx.strokeStyle = "rgba(0,0,0,0.22)";
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  } else {  // плиты и кладка: сетка со сдвигом рядов
    const step = recipe.slab;
    for (let y = 0; y < 256; y += step) {
      const shift = recipe.shift ? ((y / step) % 2) * (step / 2) : 0;
      for (let x = -step; x < 256 + step; x += step) {
        ctx.fillStyle = tone(0.04 + random() * 0.08);
        ctx.fillRect(x + shift + recipe.joint, y + recipe.joint, step - recipe.joint * 2,
          step - recipe.joint * 2);
      }
      ctx.fillStyle = "rgba(0,0,0,0.22)";
      ctx.fillRect(0, y, 256, recipe.joint);
    }
  }
  return canvasTexture(THREE, canvas, true);
}

const unit = ([x, y]) => {
  const len = Math.hypot(x, y) || 1;
  return [x / len, y / len];
};

// Контур наружу на d: отмостка повторяет контур цоколя. Обход контура плана — по часовой,
// offsetRing сдвигает контур против часовой внутрь: разворачиваем туда и обратно со знаком минус.
export function offsetContour(points, d) {
  return offsetRing([...points].reverse(), -d).reverse();
}

// Плоский многоугольник плана на высоте h: Shape в (x, y) → сцена (x, h, −y).
function flat(THREE, rings, material, h) {
  const shape = new THREE.Shape(rings[0].map(([x, y]) => new THREE.Vector2(x, y)));
  for (const hole of rings.slice(1)) {
    shape.holes.push(new THREE.Path(hole.map(([x, y]) => new THREE.Vector2(x, y))));
  }
  const mesh = new THREE.Mesh(new THREE.ShapeGeometry(shape), material);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = h;
  return mesh;
}

// Вход — стена с дверью из w.openings (приоритет стене с крыльцом/козырьком); точка входа —
// точный центр двери (x0 + x1) / 2 вдоль стены, а не середина walls[0] (gf#612).
/** @param {Schemas["House3dResponse"]["walls"]} walls */
export function entranceOf(walls) {
  const hasRelief = (cls) => (w) => (w.relief ?? []).some((r) => r.cls === cls);
  const findDoor = (w) => (w.openings ?? []).find((o) => o.cls === "door");
  const wall = walls.find((w) => findDoor(w) && hasRelief("porch")(w))
    ?? walls.find((w) => findDoor(w) && hasRelief("canopy")(w))
    ?? walls.find(findDoor)
    ?? walls.find(hasRelief("porch"))
    ?? walls.find(hasRelief("canopy"))
    ?? walls[0];
  const door = findDoor(wall);
  let mid = [(wall.left[0] + wall.right[0]) / 2, (wall.left[1] + wall.right[1]) / 2];
  if (door && wall.length_m > 0) {
    const t = ((door.x0 + door.x1) / 2) / wall.length_m;
    mid = [
      wall.left[0] + (wall.right[0] - wall.left[0]) * t,
      wall.left[1] + (wall.right[1] - wall.left[1]) * t,
    ];
  }
  return { wall, mid, dir: unit(wall.normal) };
}

// Дальний край дорожки: луч от стены до края газона (газон — квадрат со стороной 2·half).
function edgeOf(mid, dir, center, half) {
  const far = half - 0.8;
  const at = (k, sign) => ((center[k] + sign * far) - mid[k]) / dir[k];
  const ts = [0, 1].filter((k) => Math.abs(dir[k]) > 1e-9)
    .map((k) => at(k, Math.sign(dir[k])));
  return [mid[0] + dir[0] * Math.min(...ts), mid[1] + dir[1] * Math.min(...ts)];
}

// Расстояние до пятна дома — по отрезкам контура (для зазора до стен).
function clearance([x, y], corners) {
  return Math.min(...corners.map(([ax, ay], i) => {
    const [bx, by] = corners[(i + 1) % corners.length];
    const dx = bx - ax, dy = by - ay;
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
    return Math.hypot(x - (ax + dx * t), y - (ay + dy * t));
  }));
}

// Пятна на лужайке: у каждого квадранта — свой заход, не ближе clearance к стенам и вне полосы
// перед главным фасадом с входом — он должен оставаться виден на снимках.
function lawnSpot({ center, half, corners, entrance, clearance_m, random, taken }) {
  const [nx, ny] = entrance.dir;
  const span = entrance.wall.length_m / 2 + 1.2;
  const inFront = ([x, y]) => {
    const [dx, dy] = [x - entrance.mid[0], y - entrance.mid[1]];
    return dx * nx + dy * ny > 0 && Math.abs(dx * -ny + dy * nx) < span;
  };
  for (let k = 0; k < 36; k++) {
    const angle = random() * Math.PI * 2;
    const reach = half * (0.35 + random() * 0.5);
    /** @type {[number, number]} */
    const p = [center[0] + Math.cos(angle) * reach, center[1] + Math.sin(angle) * reach];
    const inside = Math.abs(p[0] - center[0]) < half - 1.2
      && Math.abs(p[1] - center[1]) < half - 1.2;
    if (!inside || clearance(p, corners) < clearance_m || inFront(p)) continue;
    if (taken.some(([x, y]) => Math.hypot(x - p[0], y - p[1]) < 1.8)) continue;
    taken.push(p);
    return p;
  }
  return null;
}

// Деревья: точки по квадрантам, детерминированно, по числу из среды.
function treeSpots({ center, half, corners, entrance, pres, random, count }) {
  const taken = [];
  const spots = [];
  for (let i = 0; i < count; i++) {
    const spot = lawnSpot({ center, half, corners, entrance, clearance_m: pres.tree_clearance_m,
      random, taken });
    if (spot) spots.push(spot);
  }
  return spots;
}

// Дерево вида из рецепта: ствол, полоски коры берёзы, кроны-шары или конусы и снежные ярусы.
function plant(THREE, [x, y], scale, kind, materials) {
  const group = new THREE.Group();
  const parts = treeParts(kind);
  group.position.set(x, 0, -y);
  const trunk = new THREE.Mesh(
    new THREE.CylinderGeometry(parts.trunk.r0, parts.trunk.r1, parts.trunk.h, 5),
    parts.bark ? materials.bark : materials.trunk);
  trunk.position.y = parts.trunk.h / 2;
  group.add(trunk);
  if (parts.stripes) {
    for (let i = 0; i < parts.stripes; i++) {
      const stripe = new THREE.Mesh(
        new THREE.CylinderGeometry(parts.trunk.r1 * 1.04, parts.trunk.r1 * 1.04, 0.06, 5),
        materials.bark_dark);
      stripe.position.y = 0.25 + (i * parts.trunk.h * 0.7) / parts.stripes;
      group.add(stripe);
    }
  }
  for (const crown of parts.crowns) {
    const material = materials[parts.material] ?? materials.leaf;
    const crownMesh = crown.shape === "cone"
      ? new THREE.Mesh(new THREE.ConeGeometry(crown.r, crown.h, 6), material)
      : new THREE.Mesh(new THREE.IcosahedronGeometry(crown.r, 1), material);
    crownMesh.position.y = crown.y;
    group.add(crownMesh);
    if (crown.snow) {  // белый ярус поверх зелёного: ель в снегу
      const snow = new THREE.Mesh(new THREE.ConeGeometry(crown.r * 0.9, crown.h * 0.5, 6),
        materials.snow);
      snow.position.y = crown.y + crown.h * 0.18;
      group.add(snow);
    }
  }
  group.scale.setScalar(scale);
  return group;
}

// Кусты-шары у цоколя и по углам: стриженные изумрудные шары не выше метра.
function bushBalls(THREE, { corners, center, entrance, random, material }) {
  const group = new THREE.Group();
  const [nx, ny] = entrance.dir;
  const span = entrance.wall.length_m / 2 + 1.2;
  for (const [x, y] of corners) {
    const [ox, oy] = unit([x - center[0], y - center[1]]);
    const [px, py] = [x + ox * 1.5, y + oy * 1.5];
    const [dx, dy] = [px - entrance.mid[0], py - entrance.mid[1]];
    if (dx * nx + dy * ny > 0 && Math.abs(dx * -ny + dy * nx) < span) continue;
    const r = 0.5 + random() * 0.15;
    const ball = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 1), material);
    ball.position.set(px, r * 0.9, -py);
    ball.scale.y = 0.85;
    group.add(ball);
  }
  return group;
}

// Живая изгородь вдоль дорожки: коробки в две линии по обе стороны, со швом между кустами.
function hedgeRow(THREE, { start, end, side, pres, material }) {
  const group = new THREE.Group();
  const [dx, dy] = unit([end[0] - start[0], end[1] - start[1]]);
  const length = Math.hypot(end[0] - start[0], end[1] - start[1]) - 2.0;
  const [px, py] = [-dy, dx];
  const count = Math.max(3, Math.round(length / 0.85));
  const geometry = new THREE.BoxGeometry(0.8, 0.6, 0.5);
  const offset = pres.path_width_m / 2 + 0.45;
  for (let i = 0; i < count; i++) {
    const t = (i + 0.5) / count;
    const at = [start[0] + dx * (1.0 + length * t), start[1] + dy * (1.0 + length * t)];
    for (const sign of [-1, 1]) {
      const bush = new THREE.Mesh(geometry, material);
      bush.position.set(at[0] + px * offset * sign, 0.3, -(at[1] + py * offset * sign));
      bush.rotation.y = Math.atan2(dy, dx);
      group.add(bush);
    }
  }
  return group;
}

// Валуны: серые низкополигональные камни, вросшие в землю, не ближе зазора к дому.
function boulderField(THREE, { center, half, corners, entrance, pres, random, count, taken, material }) {
  const group = new THREE.Group();
  for (let i = 0; i < count; i++) {
    const spot = lawnSpot({ center, half, corners, entrance, clearance_m: pres.tree_clearance_m * 0.6,
      random, taken });
    if (!spot) continue;
    const r = 0.32 + random() * 0.32;
    const stone = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 1), material);
    stone.position.set(spot[0], r * 0.55, -spot[1]);
    stone.scale.set(1 + random() * 0.35, 0.6 + random() * 0.2, 1 + random() * 0.35);
    stone.rotation.set(random() * 0.5, random() * Math.PI, random() * 0.5);
    group.add(stone);
  }
  return group;
}

// Холмы на горизонте: кольцо приплюснутых низкополигональных куполов за участком, чтобы
// горизонт был живым, а не плоским диском. Снежные шапки — у альпийских и северных сред.
function horizonHills(THREE, { center, fieldHalf, random, snow, material, snowMaterial }) {
  const group = new THREE.Group();
  const count = 16;
  for (let i = 0; i < count; i++) {
    const angle = (i / count) * Math.PI * 2 + random() * 0.12;
    const reach = fieldHalf * (0.84 + random() * 0.1);
    const r = 4 + random() * 5;
    const h = (snow ? 1.4 : 0.8) + random() * (snow ? 2.2 : 1.4);
    const hill = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 1), material);
    hill.scale.y = h / r;
    hill.position.set(center[0] + Math.cos(angle) * reach, h * 0.15 - 0.35,
      -(center[1] + Math.sin(angle) * reach));
    group.add(hill);
    if (snow) {
      const cap = new THREE.Mesh(new THREE.IcosahedronGeometry(r * 0.62, 1), snowMaterial);
      cap.scale.y = 0.26;
      cap.position.y = h * 0.58;
      hill.add(cap);
    }
  }
  return group;
}

export function disposePrescene(group, materials = [], textures = []) {
  group.removeFromParent?.();
  const seen = new Set();
  group.traverse((o) => {
    if (o.isMesh && !seen.has(o.geometry)) {
      seen.add(o.geometry);
      o.geometry.dispose();
    }
  });
  materials.forEach((material) => material.dispose());
  textures.forEach((texture) => texture.dispose());
}

// Собрать предсцену дома: биом по стилю — земля, отмостка, дорожка, деревья, кусты, валуны,
// холмы. Возвращает группу и уборку.
/**
 * @param {{look: Schemas["House3d"], data: Schemas["House3dResponse"],
 *   center: {x: number, z: number}, radius: number, environment?: Partial<Schemas["Environment"]>}} scene
 */
export function buildPrescene(THREE, scene) {
  const { look, data, center, radius, environment } = scene;
  const pres = look.presentation;
  const env = environment ?? {};
  const plan = biomePlan(env);
  const random = seeded(seedOf(data.corners));
  const half = radius + pres.lawn_margin;
  const group = new THREE.Group();
  group.name = "prescene";
  const grass = grassTexture(THREE, env.ground ?? pres.grass, random, plan.ground);
  const apron = surfaceTexture(THREE, env.apron ?? pres.apron, plan.apron, random);
  const paving = surfaceTexture(THREE, env.path ?? pres.path, plan.path, random);
  // ShapeGeometry кладёт UV в метрах плана: repeat — это 1 / размер плитки в метрах.
  grass.repeat.setScalar(1 / 1.5);
  apron.repeat.setScalar(1 / (plan.apron === "gravel" ? 0.8 : 1.2));
  paving.repeat.setScalar(1 / (["gravel", "wood"].includes(plan.path) ? 0.9 : 0.6));
  const textures = [grass, apron, paving];
  const made = [];
  // gf#529: участок и деревья — матовые, без пластикового блика: бликуют только окна и металл.
  const standard = (options) => {
    const material = new THREE.MeshStandardMaterial({ roughness: 0.96, metalness: 0, ...options });
    made.push(material);
    return material;
  };
  // Центр участка в координатах плана: y сцены — высота, план — (x, −z).
  const middle = [center.x, -center.z];
  // За участком — поле: круг много больше участка, иначе его край висит в небе. Круг, а не
  // квадрат: его край в перспективе — плавная линия горизонта, а не угол плана.
  const fieldHalf = radius * 6 + 20;
  const fieldGrass = grass.clone();
  fieldGrass.needsUpdate = true;
  fieldGrass.repeat.setScalar((fieldHalf * 2) / 2.5);
  textures.push(fieldGrass);
  const field = new THREE.Mesh(new THREE.CircleGeometry(fieldHalf, 64),
    standard({ map: fieldGrass, color: 0xffffff, roughness: 0.98 }));
  field.rotation.x = -Math.PI / 2;
  field.position.set(middle[0], -0.06, -middle[1]);
  field.receiveShadow = true;
  group.add(field);
  const lawn = flat(THREE, [[[middle[0] - half, middle[1] - half], [middle[0] + half, middle[1] - half],
    [middle[0] + half, middle[1] + half], [middle[0] - half, middle[1] + half]]],
  standard({ map: grass, color: 0xffffff, roughness: 0.98 }), -0.02);
  lawn.receiveShadow = true;
  group.add(lawn);
  const contour = data.corners;
  const ring = flat(THREE, [offsetContour(contour, pres.apron_m), contour],
    standard({ map: apron, color: 0xffffff, roughness: 0.96 }), 0.012);
  ring.receiveShadow = true;
  group.add(ring);
  const entrance = entranceOf(data.walls);
  const start = [entrance.mid[0] + entrance.dir[0] * (pres.apron_m + 0.1),
    entrance.mid[1] + entrance.dir[1] * (pres.apron_m + 0.1)];
  const end = edgeOf(start, entrance.dir, middle, half);
  const side = [-entrance.dir[1] * pres.path_width_m / 2, entrance.dir[0] * pres.path_width_m / 2];
  const walk = flat(THREE, [[[start[0] - side[0], start[1] - side[1]], [end[0] - side[0], end[1] - side[1]],
    [end[0] + side[0], end[1] + side[1]], [start[0] + side[0], start[1] + side[1]]]],
  standard({ map: paving, color: 0xffffff, roughness: 0.94 }), 0.018);
  walk.receiveShadow = true;
  group.add(walk);
  const materials = {
    trunk: standard({ color: env.trunk ?? pres.tree_trunk, roughness: 0.97 }),
    bark: standard({ color: env.bark ?? pres.tree_trunk, roughness: 0.95 }),
    bark_dark: standard({ color: pres.tree_trunk, roughness: 0.97 }),
    leaf: standard({ color: env.leaf ?? pres.tree_leaf, roughness: 0.95 }),
    leaf_alt: standard({ color: env.leaf_alt ?? pres.tree_leaf, roughness: 0.95 }),
    snow: standard({ color: 0xf3f7fa, roughness: 0.9 }),
    hedge: standard({ color: env.leaf_alt ?? pres.tree_leaf, roughness: 0.96 }),
    stone: standard({ color: env.boulder ?? pres.apron, roughness: 0.98 }),
    hill: standard({ color: env.hill ?? pres.grass, roughness: 1 }),
    hill_snow: standard({ color: 0xeef4f8, roughness: 1 }),
  };
  const spots = treeSpots({ center: middle, half, corners: contour, entrance, pres, random,
    count: plan.trees.length });
  spots.forEach((spot, i) => {
    const kind = plan.trees[i]?.kind ?? "broadleaf";
    group.add(plant(THREE, spot, 0.9 + random() * 0.5, kind, materials));
  });
  if (plan.hedge === "hedge") {
    group.add(hedgeRow(THREE, { start, end, side, pres, material: materials.hedge }));
  } else if (plan.hedge === "balls") {
    group.add(bushBalls(THREE, { corners: contour, center: middle, entrance, random,
      material: materials.hedge }));
  }
  if (plan.boulders) {
    group.add(boulderField(THREE, { center: middle, half, corners: contour, entrance, pres, random,
      count: plan.boulders, taken: [...spots], material: materials.stone }));
  }
  const hills = plan.hills
    ? horizonHills(THREE, { center: middle, fieldHalf, random, snow: env.hill_snow === true,
      material: materials.hill, snowMaterial: materials.hill_snow })
    : null;
  if (hills) group.add(hills);
  group.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = !o.material.map;
      o.receiveShadow = true;
    }
  });
  if (hills) hills.traverse((o) => { if (o.isMesh) o.castShadow = false; });  // холмы за тенями
  return {
    group,
    dispose() {
      disposePrescene(group, made, textures);
    },
  };
}
