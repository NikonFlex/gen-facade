// Предсцена режима «Презентация» дома объёмом (gf#396): газон, отмостка по контуру цоколя,
// дорожка от входа, несколько низкополигональных деревьев и градиентное небо. Всё лёгкое —
// плоскости, низкополигональные геометрии и canvas-текстуры 256 px: режим включается
// переключателем, 60 кадров в секунду на ноутбуке с презентацией.
// Метры плана → сцена (x, высота, −y), как у дома (house3d.js). Материалы — MeshStandardMaterial:
// предсцена видна только с солнцем и тенями.

import { offsetRing } from "/static/house3d_texture.js";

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

// Карта высот рельефа для режима «Презентация»: серый canvas с зерном по виду материала (bumpMap
// берёт яркость). 64 px на ячейку и RepeatWrapping — рельеф идёт мелким шагом, без памяти на стены.
// Из той же карты высот собираются normalMap (свет и тень от шва) и roughnessMap (матовая кладка
// против гладкого металла) — один рисунок, три карты, без второй таблицы видов (gf#534).
const HEIGHTS = new Map();
const BUMPS = new Map();
const NORMALS = new Map();
const ROUGHS = new Map();

function heightCanvas(grain) {
  if (HEIGHTS.has(grain)) return HEIGHTS.get(grain);
  const { canvas, ctx } = squareCanvas(64, true);
  ctx.fillStyle = "#808080";
  ctx.fillRect(0, 0, 64, 64);
  const random = seeded(grain.length * SEED);
  const line = (x0, y0, x1, y1, alpha) => {
    ctx.strokeStyle = `rgba(0,0,0,${alpha})`;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
    ctx.stroke();
  };
  // Зёрна рельефа: пятна разного тона и размера. Цвет тут — яркость bump-карты, не краска.
  const speckle = (count, radius, alpha) => {
    for (let i = 0; i < count; i++) {
      const v = random() > 0.5 ? 0 : 255;
      ctx.fillStyle = `rgba(${v},${v},${v},${alpha[0] + random() * (alpha[1] - alpha[0])})`;
      ctx.beginPath();
      ctx.arc(random() * 64, random() * 64, radius[0] + random() * (radius[1] - radius[0]),
        0, Math.PI * 2);
      ctx.fill();
    }
  };
  if (grain === "brick" || grain === "tile") {  // кладка и черепица: швы и тон каждой штуки
    const rowH = grain === "brick" ? 8 : 16;
    const unitW = 16;
    for (let y = 0; y < 64; y += rowH) {
      const shift = ((y / rowH) % 2) * (unitW / 2);  // соседние ряды — со сдвигом на полштуки
      for (let x = -unitW; x < 64 + unitW; x += unitW) {
        const v = 112 + Math.floor(random() * 80);
        ctx.fillStyle = `rgb(${v},${v},${v})`;
        ctx.fillRect(x + shift + 1, y + 1, unitW - 2, rowH - 2);
        line(x + shift, y, x + shift, y + rowH, 0.45);  // вертикальный шов штуки
      }
      line(0, y, 64, y, 0.55);  // горизонтальный шов ряда
    }
  } else if (grain === "wood") {  // доски и брёвна: продольные волокна
    for (let x = 0; x < 64; x += 9) line(x, 0, x, 64, 0.35);
    for (let i = 0; i < 40; i++) {
      ctx.fillStyle = `rgba(0,0,0,${0.08 + random() * 0.12})`;
      ctx.fillRect(random() * 64, random() * 64, 1, 2 + random() * 6);
    }
  } else if (grain === "metal") {  // фальц профлиста
    for (let x = 0; x < 64; x += 16) line(x, 0, x, 64, 0.55);
  } else if (grain === "stone") {  // камень: крупные неровности и мелкая крошка
    speckle(120, [1.2, 4.0], [0.08, 0.2]);
    speckle(400, [0.4, 1.2], [0.04, 0.1]);
  } else {  // штукатурка и бетон: мелкая зернистость
    speckle(600, [0.3, 1.0], [0.04, 0.1]);
  }
  HEIGHTS.set(grain, canvas);
  return canvas;
}

// Пиксели карты высот — normalMap и roughnessMap строятся из одного чтения холста.
function heightPixels(grain) {
  const source = heightCanvas(grain), size = source.width;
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

export function bumpTexture(THREE, grain) {
  if (!BUMPS.has(grain)) {
    const texture = canvasTexture(THREE, heightCanvas(grain), false);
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
        const n = [dx * 2, dy * 2, 1];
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
      const v = 120 + (src[i] / 255) * 110;
      out.data[i] = out.data[i + 1] = out.data[i + 2] = v;
      out.data[i + 3] = 255;
    }
  });
}

// Трава: зелёная основа и короткие травинки двух тонов. Текстура повторяется на участке.
function grassTexture(THREE, color, random) {
  const { canvas, ctx } = squareCanvas(256);
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 2600; i++) {
    ctx.fillStyle = random() > 0.45 ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.06)";
    ctx.fillRect(random() * 256, random() * 256, 1, 1 + random() * 3);
  }
  return canvasTexture(THREE, canvas, true);
}

// Бетон отмостки и плитки дорожки: крапины и шов через каждые полметра.
function pavingTexture(THREE, color, random, joints) {
  const { canvas, ctx } = squareCanvas(128);
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 700; i++) {
    const v = random() > 0.5 ? 255 : 0;
    ctx.fillStyle = `rgba(${v},${v},${v},${0.04 + random() * 0.06})`;
    ctx.fillRect(random() * 128, random() * 128, 1, 1);
  }
  if (joints) {
    ctx.fillStyle = "rgba(0,0,0,0.18)";
    for (let k = 0; k < 128; k += 32) ctx.fillRect(0, k, 128, 1);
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

// Вход — стена с крыльцом (оно ставится только у стороны с входом), иначе с козырьком, иначе
// с дверью, иначе первая. От неё — дорожка к краю участка.
function entranceOf(walls) {
  const has = (cls) => (w) => w.relief.some((r) => r.cls === cls);
  const wall = walls.find(has("porch")) ?? walls.find(has("canopy")) ?? walls.find(has("door"))
    ?? walls[0];
  const mid = [(wall.left[0] + wall.right[0]) / 2, (wall.left[1] + wall.right[1]) / 2];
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

// Деревья по углам участка: детерминированно, не ближе clearance к стенам и вне полосы перед
// главным фасадом с входом — он должен оставаться виден на снимках.
function treeSpots({ center, half, corners, entrance, pres, random }) {
  const [nx, ny] = entrance.dir;
  const span = entrance.wall.length_m / 2 + 1.2;
  const inFront = ([x, y]) => {
    const [dx, dy] = [x - entrance.mid[0], y - entrance.mid[1]];
    return dx * nx + dy * ny > 0 && Math.abs(dx * -ny + dy * nx) < span;
  };
  const spots = [];
  for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
    for (let k = 0; k < 24; k++) {
      const reach = half * (0.55 + 0.3 * random());
      const p = [center[0] + sx * reach, center[1] + sy * reach * (0.85 + 0.3 * random())];
      const inside = Math.abs(p[0] - center[0]) < half - 1.5
        && Math.abs(p[1] - center[1]) < half - 1.5;
      if (!inside || clearance(p, corners) < pres.tree_clearance_m || inFront(p)) continue;
      spots.push(p);
      break;
    }
  }
  return spots;
}

// Дерево: ствол и крона — два конуса (ель) или низкополигональный шар (лиственное). Геометрий на
// участок — по числу деревьев, каждое не больше шестигранника.
function plant(THREE, [x, y], scale, round, materials) {
  const group = new THREE.Group();
  group.position.set(x, 0, -y);
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.14, 1.5, 5), materials.trunk);
  trunk.position.y = 0.75;
  group.add(trunk);
  if (round) {
    const crown = new THREE.Mesh(new THREE.IcosahedronGeometry(0.95, 0), materials.leaf);
    crown.position.y = 1.85;
    group.add(crown);
  } else {
    for (const [h, r] of [[1.35, 0.95], [2.05, 0.7]]) {
      const cone = new THREE.Mesh(new THREE.ConeGeometry(r, 1.4, 6), materials.leaf);
      cone.position.y = h;
      group.add(cone);
    }
  }
  group.scale.setScalar(scale);
  return group;
}

// Собрать предсцену дома: газон, отмостка, дорожка, деревья. Возвращает группу и уборку.
export function buildPrescene(THREE, { look, data, center, radius }) {
  const pres = look.presentation;
  const random = seeded(seedOf(data.corners));
  const half = radius + pres.lawn_margin;
  const group = new THREE.Group();
  group.name = "prescene";
  const textures = [
    grassTexture(THREE, pres.grass, random),
    pavingTexture(THREE, pres.apron, random, false),
    pavingTexture(THREE, pres.path, random, true),
  ];
  const [grass, apron, paving] = textures;
  // ShapeGeometry кладёт UV в метрах плана: repeat — это 1 / размер плитки в метрах.
  grass.repeat.setScalar(1 / 1.5);
  apron.repeat.setScalar(1 / 0.6);
  paving.repeat.setScalar(1 / 0.6);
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
    standard({ map: fieldGrass, color: 0xd8e2cc, roughness: 0.98 }));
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
    trunk: standard({ color: pres.tree_trunk, roughness: 0.97 }),
    leaf: standard({ color: pres.tree_leaf, roughness: 0.95 }),
  };
  treeSpots({ center: middle, half, corners: contour, entrance, pres, random })
    .forEach((spot, i) => {
      group.add(plant(THREE, spot, 0.9 + random() * 0.5, i % 2 === 0, materials));
    });
  group.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = !o.material.map || o.material === materials.leaf || o.material === materials.trunk;
      o.receiveShadow = true;
    }
  });
  return {
    group,
    dispose() {
      group.traverse((o) => o.isMesh && o.geometry.dispose());
      made.forEach((material) => material.dispose());
      textures.forEach((texture) => texture.dispose());
    },
  };
}
