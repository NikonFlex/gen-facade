// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Дом объёмом: стены по контуру плана с вырезами проёмов и откосами, фасад стороны — текстурой,
// крыша — скатами с досками по рёбрам или плоская плита.
// Данные — /api/runs/<id>/house3d (render/house3d.py): метры плана, y вверх. В сцене three.js
// ось y — вверх, поэтому точка плана (x, y) стоит в (x, высота, −y).
// three.js грузится по адресу из config/viewer.toml только при открытии вкладки.

import { refusedFrom } from "/static/refusal.js";
import {
  MEMBER_KIND, bimAwningRoof, bimChimney, bimColumn, bimDeck, bimDownspout, bimGable, bimGutter,
  bimOpening, bimPost, bimRailing, bimRelief, bimRoof, bimRoofBoard, bimRoofOpening, bimTrim,
  bimWall, bimWallDecor, bimWallZone, pickBim,
} from "/static/house3d_bim.js";
import { flightDelta, turnView } from "/static/house3d_flight.js";
import { Relief } from "/static/house3d_relief.js";
import { buildPrescene, colorTexture, normalTexture, roughnessTexture, skyTexture } from "/static/house3d_scene.js";
import { faceUV, muntinLines, offsetRing, pixels, surfaceOf, wallScale, worldUV } from "/static/house3d_texture.js";

let threeModule = null;

// Два вида 3D (gf#396): технический — как раньше, дешёвый и без теней; презентация — солнце,
// тени, небо и участок для доклада. Переключатель в шапке вкладки, технический по умолчанию.
const MODE = { technical: "technical", presentation: "presentation" };
const ATMOSPHERE = { day: "day", sunset: "sunset" };
const SNAP_NAMES = ["front", "right", "back", "left"];
const SHUTTER_SWING = (12 * Math.PI) / 180;  // поворот створки ставни наружу в «Презентации» (gf#563)

export class HouseStage {
  // look — [house3d] из config/viewer.toml (через /api/options).
  /** @param {Schemas["OptionsResponse"]["house3d"]} look */
  constructor(container, look) {
    this.container = container;
    this.deckTextures = new Map();
    this.look = look;
    this.mode = MODE.technical;
    this.atmosphere = ATMOSPHERE.day;
    this.initialView = { azimuth: -0.6, elevation: 0.52 };
    this.view = { ...this.initialView, distance: 1 };
    this.envMaps = new Map();   // атмосфера → карта отражений неба для стёкол
    this.envPick = "auto";      // среда 3D-презентации: «Авто» следует за стилем (gf#560)
    this.envBox = null;         // переключатель среды в шапке 3D-вида
  }

  get pretty() {
    return this.mode === MODE.presentation;
  }

  // Ответ смотрелки или отказ с причиной; общий у дома объёмом и у просмотра IFC (ifc_view.js).
  async _fetch(url) {
    const res = await fetch(url);
    if (!res.ok) throw await refusedFrom(res);
    return res;
  }

  async load(url) {
    await this.show(await (await this._fetch(url)).json());
  }

  // view — взгляд прежнего дома: после правки дом пересобирается с того же места.
  /** @param {Schemas["House3dResponse"]} data */
  async show(data, view = null) {
    threeModule ??= await import(this.look.three_url);
    this.data = data;
    this._scene(threeModule, data);
    await this._tiles(threeModule, data.swatches);
    this._roof(threeModule, data);
    this._items(threeModule, data.items);
    this._awnings(threeModule, data.items, data.roof);
    this._ground(threeModule);
    this.pxPerM = this._wallScale(data.walls);
    await Promise.all(data.walls.map((w) => this._wall(threeModule, w)));
    this._style();
    this._bind();
    if (!view) return this.fit();
    this.view = { ...view };
    this.render();
  }

  fit() {
    // Презентация — вместе с участком: газон и деревья должны попасть в кадр.
    if (this.homeCenter) this.center.copy(this.homeCenter);
    this.view = { ...this.initialView, distance: this.radius * (this.pretty ? 5 : 3.4) };
    this.render();
  }

  render() {
    const { azimuth: a, elevation: e, distance: d } = this.view;
    const c = this.center;
    this.camera.position.set(c.x + d * Math.cos(e) * Math.sin(a), c.y + d * Math.sin(e),
      c.z + d * Math.cos(e) * Math.cos(a));
    this.camera.lookAt(c);
    this.renderer.render(this.scene, this.camera);
    if (this.onCameraChange && !this._syncing && this.homeCenter && c) {
      this.onCameraChange(
        { ...this.view },
        { x: c.x - this.homeCenter.x, y: c.y - this.homeCenter.y, z: c.z - this.homeCenter.z },
      );
    }
  }

  // Синхронизация камеры между двумя 3D-вьюпортами (gf#739: 3D vs 3D в Lab).
  setCameraSync(fn) {
    this.onCameraChange = fn;
  }

  applyCamera(view, offset) {
    if (!this.camera || !this.renderer || !this.homeCenter || !this.center) return;
    this._syncing = true;
    try {
      this.view = { ...view };
      this.center.set(
        this.homeCenter.x + (offset?.x || 0),
        this.homeCenter.y + (offset?.y || 0),
        this.homeCenter.z + (offset?.z || 0),
      );
      this.render();
    } finally {
      this._syncing = false;
    }
  }

  // Холст, камера и свет: общие у дома объёмом и у просмотра IFC (ifc_view.js).
  _canvas(THREE) {
    const { clientWidth: w, clientHeight: h } = this.container;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, this.look.pixel_ratio_max));
    this.renderer.setSize(w, h);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;  // мягкие края — дешевле VSM
    this.container.replaceChildren(this.renderer.domElement);
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(this.look.background);
    this.camera = new THREE.PerspectiveCamera(35, w / h, 0.1, 1000);
    // Технический свет (по умолчанию): соседние стены дома разной яркости, угол читается.
    this.tech = new THREE.Group();
    this.tech.add(new THREE.AmbientLight(0xffffff, 1.6));
    for (const [x, y, z, k] of [[-1, 2, 1.5, 1.4], [1.5, 1, -1, 0.6]]) {
      const light = new THREE.DirectionalLight(0xffffff, k);
      light.position.set(x, y, z);
      this.tech.add(light);
    }
    // Свет презентации: солнце с тенями и подсветка неба/земли. Заполняется в _style, когда
    // известен размер дома; до тех пор группа скрыта.
    this.sun = new THREE.DirectionalLight(0xffffff, 1);
    this.sun.castShadow = true;
    this.hemi = new THREE.HemisphereLight(0xffffff, 0x444444, 1);
    this.sunGroup = new THREE.Group();
    this.sunGroup.add(this.sun, this.sun.target, this.hemi);
    this.sunGroup.visible = false;
    this.scene.add(this.tech, this.sunGroup);
  }

  _scene(THREE, data) {
    this.prescene?.dispose();  // прежний дом: его газон и деревья отдают текстуры и геометрии
    for (const sky of this.skies?.values() ?? []) sky.dispose();
    this._dropEnvironments();  // карты отражений — от прежнего контекста
    this._canvas(THREE);
    const xs = data.corners.map(([x]) => x), zs = data.corners.map(([, y]) => -y);
    const mid = (v) => (Math.min(...v) + Math.max(...v)) / 2;
    this.center = new THREE.Vector3(mid(xs), data.eaves_m / 2, mid(zs));
    this.homeCenter = this.center.clone();
    this.radius = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs), data.eaves_m) / 2;
    this.relief = new Relief(THREE, this.look, data.trim);
    this.trim = data.trim;  // размеры наличника, ставни, филёнки двери (config/sheet.toml)
    this.materials = new Map();  // цвет или id материала → материал: выступов десятки, видов — единицы
    this.tiles = new Map();  // id материала → { texture, size_m } ячейки рисунка
    this.pbr = data.pbr;
    this.kinds = new Map(Object.entries(data.kinds ?? {}));  // id материала → вид библиотеки
    this.skies = new Map();  // атмосфера + среда → текстура неба
    this.prescene = buildPrescene(THREE, { look: this.look, data, center: this.center,
      radius: this.radius, environment: this._environment(data) });
    this.prescene.group.visible = this.pretty;
    this.scene.add(this.prescene.group);
  }

  // Шаг текстур стен — желаемый px_per_m, но чтобы стена влезла в MAX_TEXTURE_SIZE видеокарты и
  // не больше texture_max_px, а все стены вместе — в бюджет памяти (gf#353).
  _wallScale(walls) {
    const gl = this.renderer.getContext();
    const maxSide = Math.min(this.look.texture_max_px, gl.getParameter(gl.MAX_TEXTURE_SIZE));
    return wallScale(walls.map((w) => [w.length_m, w.height_m]), this.look.px_per_m, maxSide,
      this.look.texture_budget_mpx * 1e6);
  }

  // Текстура из холста: цвет как sRGB, повтор рисунка и анизотропия — общие у рисунков
  // материалов и настила террасы.
  _texture(THREE, canvas) {
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
    return texture;
  }

  // Ячейки рисунков материалов (swatches дома) → повторяющиеся текстуры: кровлю и выступы
  // выкладывают ими тем же шагом, что на листе. Ячейка мала, поэтому шаг — желаемый px_per_m.
  async _tiles(THREE, swatches) {
    await Promise.all(Object.entries(swatches).map(async ([id, s]) => {
      const canvas = await rasterize(s.svg, pixels(s.width_m, this.look.px_per_m),
        pixels(s.height_m, this.look.px_per_m));
      const texture = this._texture(THREE, canvas);
      this.tiles.set(id, { texture, size_m: [s.width_m, s.height_m] });
    }));
  }

  // Материал кровли, выступа или стены: в «Техническом» режиме — MeshLambertMaterial с SVG-рисунком
  // листа (`svgMap` / `tiles`), как раньше; в «Презентации» — гладкий матовый Standard без карт
  // рельефа для `plaster`/`concrete`, единая PBR-тройка (`colorMap` + `normalMap` + `roughnessMap`)
  // без второй SVG-штриховки для рельефных материалов, бликующее стекло поверх тёмной подложки (gf#563).
  _material(THREE, spec) {
    const tile = spec.id != null ? this.tiles.get(spec.id) : null;
    const techMap = spec.svgMap ?? spec.map ?? tile?.texture ?? null;
    const kind = spec.kind ?? (spec.id != null ? this.kinds.get(spec.id) : null);
    const key = [spec.id, spec.color, spec.side, kind, techMap?.uuid, spec.span].join("|");
    if (this.materials.has(key)) return this.materials.get(key);
    const shared = {
      ...(spec.side && { side: spec.side }),
      ...(!this.pretty && spec.svgMap && { alphaTest: 0.5 }),
    };
    let material;
    if (!this.pretty) {
      const color = kind === "glass" ? spec.color ?? this.look.presentation.glass : spec.color;
      material = new THREE.MeshLambertMaterial({ ...(techMap ? { map: techMap } : { color }), ...shared });
    } else if (kind === "backing") {
      material = new THREE.MeshStandardMaterial({
        color: spec.color ?? this.look.presentation.glass_backing,
        roughness: 0.95, metalness: 0, ...shared,
      });
    } else if (kind === "glass") {
      material = new THREE.MeshPhysicalMaterial({
        color: this.look.presentation.glass, roughness: 0.04, metalness: 0.12,
        clearcoat: 1.0, clearcoatRoughness: 0.03, reflectivity: 1.0, envMapIntensity: 1.6,
        transparent: true, opacity: this.look.presentation.glass_opacity, ...shared,
      });
    } else {
      const surface = surfaceOf(kind, this.pbr);
      if (spec.map || surface.smooth) {
        material = new THREE.MeshStandardMaterial({
          ...(spec.map ? { map: spec.map } : {}),
          color: spec.color ?? "#ffffff",
          roughness: surface.roughness, metalness: surface.metalness,
          bumpMap: null, normalMap: null, roughnessMap: null, ...shared,
        });
      } else {
        const [w, h] = spec.span ?? tile?.size_m ?? [1, 1];
        const colorMap = this._surfaceMap(THREE, colorTexture, surface, [w, h]);
        const normalMap = this._surfaceMap(THREE, normalTexture, surface, [w, h]);
        const roughnessMap = this._surfaceMap(THREE, roughnessTexture, surface, [w, h]);
        material = new THREE.MeshStandardMaterial({
          color: spec.color ?? "#ffffff", map: colorMap,
          roughness: surface.roughness, metalness: surface.metalness,
          bumpMap: null, normalMap,
          normalScale: new THREE.Vector2(surface.normal, surface.normal),
          roughnessMap, ...shared,
        });
        material.userData.ownedMaps = [colorMap, normalMap, roughnessMap];
      }
    }
    material.userData.gf = { ...spec, kind };
    this.materials.set(key, material);
    return material;
  }

  // Карта PBR на материал: общая текстура вида, своя копия с повтором в одном масштабе в метрах
  // (`tile_w_m × tile_h_m`) для colorMap, normalMap и roughnessMap (gf#534, gf#563).
  _surfaceMap(THREE, make, surface, [w, h]) {
    const map = make(THREE, surface.grain).clone();
    map.needsUpdate = true;
    map.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
    map.repeat.set(w / surface.tile_w_m, h / surface.tile_h_m);
    return map;
  }

  // Сменить материалы у всех мешей, построенных через _material: кэш другой, а он ещё держит
  // текстуры вида. Переключение режима — редкое действие, пересборка материалов дешева.
  _rematerial(THREE) {
    for (const m of this.materials.values()) {
      for (const map of m.userData.ownedMaps ?? []) map?.dispose();
      m.dispose();
    }
    this.materials.clear();
    this.scene.traverse((o) => {
      if (o.isMesh && o.material?.userData?.gf) o.material = this._material(THREE, o.material.userData.gf);
    });
  }

  _roof(THREE, data) {
    const roofBim = bimRoof(data.roof, data.eaves_m, this.kinds);
    const gableBim = bimGable(data.roof, this.kinds);
    if (data.roof.faces.length) {
      this._slopes(THREE, data.roof, { faces: roofBim, above: gableBim });
      this._roofBoards(THREE, data.roof);
    } else {
      // Дом из частей разной высоты (gf#322): плита над каждой частью на её карнизе и стены
      // перепада высот (gf#562) между соседними частями.
      const slabs = data.roof.slabs || [{ shape: data.roof.flat, height_m: data.eaves_m }];
      for (const { shape, height_m } of slabs) this._slab(THREE, shape, height_m, data.roof, roofBim);
      for (const c of data.roof.step_cornices || []) {
        this._prism(THREE, c, bimRelief(-1, {
          cls: "cornice", x0: 0, x1: 0, y0: c.z0, y1: c.z1, depth: 0, color: c.color,
        }, this.kinds));
      }
      if (data.roof.above?.length) {
        this._slopes(THREE, { ...data.roof, faces: [], windows: [], skylight_frames: [], skylights: [] },
          { above: gableBim });
      }
    }
  }

  // Лобовые и торцевые доски по краям свесов и коньковая планка по рёбрам конька (gf#534):
  // рёбра собираем по граням скатов — внутреннее ребро двух скатов на их верхней отметке и есть
  // конёк, крайняя кромка одной грани — свес или торец. Цвет — отделки дома, размеры — из конфига.
  _roofBoards(THREE, roof) {
    const edges = new Map();
    for (const face of roof.faces || []) {
      const top = Math.max(...face.map(([, , z]) => z));
      for (let i = 0; i < face.length; i++) {
        const a = face[i], b = face[(i + 1) % face.length];
        const key = edgeKey(a, b);
        const edge = edges.get(key) ?? { a, b, n: 0, top: [] };
        edge.n += 1;
        edge.top.push(top);
        edges.set(key, edge);
      }
    }
    const color = roof.board_color || this.look.edges;
    const material = this._material(THREE, { color });
    const at = (p) => [p[0], p[2], -p[1]];  // план (x, y, высота) → сцена (x, высота, −y)
    for (const e of edges.values()) {
      const [a, b] = [at(e.a), at(e.b)];
      const flat = Math.abs(e.a[2] - e.b[2]) < 1e-6;
      const len = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
      if (e.n === 1) {
        const mesh = this._beam(THREE, this.scene, a, b, this.look.fascia_m, this.look.fascia_depth_m,
          material, -this.look.fascia_m / 2);
        if (mesh) mesh.userData.bim = bimRoofBoard("fascia", len, color);
      } else if (e.n === 2 && flat && e.top.every((z) => e.a[2] >= z - 1e-6 && e.b[2] >= z - 1e-6)) {
        const mesh = this._beam(THREE, this.scene, a, b, this.look.ridge_h_m, this.look.ridge_w_m,
          material, this.look.ridge_h_m / 2);
        if (mesh) mesh.userData.bim = bimRoofBoard("ridge", len, color);
      }
    }
  }

  // Дымовая труба, желоб и водосточные трубы (gf#454): план (x, y) и высота → сцена (x, высота, −y).
  _items(THREE, items) {
    const at = ([x, y], h) => new THREE.Vector3(x, h, -y);
    const add = (parent, geo, color, position, { edges = true, kind = null } = {}) => {
      const mesh = new THREE.Mesh(geo, this._material(THREE, { color, kind }));
      mesh.position.copy(position);
      if (edges) mesh.add(this._edges(THREE, geo));  // рёбра — дочерние: повторяют поворот
      parent.add(mesh);
      return mesh;
    };
    const tube = (parent, a, b, r, color) => {
      const len = a.distanceTo(b);
      if (len < 1e-6) return null;
      const m = add(parent, new THREE.CylinderGeometry(r, r, len, 14), color,
        a.clone().add(b).multiplyScalar(0.5), { edges: false, kind: "metal" });
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
      return m;
    };
    for (const c of items.chimneys) this._prism(THREE, c, bimChimney(c));
    for (const g of items.gutters) {
      const za = g.za ?? g.z, zb = g.zb ?? g.z;
      const r = g.size * 0.52;
      const [a, b] = [at(g.a, za), at(g.b, zb)];
      const len = a.distanceTo(b);
      if (len < 1e-6) continue;
      const grp = new THREE.Group();
      grp.userData.bim = bimGutter(g);
      this.scene.add(grp);
      // Полукруглый открытый сверху жёлоб: ось вдоль a→b (с точным уклоном), дно вниз.
      const axis = b.clone().sub(a).normalize();
      const side = new THREE.Vector3(0, -1, 0).cross(axis).normalize();
      const down = axis.clone().cross(side).normalize();
      const mat4 = new THREE.Matrix4().makeBasis(down, axis, side);
      const trough = new THREE.CylinderGeometry(r, r, len, 14, 1, true, 0, Math.PI);
      const mesh = new THREE.Mesh(trough, this._material(THREE, {
        color: g.color, kind: "metal", side: THREE.DoubleSide,
      }));
      mesh.position.copy(a.clone().add(b).multiplyScalar(0.5));
      mesh.quaternion.setFromRotationMatrix(mat4);
      grp.add(mesh);
      // Торцевые заглушки полукругом на обоих концах жёлоба.
      const capGeo = new THREE.CircleGeometry(r, 12, -Math.PI / 2, Math.PI);
      for (const [end, sign] of [[a, -1], [b, 1]]) {
        const cap = new THREE.Mesh(capGeo, this._material(THREE, {
          color: g.color, kind: "metal", side: THREE.DoubleSide,
        }));
        cap.position.copy(end);
        cap.quaternion.setFromRotationMatrix(
          new THREE.Matrix4().makeBasis(down, side.clone().multiplyScalar(sign), axis.clone().multiplyScalar(sign)));
        grp.add(cap);
      }
    }
    for (const p of items.pipes) {
      const grp = new THREE.Group();
      grp.userData.bim = bimDownspout(p);
      this.scene.add(grp);
      const r = p.radius;
      const [top, knee, base, tip] = p.path.map(([x, y, z]) => at([x, y], z));
      const [low, high, r0, r1] = p.funnel;
      add(grp, new THREE.CylinderGeometry(r1, r0, high - low, 14), p.color,
        at(p.elbow, (low + high) / 2), { edges: false, kind: "metal" });
      tube(grp, base, knee, r, p.color);
      tube(grp, knee, top, r, p.color);
      tube(grp, base, tip, r, p.color);
      for (const frac of [0.35, 0.72]) {  // тонкие хомуты крепления
        const y = base.y + (knee.y - base.y) * frac;
        add(grp, new THREE.CylinderGeometry(r * 1.28, r * 1.28, 0.03, 14), p.color,
          at(p.center, y), { edges: false, kind: "metal" });
      }
    }
  }

  // Призма по четырём углам в плане от z0 до z1 (труба, настил под навесом). Настил несёт вид
  // материала (`kind`, gf#539): доска, камень или бетон — своей текстурой в метре плана.
  _prism(THREE, c, bim = null) {
    const shape = new THREE.Shape(c.footprint.map(([x, y]) => new THREE.Vector2(x, y)));
    const geo = new THREE.ExtrudeGeometry(shape, { depth: c.z1 - c.z0, bevelEnabled: false });
    geo.rotateX(-Math.PI / 2);
    const map = c.kind ? this._deckTexture(THREE, c.kind, c.tint ?? c.color) : null;
    const mesh = new THREE.Mesh(geo, this._material(THREE, {
      color: map ? "#ffffff" : c.color, map }));
    mesh.position.set(0, c.z0, 0);
    return this._addMesh(THREE, mesh, geo, bim);
  }

  _addMesh(THREE, mesh, geo, bim = null, childEdges = true) {
    if (bim) mesh.userData.bim = bim;
    if (childEdges) {
      mesh.add(this._edges(THREE, geo));
      this.scene.add(mesh);
    } else {
      this.scene.add(mesh, this._edges(THREE, geo));
    }
    return mesh;
  }

  // Текстура настила террасы (gf#539): ячейка 1 × 1 м в метрах плана, поэтому доска или плитка
  // идут тем же шагом на любой площадке. Цвет — настила, швы и зёрна — темнее и светлее его.
  _deckTexture(THREE, kind, color) {
    const key = `${kind}|${color}`;
    if (this.deckTextures.has(key)) return this.deckTextures.get(key);
    const side = 256;  // 1 м → 256 px
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = side;
    const g = canvas.getContext("2d");
    const base = color || this.look.roof;
    g.fillStyle = base;
    g.fillRect(0, 0, side, side);
    const shade = (amount) => {
      const n = parseInt(base.slice(1), 16);
      const mix = (v) => Math.max(0, Math.min(255, Math.round(v + amount)));
      return `rgb(${mix(n >> 16)},${mix((n >> 8) & 255)},${mix(n & 255)})`;
    };
    if (kind === "wood") {
      const step = Math.round(side * 0.14);  // доска 140 мм
      for (let y = 0, i = 0; y < side; y += step, i++) {
        g.fillStyle = shade(i % 2 ? 6 : -6);
        g.fillRect(0, y, side, step);
        g.strokeStyle = shade(-38);
        g.lineWidth = 2;
        g.beginPath();
        g.moveTo(0, y + 0.5);
        g.lineTo(side, y + 0.5);
        g.stroke();
        g.strokeStyle = shade(-14);
        g.lineWidth = 1;
        for (let k = 0; k < 4; k++) {
          const gy = y + step * (0.2 + k * 0.2);
          g.beginPath();
          g.moveTo(0, gy);
          g.bezierCurveTo(side / 3, gy + 2, (2 * side) / 3, gy - 2, side, gy);
          g.stroke();
        }
      }
    } else if (kind === "stone") {
      const step = side * 0.5;  // плитка 500 мм
      for (let y = 0, row = 0; y < side; y += step, row++) {
        for (let x = 0, col = 0; x < side; x += step, col++) {
          g.fillStyle = shade(((row + col) % 3 - 1) * 7);
          g.fillRect(x, y, step, step);
        }
      }
      g.strokeStyle = shade(-30);
      g.lineWidth = 2;
      for (let q = 0; q <= side; q += step) {
        g.beginPath();
        g.moveTo(q, 0);
        g.lineTo(q, side);
        g.moveTo(0, q);
        g.lineTo(side, q);
        g.stroke();
      }
    } else {
      for (let i = 0; i < side * 4; i++) {  // бетон: мелкое зерно
        const x = (i * 97) % side, y = (i * 53) % side;
        g.fillStyle = shade(((i * 7) % 9) - 4);
        g.fillRect(x, y, 2, 2);
      }
    }
    const texture = this._texture(THREE, canvas);
    this.deckTextures.set(key, texture);
    return texture;
  }

  // Кусок колонны или ограждения (gf#539): квадратное сечение от точки `a` к `b` высотами
  // `za`/`zb`, стороны `ta`/`tb` (сужающаяся колонна). Стекло (`rail-pane`) — плоский экран между
  // точками от низа до верха.
  _member(THREE, m, bim = null) {
    const at = (p, h) => new THREE.Vector3(p[0], h, -p[1]);
    const kind = MEMBER_KIND[m.part] ?? "wood";
    if (m.part === "rail-pane") {
      const [a, b] = [at(m.a, m.za), at(m.b, m.za)];
      const [c, d] = [at(m.b, m.zb), at(m.a, m.zb)];
      const geo = new THREE.BufferGeometry().setFromPoints([a, b, c, a, c, d]);
      geo.computeVertexNormals();
      const mesh = new THREE.Mesh(geo, this._material(THREE, { color: m.color, kind,
        side: THREE.DoubleSide }));
      mesh.userData.glazing = true;  // стекло не отбрасывает тень
      this._addMesh(THREE, mesh, geo, bim, false);
      return;
    }
    const [a, b] = [at(m.a, m.za), at(m.b, m.zb)];
    const length = a.distanceTo(b);
    if (length < 1e-6) return;
    const geo = new THREE.CylinderGeometry(m.tb / Math.SQRT2, m.ta / Math.SQRT2, length, 4);
    geo.rotateY(Math.PI / 4);  // квадрат гранями к стене, а не углом
    const mesh = new THREE.Mesh(geo, this._material(THREE, { color: m.color, kind }));
    mesh.position.copy(a).add(b).multiplyScalar(0.5);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0),
      b.clone().sub(a).normalize());
    this._addMesh(THREE, mesh, geo, bim);
  }

  // Навесы на столбах (gf#472): кровля — профиль, выдавленный от `origin` по `sweep` на `length`;
  // в сцене (x, высота, −y) базис профиля (`x_axis`, вверх, −`sweep`) правый, поэтому выдавливание
  // идёт от конца назад. Плита постоянной толщины — гранями (`awning_faces`) тем же путём, что скаты дома.
  // Столбы — бруски по центру в плане.
  _awnings(THREE, items, roof) {
    const at = ([x, y], h) => new THREE.Vector3(x, h, -y);
    for (const a of items.awnings || []) {
      const shape = new THREE.Shape(a.profile.map(([d, z]) => new THREE.Vector2(d, z)));
      const geo = new THREE.ExtrudeGeometry(shape, { depth: a.length, bevelEnabled: false });
      const mesh = new THREE.Mesh(geo, this._material(THREE, {
        id: a.material, color: a.color || this.look.roof }));
      const [xx, xy, sx, sy] = [...a.x_axis, ...a.sweep];
      mesh.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(
        new THREE.Vector3(xx, 0, -xy), new THREE.Vector3(0, 1, 0), new THREE.Vector3(-sx, 0, sy)));
      mesh.position.copy(at([a.origin[0] + sx * a.length, a.origin[1] + sy * a.length], 0));
      mesh.userData.bim = bimAwningRoof(a, this.kinds);
      mesh.add(this._edges(THREE, geo));
      this.scene.add(mesh);
    }
    const faces = items.awning_faces || [];
    if (faces.length) {  // те же грани и рисунок, что у скатов дома (`_slopes`): без шва на стыке
      this._slopes(THREE, { ...roof, faces, above: [], windows: [], skylight_frames: [], skylights: [] },
        { faces: bimAwningRoof(roof, this.kinds) });
    }
    const gables = items.awning_gables || [];
    if (gables.length) {  // фронтон навеса — стена дома, тем же рисунком, что стена над карнизом
      this._slopes(THREE, { ...roof, faces: [], above: gables, windows: [],
        skylight_frames: [], skylights: [] },
        { above: bimAwningRoof({ material: roof.wall_material, color: roof.wall }, this.kinds, "gable") });
    }
    for (const d of items.decks || []) this._prism(THREE, d, bimDeck(d));  // настил под навесом
    // Колонны и ограждение по стилю (gf#539): классика, брус с подкосами, крафтсмен, сталь;
    // балясины, крестовины, рейки или стекло. Старый ответ без `columns` — бруски `posts`.
    if (items.columns?.length) {
      for (const m of items.columns) this._member(THREE, m, bimColumn(m));
    } else {
      for (const p of items.posts || []) {
        const geo = new THREE.BoxGeometry(p.size, p.z1, p.size);
        const mesh = new THREE.Mesh(geo, this._material(THREE, { color: p.color }));
        mesh.position.copy(at(p.center, p.z1 / 2));
        mesh.rotation.y = Math.atan2(p.u[1], p.u[0]);
        mesh.userData.bim = bimPost(p);
        mesh.add(this._edges(THREE, geo));
        this.scene.add(mesh);
      }
    }
    for (const m of items.rails || []) this._member(THREE, m, bimRailing(m));
  }

  _slab(THREE, outline, height, roof, bim = null) {
    const shape = new THREE.Shape(outline.map(([x, y]) => new THREE.Vector2(x, y)));
    const geo = new THREE.ExtrudeGeometry(shape, { depth: roof.thickness_m, bevelEnabled: false });
    geo.rotateX(-Math.PI / 2);  // (x, y) плана → (x, −z); выдавливание — вверх
    const slab = new THREE.Mesh(geo, this._material(THREE, {
      id: roof.material, color: roof.color || this.look.roof }));
    slab.position.y = height;
    if (bim) slab.userData.bim = bim;
    this.scene.add(slab, this._edges(THREE, geo, slab.position));
  }

  // Скаты и стены над карнизом (gf#320): многоугольники (x, y плана, высота) → треугольники
  // (стены над карнизом выпуклые — веер, скаты — по плану); (x, y, h) плана → (x, h, −y) сцены, как у стен.
  _slopes(THREE, roof, bims = null) {
    const parts = [
      ["faces", roof.faces, roof.material, roof.color || this.look.roof, null],
      ["above", roof.above, roof.wall_material, roof.wall || this.look.roof, null],
      // окна во фронтоне (gf#321): стекло чуть перед гладким многоугольником фронтона
      ["windows", roof.windows || [], null, roof.glass, "glass"],
      // мансардные окна (gf#456): рама и стекло на верху кровли, высоты уже с толщиной кровли
      ["skylight_frames", roof.skylight_frames || [], null, this.look.edges, null],
      ["skylights", roof.skylights || [], null, roof.glass, "glass"],
    ];
    for (const [role, shapes, id, color, kind] of parts) {
      const material = this._material(THREE, { id, color, side: THREE.DoubleSide, kind });
      for (const shape of shapes) {
        const lift = role === "faces" ? roof.thickness_m : 0;  // грань ската — низ плиты (gf#447)
        const points = shape.map(([x, y, h]) => new THREE.Vector3(x, h + lift, -y));
        let tris = fan(points.map((_, i) => i));
        if (role === "faces") {
          // скат плоский, но после обрыва на стене соседней части не обязательно выпуклый: по плану
          const flat = shape.map(([x, y]) => new THREE.Vector2(x, y));
          tris = THREE.ShapeUtils.triangulateShape(flat, []).flat();
        }
        const geo = new THREE.BufferGeometry().setFromPoints(tris.map((i) => points[i]));
        geo.computeVertexNormals();
        if (id != null) this._faceUV(THREE, geo, points, tris, this.tiles.get(id)?.size_m ?? [1, 1]);
        const bim = this._slopeBim(role, shape, roof, bims);
        this._addMesh(THREE, new THREE.Mesh(geo, material), geo, bim, false);
        // Низ свеса и торцы кровли — сплошным цветом без UV-рисунка (gf#447, gf#399)
        if (lift) this._slopeBody(THREE, points, tris, lift,
          this._material(THREE, { color, side: THREE.DoubleSide }), bim);
      }
    }
  }

  _slopeBim(role, shape, roof, bims) {
    if (role === "faces") return bims?.faces ?? null;
    if (role === "above") return bims?.above ?? null;
    if (role === "windows") return bimRoofOpening("GableWindow", shape, roof.glass);
    if (role === "skylights" || role === "skylight_frames") {
      return bimRoofOpening("Skylight", shape, roof.glass);
    }
    return null;
  }

  // Толща ската (gf#447): points — верх плиты (грань, поднятая на t), низ — грань, торцы —
  // вертикальные четырёхугольники по всем рёбрам: внутренние спрятаны под соседними скатами.
  _slopeBody(THREE, points, tris, t, material, bim = null) {
    const down = new THREE.Vector3(0, -t, 0);
    const low = points.map((p) => p.clone().add(down));
    const pos = [];
    const add = (...ps) => ps.forEach((p) => pos.push(p.x, p.y, p.z));
    tris.forEach((i) => add(low[i]));
    points.forEach((a, i) => {
      const j = (i + 1) % points.length;
      add(low[i], low[j], points[j], low[i], points[j], points[i]);
    });
    const geo = this._geometry(THREE, pos);
    this._addMesh(THREE, new THREE.Mesh(geo, material), geo, bim, false);
  }

  // UV по метрам рисунка: ряды идут по скату вверх, как на фасаде листа.
  _faceUV(THREE, geo, points, tris, tile) {
    const uv = faceUV(points.map((p) => [p.x, p.y, p.z]), [this.center.x, this.center.y, this.center.z], tile);
    const flat = tris.flatMap((i) => uv[i]);
    geo.setAttribute("uv", new THREE.Float32BufferAttribute(flat, 2));
  }

  _ground(THREE) {
    const ground = new THREE.Mesh(new THREE.CircleGeometry(this.radius * 4, 48),
      new THREE.MeshLambertMaterial({ color: this.look.ground }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(this.center.x, -0.01, this.center.z);
    ground.receiveShadow = true;
    this.ground = ground;
    this.scene.add(ground);
  }

  _edges(THREE, geo, position) {
    if (!this.look.outline) return new THREE.Group();  // рёбра выключены в настройках
    const lines = new THREE.LineSegments(new THREE.EdgesGeometry(geo),
      new THREE.LineBasicMaterial({ color: this.look.edges }));
    if (position) lines.position.copy(position);
    return lines;
  }

  // Обводка стены по её силуэту (x от левого края, высота), а не по прямоугольнику плоскости:
  // выше ступени текстура прозрачна, а рамка висела бы над нижней частью и шла по её крыше (gf#431).
  _outline(THREE, w) {
    if (!this.look.outline) return new THREE.Group();
    const ring = w.outline || [[0, 0], [w.length_m, 0], [w.length_m, w.height_m], [0, w.height_m]];
    const points = ring.map(([x, y]) => new THREE.Vector3(x - w.length_m / 2, y - w.height_m / 2, 0));
    return new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(points),
      new THREE.LineBasicMaterial({ color: this.look.edges }));
  }

  async _wall(THREE, w) {
    const canvas = await rasterize(w.svg, pixels(w.length_m, this.pxPerM), pixels(w.height_m, this.pxPerM));
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
    const geo = this._wallGeometry(THREE, w);
    const wall = new THREE.Mesh(geo, this._material(THREE, {
      id: `wall:${w.side}`, color: w.color, kind: this.kinds.get(w.material),
      svgMap: texture, span: [w.length_m, w.height_m],
    }));
    wall.userData.bim = bimWall(w, this.kinds);
    const [[lx, ly], [rx, ry]] = [w.left, w.right];
    wall.position.set((lx + rx) / 2, w.height_m / 2, -(ly + ry) / 2);
    // Плоскость смотрит по +z; поворот ставит её лицом по нормали стороны, и тогда её +x идёт
    // от левого края стены к правому, если смотреть снаружи.
    const [nx, ny] = w.normal;
    wall.rotation.y = Math.atan2(nx, -ny);
    const outline = this._outline(THREE, w);
    outline.position.copy(wall.position);
    outline.rotation.y = wall.rotation.y;
    this.scene.add(wall, outline);
    // Проёмы и декор — в осях стены: x от её левого края, y от земли, z наружу.
    const frame = new THREE.Group();
    frame.position.copy(wall.position);
    frame.rotation.y = wall.rotation.y;
    this.scene.add(frame);
    this._wallZones(THREE, frame, w);
    this._openings3d(THREE, frame, w);
    this._trims3d(THREE, frame, w);
    this._relief(THREE, w, wall.rotation.y);
    this._decor(THREE, w, wall.rotation.y);
    this.render();
  }

  // Зоны второй отделки (акцент, пояс) для «Презентации» (gf#563): свой PBR-материал и цвет,
  _planarGeo(THREE, outer, holes, w, divX, divY) {
    const shape = this._ccwShape(THREE, outer, w);
    for (const h of holes) shape.holes.push(this._cwPath(THREE, h, w));
    const geo = new THREE.ShapeGeometry(shape, 1);
    geo.computeVertexNormals();
    const pos = geo.attributes.position, uv = new Float32Array(pos.count * 2);
    for (let i = 0; i < pos.count; i++) {
      uv[i * 2] = (pos.getX(i) + w.length_m / 2) / divX;
      uv[i * 2 + 1] = (pos.getY(i) + w.height_m / 2) / divY;
    }
    geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    return geo;
  }

  // проёмы уже вырезаны в house3d.py; в «Техническом» режиме скрыты (там их рисует SVG стены).
  _wallZones(THREE, parent, w) {
    for (const z of w.zones || []) {
      const geo = this._planarGeo(THREE, z.outer, z.holes || [], w, 1, 1);
      const mesh = new THREE.Mesh(geo, this._material(THREE, {
        id: z.material, color: z.color, kind: z.kind, span: [1, 1],
      }));
      mesh.position.z = 0.004;
      mesh.visible = this.pretty;
      mesh.userData.prettyOnly = true;
      mesh.userData.bim = bimWallZone(w.side, z);
      parent.add(mesh);
    }
  }

  // Стена с настоящими вырезами проёмов (gf#534): силуэт стены и дыры под окна и двери. UV —
  // метры стены, делённые на её длину и высоту: рисунок фасада ложится на стену без сдвига, а
  // вырез убирает нарисованное окно — в проёме стоит объёмная рама.
  _wallGeometry(THREE, w) {
    const L = w.length_m, H = w.height_m;
    const ring = w.outline || [[0, 0], [L, 0], [L, H], [0, H]];
    return this._planarGeo(THREE, ring, (w.openings || []).map((o) => o.outline), w, L, H);
  }

  _ccwShape(THREE, points, w) {
    return new THREE.Shape(this._ringPoints(THREE, points, w, false));
  }

  _cwPath(THREE, points, w) {
    return new THREE.Path(this._ringPoints(THREE, points, w, true));
  }

  _ringPoints(THREE, points, w, clockwise) {
    return winding(points, clockwise).map(([x, y]) =>
      new THREE.Vector2(wallX(w, x), wallY(w, y)));
  }

  // Коробка рамы окна или двери: кольцо между контуром проёма и его сжатием на frame_m, выдавленное
  // внутрь стены на frame_depth_m. Арка и овал сохраняют свой контур, а не становятся прямоугольником.
  _ringGeometry(THREE, w, o) {
    const inner = offsetRing(winding(o.outline, false), o.frame_m);
    const shape = this._ccwShape(THREE, o.outline, w);
    shape.holes.push(this._cwPath(THREE, inner, w));
    return new THREE.ExtrudeGeometry(shape, { depth: this.look.frame_depth_m,
      bevelEnabled: false, curveSegments: 1 });
  }

  // Коробка в глубине проёма: кольцо на reveal_m внутрь стены. Возвращает внутренний контур —
  // по нему ставятся стекло и переплёты, а дверь — ещё и полотно.
  _recessedFrame(THREE, parent, w, o) {
    const frame = this._material(THREE, { color: o.frame_color });
    const depth = this.look.frame_depth_m;
    const geo = this._ringGeometry(THREE, w, o);
    geo.translate(0, 0, -o.reveal_m - depth);
    parent.add(new THREE.Mesh(geo, frame));
    return { frame, depth, inner: offsetRing(winding(o.outline, false), o.frame_m) };
  }

  // Откосы проёма: по каждому ребру контура — стенка от плоскости стены внутрь на reveal_m.
  // Строится внутри группы проёма, чтобы клик по откосу выбирал само окно, дверь или ворота (gf#654).
  _reveal(THREE, parent, w, o) {
    if (o.reveal_m <= 0) return;
    const material = this._material(THREE, { color: w.color || this.look.edges, side: THREE.DoubleSide });
    const ring = winding(o.outline, false), pos = [];
    for (let i = 0; i < ring.length; i++) {
      const p = ring[i], q = ring[(i + 1) % ring.length];
      const ax = wallX(w, p[0]), ay = wallY(w, p[1]), bx = wallX(w, q[0]), by = wallY(w, q[1]);
      pos.push(ax, ay, 0, bx, by, 0, bx, by, -o.reveal_m);
      pos.push(ax, ay, 0, bx, by, -o.reveal_m, ax, ay, -o.reveal_m);
    }
    parent.add(new THREE.Mesh(this._geometry(THREE, pos), material));
  }

  // Буфер геометрии из плоского списка треугольников: стенки откоса и толща ската — одно и то же.
  _geometry(THREE, pos) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.computeVertexNormals();
    return geo;
  }

  _openings3d(THREE, parent, w) {
    for (const o of w.openings || []) {
      const grp = new THREE.Group();
      grp.userData.bim = bimOpening(w.side, o);
      parent.add(grp);
      this._reveal(THREE, grp, w, o);
      if (o.cls === "window") this._window(THREE, grp, w, o);
      else this._door(THREE, grp, w, o);
    }
  }

  _window(THREE, parent, w, o) {
    const { frame, depth, inner } = this._recessedFrame(THREE, parent, w, o);
    const glassZ = -o.reveal_m - depth * this.look.glass_setback;
    const shape = this._ccwShape(THREE, inner, w);
    parent.add(this._backingMesh(THREE, shape, glassZ - 0.03));
    parent.add(this._glassMesh(THREE, shape, glassZ));
    this._bars(THREE, parent, w, muntinLines(o.muntin), glassZ,
      this.look.muntin_w_m, this.look.muntin_lift_m, frame);
    if (!o.has_sill) this._outlet(THREE, parent, w, o);
  }

  // Тёмная матовая подложка интерьера за стеклом окна (gf#563): убирает просвечивание пустого
  // дома в «Презентации», оставляя «Технический» режим прежним.
  _backingMesh(THREE, shape, z) {
    const mesh = new THREE.Mesh(new THREE.ShapeGeometry(shape),
      this._material(THREE, { kind: "backing", color: this.look.presentation.glass_backing,
        side: THREE.DoubleSide }));
    mesh.position.z = z;
    mesh.visible = this.pretty;
    mesh.userData.backing = true;
    return mesh;
  }

  // 3D-стекло: MeshPhysicalMaterial с отражением неба (в техническом — Lambert), блик не тонет
  // в текстуре стены — оно стоит в глубине коробки (gf#529, gf#534).
  _glassMesh(THREE, shape, z) {
    const mesh = new THREE.Mesh(new THREE.ShapeGeometry(shape),
      this._material(THREE, { kind: "glass", side: THREE.DoubleSide }));
    mesh.position.z = z;
    mesh.renderOrder = 1;
    mesh.userData.glazing = true;  // не бросает тень: стекло пропускает свет
    return mesh;
  }

  // Координаты в метрах стены, включая отсечение по дуге, приходят из расчёта листа.
  _bars(THREE, parent, w, segments, z, width, lift, material) {
    const at = (x, y) => [wallX(w, x), wallY(w, y), z + lift / 2];
    for (const [ax, ay, bx, by] of segments) {
      this._beam(THREE, parent, at(ax, ay), at(bx, by), width, lift, material);
    }
  }

  // Наружный отлив под окном: без подоконника-выступа листа (его строит Relief) — тонкая полка,
  // на 3–4 см наружу, чтобы вода уходила от стены (gf#534).
  _outlet(THREE, parent, w, o) {
    const pad = this.look.outlet_pad_m, h = this.look.outlet_h_m;
    this._box(THREE, parent, wallX(w, o.x0 - pad), wallX(w, o.x1 + pad),
      wallY(w, o.y0 - h), wallY(w, o.y0), -0.005, this.look.outlet_out_m,
      this._material(THREE, { color: o.frame_color }));
  }

  _door(THREE, parent, w, o) {
    const leaf = this.look.door_leaf_m;
    const { depth, inner } = this._recessedFrame(THREE, parent, w, o);
    const opening = bounds(inner);
    const box = opening.slice();
    if (o.door?.box) {
      const [x, , width] = o.door.box;
      box[0] = Math.max(box[0], x);
      box[2] = Math.min(box[2], x + width);
    }
    const z1 = -o.reveal_m - depth * 0.5;
    const door = this._material(THREE, { color: o.door_color || o.frame_color });
    this._box(THREE, parent, wallX(w, box[0]), wallX(w, box[2]),
      wallY(w, box[1]), wallY(w, box[3]), z1 - leaf, z1, door);
    this._doorRelief(THREE, parent, w, o, box, z1, door);
    this._doorGlass(THREE, parent, w, o, z1);
    this._bars(THREE, parent, w, muntinLines(o.muntin), z1,
      this.look.muntin_w_m, this.look.muntin_lift_m, door);
    this._hardware(THREE, parent, w, box, z1);
    this._threshold(THREE, parent, w, opening, o);
  }

  // Рельеф полотна двери: филёнки или вертикальные рейки по виду дома, полосы секционных ворот.
  _doorRelief(THREE, parent, w, o, box, z, material) {
    if (o.cls === "garage_door") {
      const step = this.look.garage_panel_m;
      for (let y = box[1] + step; y < box[3]; y += step) {
        this._box(THREE, parent, wallX(w, box[0]), wallX(w, box[2]), wallY(w, y - step / 2),
          wallY(w, y + step / 2), z, z + this.look.door_face_m, material);
      }
      return;
    }
    this._bars(THREE, parent, w, o.door?.segments ?? [], z,
      this.look.door_molding_m, this.look.door_face_m, material);
  }

  _doorGlass(THREE, parent, w, o, z) {
    for (const [x, y, width, height] of o.glass || []) {
      const ring = [[x, y], [x + width, y], [x + width, y + height], [x, y + height]];
      parent.add(this._glassMesh(THREE, this._ccwShape(THREE, ring, w), z + 0.002));
    }
  }

  // Ручка-брусок и порог: без них дверь на снимке — плоская панель, а не дверь.
  _hardware(THREE, parent, w, box, z) {
    const r = this.look.handle_r_m, len = this.look.handle_len_m;
    const bar = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, 10),
      this._material(THREE, { color: this.look.hardware }));
    bar.rotation.z = Math.PI / 2;
    bar.position.set(wallX(w, box[2] - this.look.frame_m - len / 2),
      wallY(w, box[1] + this.look.handle_height_m), z + r * 2);
    parent.add(bar);
  }

  _threshold(THREE, parent, w, box, o) {
    this._box(THREE, parent, wallX(w, box[0]), wallX(w, box[2]), wallY(w, box[1]),
      wallY(w, box[1] + this.look.outlet_h_m), -0.005, this.look.outlet_out_m,
      this._material(THREE, { color: this.look.hardware }));
  }

  // Наличники и ставни — объёмом наружу от стены: наличник рамкой по бокам и сверху, ставня
  // створкой с обвязкой и рельефом вида (gf#534).
  _trims3d(THREE, parent, w) {
    for (const t of w.trims || []) {
      const material = this._material(THREE, { id: t.material, color: t.color });
      const bim = bimTrim(w.side, t, this.kinds);
      if (t.cls === "molding") this._casing(THREE, parent, w, t, material, bim);
      else this._shutter(THREE, parent, w, t, material, bim);
    }
  }

  _casing(THREE, parent, w, t, material, bim = null) {
    const grp = new THREE.Group();
    if (bim) grp.userData.bim = bim;
    parent.add(grp);
    const z = t.project_m, wd = t.width_m, top = wd + t.rise_m;
    if (t.outer && t.outer.length >= 3 && t.hole && t.hole.length >= 3) {
      const shape = this._ccwShape(THREE, t.outer, w);
      shape.holes.push(this._cwPath(THREE, t.hole, w));
      const geo = new THREE.ExtrudeGeometry(shape, { depth: z, bevelEnabled: false, curveSegments: 1 });
      grp.add(new THREE.Mesh(geo, material));
      return;
    }
    this._box(THREE, grp, wallX(w, t.x0), wallX(w, t.x0 + wd), wallY(w, t.y0),
      wallY(w, t.y1), 0, z, material);
    this._box(THREE, grp, wallX(w, t.x1 - wd), wallX(w, t.x1), wallY(w, t.y0),
      wallY(w, t.y1), 0, z, material);
    this._box(THREE, grp, wallX(w, t.x0), wallX(w, t.x1), wallY(w, t.y1 - top),
      wallY(w, t.y1), 0, z, material);
  }

  _shutter(THREE, parent, w, t, material, bim = null) {
    const [x0, y0, x1, y1] = [t.x0, t.y0, t.x1, t.y1];
    const z = t.project_m, f = t.face_m;
    const hingeX = wallX(w, t.side === "left" ? x1 : x0);
    const pivot = new THREE.Group();
    pivot.position.x = hingeX;
    pivot.userData.shutterAngle = t.side === "left" ? SHUTTER_SWING
      : t.side === "right" ? -SHUTTER_SWING : 0;
    if (bim) pivot.userData.bim = bim;
    pivot.rotation.y = this.pretty ? pivot.userData.shutterAngle : 0;
    const leaf = new THREE.Group();
    leaf.position.x = -hingeX;
    pivot.add(leaf);
    parent.add(pivot);
    if (t.outer && t.outer.length >= 3) {
      this._shapedShutter(THREE, leaf, w, t, material);
      return;
    }
    this._box(THREE, leaf, wallX(w, x0), wallX(w, x1), wallY(w, y0), wallY(w, y1), 0, z, material);
    this._frameBars(THREE, leaf, w, [x0, y0, x1, y1], z, z + f, f, material);
    if (t.shape === "louver") {
      this._louvers(THREE, leaf, w, [x0 + f, y0 + f, x1 - f, y1 - f], z, f, material, null);
    } else if (t.shape === "board" || t.shape === "batten_z") {
      this._boards(THREE, leaf, w, [x0 + f, y0 + f, x1 - f, y1 - f], z, f, material);
      if (t.shape === "batten_z") this._battens(THREE, leaf, w, [x0, y0, x1, y1], z, f, material);
    } else {
      const ix = (x1 - x0) * this.trim.panel_inset, iy = (y1 - y0) * this.trim.panel_inset;
      this._frameBars(THREE, leaf, w, [x0 + ix, y0 + iy, x1 - ix, y1 - iy], z, z + f, f, material);
    }
  }

  _extrudeBand(THREE, leaf, w, outer, hole, z0, depth, material) {
    const shape = this._ccwShape(THREE, outer, w);
    if (hole) shape.holes.push(this._cwPath(THREE, hole, w));
    const mesh = new THREE.Mesh(
      new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: false, curveSegments: 1 }),
      material,
    );
    mesh.position.z = z0;
    leaf.add(mesh);
  }

  _louvers(THREE, leaf, w, box, z, f, material, clipRing) {
    for (let y = box[1]; y < box[3]; y += this.trim.louver_step_m) {
      const span = clipRing ? this._ringSpanX(clipRing, y + f * 0.6) : [box[0], box[2]];
      if (span && span[1] - span[0] > f) {
        this._box(THREE, leaf, wallX(w, span[0]), wallX(w, span[1]), wallY(w, y),
          wallY(w, y + f * 0.6), z, z + f, material);
      }
    }
  }

  _shapedShutter(THREE, leaf, w, t, material) {
    const z = t.project_m, f = t.face_m;
    const ring = winding(t.outer, false);
    this._extrudeBand(THREE, leaf, w, ring, null, 0, z, material);
    const bw = t.x1 - t.x0, bh = t.y1 - t.y0;
    if (bw <= 4 * f || bh <= 4 * f) return;
    const inner = offsetRing(ring, f);
    if (inner.length < 3) return;
    this._extrudeBand(THREE, leaf, w, ring, inner, z, f, material);
    if (t.shape === "louver") {
      this._louvers(THREE, leaf, w, [t.x0 + f, t.y0 + f, t.x1 - f, t.y1 - f], z, f, material, inner);
    } else if (t.shape === "panel" || !t.shape) {
      const pad = Math.min(bw, bh) * this.trim.panel_inset;
      if (pad > f && bw > 2 * (pad + f) && bh > 2 * (pad + f)) {
        const pOuter = offsetRing(ring, pad), pInner = offsetRing(ring, pad + f);
        if (pOuter.length >= 3 && pInner.length >= 3) {
          this._extrudeBand(THREE, leaf, w, pOuter, pInner, z, f, material);
        }
      }
    }
  }

  _ringSpanX(ring, y) {
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < ring.length; i++) {
      const [ax, ay] = ring[i], [bx, by] = ring[(i + 1) % ring.length];
      if ((ay <= y && by > y) || (by <= y && ay > y)) {
        const x = ax + ((y - ay) / (by - ay)) * (bx - ax);
        if (x < lo) lo = x;
        if (x > hi) hi = x;
      }
    }
    return lo < hi ? [lo, hi] : null;
  }

  _boards(THREE, parent, w, box, z, f, material) {
    for (let x = box[0] + this.trim.board_step_m; x < box[2]; x += this.trim.board_step_m) {
      this._box(THREE, parent, wallX(w, x - f / 2), wallX(w, x + f / 2), wallY(w, box[1]),
        wallY(w, box[3]), z, z + f, material);
    }
  }

  _battens(THREE, parent, w, box, z, f, material) {
    const at = this.trim.batten_at, h = box[3] - box[1];
    for (const y of [box[1] + h * at, box[3] - h * at]) {
      this._box(THREE, parent, wallX(w, box[0] + f), wallX(w, box[2] - f), wallY(w, y - f / 2),
        wallY(w, y + f / 2), z, z + f, material);
    }
    const a = [wallX(w, box[0] + f), wallY(w, box[1] + h * at), z + f / 2];
    const b = [wallX(w, box[2] - f), wallY(w, box[3] - h * at), z + f / 2];
    this._beam(THREE, parent, a, b, f, f, material);
  }

  _frameBars(THREE, parent, w, box, z0, z1, bar, material) {
    const [x0, y0, x1, y1] = box;
    this._box(THREE, parent, wallX(w, x0), wallX(w, x1), wallY(w, y0), wallY(w, y0 + bar), z0, z1, material);
    this._box(THREE, parent, wallX(w, x0), wallX(w, x1), wallY(w, y1 - bar), wallY(w, y1), z0, z1, material);
    this._box(THREE, parent, wallX(w, x0), wallX(w, x0 + bar), wallY(w, y0 + bar),
      wallY(w, y1 - bar), z0, z1, material);
    this._box(THREE, parent, wallX(w, x1 - bar), wallX(w, x1), wallY(w, y0 + bar),
      wallY(w, y1 - bar), z0, z1, material);
  }

  _box(THREE, parent, x0, x1, y0, y1, z0, z1, material) {
    const geo = new THREE.BoxGeometry(x1 - x0, y1 - y0, z1 - z0);
    geo.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    parent.add(new THREE.Mesh(geo, material));
  }

  // Брусок вдоль отрезка: коробка длиной в него, сечением width × depth. Ручки, переплёты и
  // доски кровли — все через него, чтобы не повторять поворот кватернионом в каждом месте.
  _beam(THREE, parent, a, b, width, depth, material, lift = 0) {
    const from = new THREE.Vector3(...a), to = new THREE.Vector3(...b);
    const len = from.distanceTo(to);
    if (len < 1e-6) return null;
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(len, width, depth), material);
    mesh.position.copy(from).add(to).multiplyScalar(0.5);
    mesh.position.y += lift;
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), to.clone().sub(from).normalize());
    parent.add(mesh);
    return mesh;
  }

  // Выступы стены (цоколь, карниз, подоконник, козырёк, крыльцо): форму по классу и виду строит
  // Relief (house3d_relief.js) в осях стены — x от её левого края, y от земли, z наружу.
  _relief(THREE, w, turn) {
    const frame = this._wallFrame(THREE, w, turn);
    for (const r of w.relief) {
      const grp = new THREE.Group();
      grp.userData.bim = bimRelief(w.side, r, this.kinds);
      frame.add(grp);
      const material = this._material(THREE, { id: r.material, color: r.color });
      for (const raw of this.relief.geometries(r, w)) {
        const geo = r.material != null
          ? this._worldUV(THREE, raw, this.tiles.get(r.material)?.size_m ?? [1, 1]) : raw;
        this._wallMesh(THREE, grp, geo, material, w);
      }
    }
    this.scene.add(frame);
  }

  // Стилевой декор стены (gf#542): балки, руст и пилястры — полигоны из /house3d, выдавленные
  // наружу на depth. Многоугольник уже обрезан по проёмам (render/decor.py), поэтому окно не
  // перекрывается.
  _decor(THREE, w, turn) {
    if (!w.decor?.length) return;
    const frame = this._wallFrame(THREE, w, turn);
    const material = this._material(THREE, { color: w.decor[0].color });
    for (const d of w.decor) {
      const shape = new THREE.Shape(d.points.map(([x, y]) => new THREE.Vector2(x, y)));
      const geo = new THREE.ExtrudeGeometry(shape, { depth: d.depth, bevelEnabled: false });
      const mesh = this._wallMesh(THREE, frame, geo, material, w);
      mesh.userData.bim = bimWallDecor(w.side, w.decor_kind, d);
    }
    this.scene.add(frame);
  }

  // Группа в осях стены: центр стены по x/z и поворот по нормали, начало y — земля.
  _wallFrame(THREE, w, turn) {
    const frame = new THREE.Group();
    const [[lx, ly], [rx, ry]] = [w.left, w.right];
    frame.position.set((lx + rx) / 2, 0, -(ly + ry) / 2);
    frame.rotation.y = turn;
    return frame;
  }

  // Меш куска в осях стены: x от левого края, y от земли; сдвиг к центру и обводка.
  _wallMesh(THREE, frame, geo, material, w) {
    geo.translate(-w.length_m / 2, 0, 0);
    const mesh = new THREE.Mesh(geo, material);
    frame.add(mesh, this._edges(THREE, geo));
    return mesh;
  }

  // UV выступа в метрах стены, делённых на ячейку рисунка: шов выступа идёт тем же шагом, что на
  // стене. Индексы разворачиваем: у граней коробки одни вершины на разные плоскости.
  _worldUV(THREE, geo, [tileW, tileH]) {
    const out = geo.index ? geo.toNonIndexed() : geo;
    const uv = worldUV(out.attributes.position.array);
    out.setAttribute("uv", new THREE.BufferAttribute(uv.map((x, i) => x / (i % 2 ? tileH : tileW)), 2));
    return out;
  }

  // Переключить вид: технический (как раньше) или презентация. Материалы другие — пересобираем,
  // свет и фон — по режиму. Зовётся из переключателя в шапке.
  setMode(mode) {
    if (mode === this.mode || !(mode in MODE)) return;
    this.mode = mode;
    if (!this.renderer) return;
    this._rematerial(threeModule);
    this._style();
    this._syncPresentation();
    this.fit();  // участок шире дома: при смене вида вписываем заново
  }

  // Освещение презентации: день или закат. Технический режим атмосферы не имеет.
  setAtmosphere(name) {
    if (!(name in ATMOSPHERE) || name === this.atmosphere) return;
    this.atmosphere = name;
    if (this.renderer && this.pretty) this._style();
    this.render();
  }

  // Окружение (биом) 3D-презентации (gf#560): «Авто» — по стилю дома, иначе запись из настроек.
  // Сцена перестраивается без сброса камеры и без перезагрузки дома.
  setEnvironment(value) {
    if (value === this.envPick || (value !== "auto" && !this.look.environments?.[value])) return;
    this.envPick = value;
    if (!this.renderer || !this.data) return;
    this.prescene?.dispose();
    this.prescene = buildPrescene(threeModule, { look: this.look, data: this.data,
      center: this.center, radius: this.radius, environment: this._environment(this.data) });
    this.prescene.group.visible = this.pretty;
    this.scene.add(this.prescene.group);
    this._style();
    this.render();
  }

  // Среда, которую строит сцена: ручной выбор, иначе биом стиля из ответа дома.
  _environment(data = this.data) {
    const environments = this.look.environments ?? {};
    const pick = this.envPick !== "auto" && environments[this.envPick] ? this.envPick : null;
    const id = pick ?? data?.environment ?? this.look.environment_default;
    return { id, ...(environments[id] ?? environments[this.look.environment_default] ?? {}) };
  }

  // Переключатель «Среда» для шапки вкладки: список сред и «Авто» — из настроек, не из JS.
  environmentControl() {
    const box = document.createElement("label");
    box.className = "env-pick";
    const title = document.createElement("span");
    title.textContent = this.look.environment_label;
    const select = document.createElement("select");
    select.className = "select env-select";
    select.setAttribute("aria-label", this.look.environment_label);
    for (const [value, text] of [["auto", this.look.environment_auto],
      ...Object.entries(this.look.environments ?? {}).map(([id, env]) => [id, env.title])]) {
      const item = document.createElement("option");
      item.value = value;
      item.textContent = text;
      select.append(item);
    }
    select.value = this.envPick;
    select.addEventListener("change", () => this.setEnvironment(select.value));
    box.append(title, select);
    this.envBox = box;
    this.envSelect = select;
    this._syncPresentation();
    return box;
  }

  // Переключатели шапки видны только в «Презентации»; технический и BIM — без окружения.
  _syncPresentation() {
    if (this.lightBox) this.lightBox.hidden = !this.pretty;
    if (this.envBox) this.envBox.hidden = !this.pretty;
  }

  // Переключатели шапки 3D-вида: технический/презентация, день/закат и снимки для доклада.
  // Строятся здесь, а не в app.js: разметка 3D живёт рядом с его сценой.
  controls() {
    const box = document.createElement("div");
    box.className = "segmented";
    box.setAttribute("role", "radiogroup");
    box.setAttribute("aria-label", "Вид 3D");
    for (const [value, title] of [["technical", "Технический"], ["presentation", "Презентация"]]) {
      box.append(option("house3d-mode", value, title, value === this.mode, () => {
        this.setMode(value);
      }));
    }
    const light = document.createElement("div");
    light.className = "segmented";
    light.setAttribute("role", "radiogroup");
    light.setAttribute("aria-label", "Освещение");
    for (const [value, title] of [["day", "День"], ["sunset", "Закат"]]) {
      light.append(option("house3d-light", value, title, value === this.atmosphere,
        () => this.setAtmosphere(value)));
    }
    this.lightBox = light;
    this._syncPresentation();
    const snap = document.createElement("button");
    snap.type = "button";
    snap.className = "btn";
    snap.textContent = "4 ракурса PNG";
    snap.title = "Снимки дома для доклада: четыре ракурса ¾, 1600×1000";
    snap.addEventListener("click", () => this._snapshots(snap));
    return [box, light, snap];
  }

  // Четыре снимка ¾ вокруг дома — для доклада: главный фасад (сторона входа), правый, задний,
  // левый. Камера рендерит кадр, canvas отдаёт PNG; после — холст и камера как были.
  async _snapshots(button) {
    if (!this.renderer || !this.data) return;
    const pres = this.look.presentation, el = this.renderer.domElement;
    const ratio = this.renderer.getPixelRatio(), aspect = this.camera.aspect;
    const wall = this.data.walls.find((w) => w.relief.some((r) => r.cls === "porch"))
      ?? this.data.walls[0];
    const [nx, ny] = wall.normal;
    const facing = Math.atan2(nx, -ny);  // азимут камеры, смотрящей на эту сторону снаружи
    const saved = { ...this.view };
    button.disabled = true;
    this.renderer.setPixelRatio(1);
    this.renderer.setSize(pres.snap_width, pres.snap_height, false);
    this.camera.aspect = pres.snap_width / pres.snap_height;
    this.camera.updateProjectionMatrix();
    for (let i = 0; i < SNAP_NAMES.length; i++) {
      this.view = { azimuth: facing + Math.PI / 4 + (i * Math.PI) / 2,
        elevation: 0.32, distance: this.radius * pres.snap_distance };
      this.render();
      const link = document.createElement("a");
      link.download = `house-3d-${i + 1}-${SNAP_NAMES[i]}.png`;
      link.href = el.toDataURL("image/png");
      link.click();
      await new Promise((done) => setTimeout(done, 300));  // браузер не любит очередь загрузок
    }
    this.view = saved;
    this.renderer.setPixelRatio(ratio);
    if (this.container.clientWidth && this.container.clientHeight) {
      this.renderer.setSize(this.container.clientWidth, this.container.clientHeight, false);
    }
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
    button.disabled = false;
    this.render();
  }

  // Фон, туман, свет и тени по режиму, атмосфере и среде. В техническом — ровно прежняя сцена.
  _style() {
    const THREE = threeModule, pres = this.look.presentation, pretty = this.pretty;
    const sunset = this.atmosphere === ATMOSPHERE.sunset;
    const env = this._environment();
    this.renderer.shadowMap.enabled = pretty;
    this.renderer.toneMapping = pretty ? THREE.ACESFilmicToneMapping : THREE.NoToneMapping;
    this.renderer.toneMappingExposure = pretty ? pres.exposure : 1;
    this.scene.background = pretty ? this._sky(THREE, sunset, env) : new THREE.Color(this.look.background);
    // Туман: поле уходит к горизонту и тает в цвете неба — видимого края у газона нет.
    this.scene.fog = pretty ? new THREE.FogExp2(
      sunset ? env.fog_sunset ?? pres.fog_sunset : env.fog ?? pres.fog_day,
      pres.fog_density) : null;
    this.tech.visible = !pretty;
    this.sunGroup.visible = pretty;
    if (this.ground) this.ground.visible = !pretty;  // газон презентации закрывает круг
    if (this.prescene) this.prescene.group.visible = pretty;
    this._sun(sunset, env);
    const map = pretty ? this._env(THREE, sunset, env) : null;
    this.scene.traverse((o) => {
      if (o.userData.shutterAngle) o.rotation.y = pretty ? o.userData.shutterAngle : 0;
      if (o.userData.prettyOnly || o.userData.backing) o.visible = pretty;
      if (!o.isMesh) return;
      const noShadow = o.userData.glazing === true || o.userData.backing === true;
      o.castShadow = o.receiveShadow = pretty && !noShadow;
      if (o.material?.userData?.gf?.kind === "glass") this._reflect(o.material, map);
    });
  }

  // Солнце и подсветка неба: положение — по азимуту и высоте из настроек, тени — по размеру дома;
  // цвет — из среды (небо биома), интенсивность — из режима презентации.
  _sun(sunset, env) {
    const pres = this.look.presentation, c = this.center;
    const elevation = sunset ? pres.sun_sunset_elevation : pres.sun_day_elevation;
    const azimuth = sunset ? pres.sun_sunset_azimuth : pres.sun_day_azimuth;
    const reach = Math.max(this.radius * 4, 30);
    this.sun.position.set(c.x + reach * Math.cos(elevation) * Math.sin(azimuth),
      c.y + reach * Math.sin(elevation), c.z + reach * Math.cos(elevation) * Math.cos(azimuth));
    this.sun.target.position.copy(c);
    this.sun.target.updateMatrixWorld();
    this.sun.color.set(sunset ? env.sun_sunset ?? pres.sun_sunset : env.sun ?? pres.sun_day);
    this.sun.intensity = sunset ? pres.sun_sunset_intensity : pres.sun_day_intensity;
    this.hemi.color.set(sunset ? pres.hemi_sunset_sky : env.sky_top ?? pres.hemi_day_sky);
    this.hemi.groundColor.set(sunset ? pres.hemi_sunset_ground : env.hill ?? pres.hemi_day_ground);
    this.hemi.intensity = sunset ? pres.hemi_sunset_intensity : pres.hemi_day_intensity;
    const shadow = this.sun.shadow, half = this.radius * 2.2;
    shadow.mapSize.set(pres.shadow_map_px, pres.shadow_map_px);
    shadow.bias = pres.shadow_bias;
    shadow.normalBias = pres.shadow_normal_bias;
    shadow.camera.left = shadow.camera.bottom = -half;
    shadow.camera.right = shadow.camera.top = half;
    shadow.camera.near = 0.5;
    shadow.camera.far = reach * 2.5;
    shadow.camera.updateProjectionMatrix();
  }

  // Небо презентации — canvas-градиент, один на среду и атмосферу.
  _sky(THREE, sunset, env) {
    const key = `${env.id}/${sunset ? ATMOSPHERE.sunset : ATMOSPHERE.day}`;
    if (!this.skies.has(key)) {
      const pres = this.look.presentation;
      this.skies.set(key, skyTexture(THREE,
        sunset ? env.sunset_top ?? pres.sky_sunset_top : env.sky_top ?? pres.sky_day_top,
        sunset ? env.sunset_bottom ?? pres.sky_sunset_bottom : env.sky_bottom ?? pres.sky_day_bottom));
    }
    return this.skies.get(key);
  }

  // Карта отражений неба для стёкол (gf#529): шесть граней неба в кубическую текстуру, одна на
  // среду и атмосферу. Только стёкла получают её в envMap, стены и земля остаются матовыми.
  _env(THREE, sunset, env) {
    const key = `${env.id}/${sunset ? ATMOSPHERE.sunset : ATMOSPHERE.day}`;
    if (!this.envMaps.has(key)) {
      const pres = this.look.presentation;
      const top = sunset ? env.sunset_top ?? pres.sky_sunset_top : env.sky_top ?? pres.sky_day_top;
      const bottom = sunset ? env.sunset_bottom ?? pres.sky_sunset_bottom
        : env.sky_bottom ?? pres.sky_day_bottom;
      const faces = [];
      for (let i = 0; i < 6; i++) {  // +x, −x, +y (небо), −y (земля), +z, −z
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = 64;
        const ctx = canvas.getContext("2d");
        if (i === 2 || i === 3) {
          ctx.fillStyle = i === 2 ? top : bottom;
          ctx.fillRect(0, 0, 64, 64);
        } else {
          const grad = ctx.createLinearGradient(0, 0, 0, 64);
          grad.addColorStop(0, top);
          grad.addColorStop(0.58, bottom);
          grad.addColorStop(1, bottom);
          ctx.fillStyle = grad;
          ctx.fillRect(0, 0, 64, 64);
          ctx.fillStyle = "rgba(255,255,255,0.28)";
          ctx.fillRect(6, 14, 24, 5);
          ctx.fillRect(34, 22, 22, 4);
        }
        faces.push(canvas);
      }
      const texture = new THREE.CubeTexture(faces);
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.needsUpdate = true;
      this.envMaps.set(key, texture);
    }
    return this.envMaps.get(key);
  }

  // Карты отражений неба — на прежний WebGL-контекст: отдать при пересборке сцены и уборке.
  _dropEnvironments() {
    for (const env of this.envMaps.values()) env.dispose();
    this.envMaps.clear();
  }

  // Материал стекла получает отражение неба; смена — заново собрать шейдер.
  _reflect(material, env) {
    if (material.envMap === env) return;
    material.envMap = env;
    material.needsUpdate = true;
  }

  _bind() {
    const el = this.renderer.domElement;
    const minCamY = 0.4;
    const clampFloor = () => {
      const camY = this.center.y + this.view.distance * Math.sin(this.view.elevation);
      if (camY < minCamY) this.center.y += minCamY - camY;
    };
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.style.touchAction = "none";
    el.addEventListener("pointerdown", (e) => {
      if (!e.isPrimary || (e.button !== 0 && e.button !== 2)) return;
      const pan = e.button === 2;
      let x = e.clientX, y = e.clientY, dragged = false;
      el.setPointerCapture(e.pointerId);
      const move = (ev) => {
        if (ev.pointerId !== e.pointerId) return;
        const dx = ev.clientX - x, dy = ev.clientY - y;
        if (!dragged && Math.hypot(dx, dy) < 4) return;
        dragged = true;
        x = ev.clientX;
        y = ev.clientY;
        if (pan) {
          const s = this.view.distance * 0.0014;
          const a = this.view.azimuth;
          this.center.x -= dx * s * Math.cos(a);
          this.center.y += dy * s;
          this.center.z += dx * s * Math.sin(a);
        } else {
          // Глаз остаётся на месте, поворачивается только направление взгляда.
          turnView(this.view, dx, dy);
          const dir = flightDelta(this.view, 1, 0, 0, this.view.distance);
          const eye = this.camera.position;
          this.center.set(eye.x + dir.x, eye.y + dir.y, eye.z + dir.z);
        }
        clampFloor();
        this.render();
      };
      const finish = (ev) => {
        if (ev.pointerId !== e.pointerId) return;
        el.removeEventListener("pointermove", move);
        el.removeEventListener("pointerup", finish);
        el.removeEventListener("lostpointercapture", finish);
        if (ev.type === "pointerup" && !pan && !dragged) this._pick(ev);
      };
      el.addEventListener("pointermove", move);
      el.addEventListener("pointerup", finish);
      el.addEventListener("lostpointercapture", finish);
    });
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      const d = this.view.distance * Math.exp(e.deltaY * 0.0015);
      this.view.distance = Math.min(this.radius * 12, Math.max(0.8, d));
      clampFloor();
      this.render();
    }, { passive: false });
    el.addEventListener("dblclick", () => this.fit());
    const FLY_CODES = new Set([
      "KeyW", "KeyS", "KeyA", "KeyD", "KeyQ", "KeyE",
      "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
      "Space", "ControlLeft", "ControlRight", "ShiftLeft", "ShiftRight",
    ]);
    this._unbindKeys();
    this._keys = new Set();
    let last = 0;
    const tick = (now) => {
      if (!this._keys.size) { this._flyRaf = 0; return; }
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
      last = now;
      const boost = this._keys.has("ShiftLeft") || this._keys.has("ShiftRight") ? 2.5 : 1;
      const step = 8.0 * boost * dt;
      const fwd = (this._keys.has("KeyW") || this._keys.has("ArrowUp") ? 1 : 0)
        - (this._keys.has("KeyS") || this._keys.has("ArrowDown") ? 1 : 0);
      const right = (this._keys.has("KeyD") || this._keys.has("ArrowRight") ? 1 : 0)
        - (this._keys.has("KeyA") || this._keys.has("ArrowLeft") ? 1 : 0);
      const up = (this._keys.has("KeyE") || this._keys.has("Space") ? 1 : 0)
        - (this._keys.has("KeyQ") || this._keys.has("ControlLeft") || this._keys.has("ControlRight") ? 1 : 0);
      if (fwd || right || up) {
        this.center.add(flightDelta(this.view, fwd, right, up, step));
        clampFloor();
        this.render();
      }
      this._flyRaf = requestAnimationFrame(tick);
    };
    const typing = (t) => t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA"
      || t.tagName === "SELECT" || t.isContentEditable);
    this._onKeyDown = (e) => {
      if (typing(e.target) || !this.container.offsetParent) return;
      if (e.code === "KeyF") { this.fit(); return; }
      if (!FLY_CODES.has(e.code)) return;
      e.preventDefault();
      this._keys.add(e.code);
      if (!this._flyRaf) { last = 0; this._flyRaf = requestAnimationFrame(tick); }
    };
    this._onKeyUp = (e) => { this._keys.delete(e.code); };
    this._onBlur = () => { this._keys.clear(); };
    window.addEventListener("keydown", this._onKeyDown);
    window.addEventListener("keyup", this._onKeyUp);
    window.addEventListener("blur", this._onBlur);
    this.observer = new ResizeObserver(() => this._resize());
    this.observer.observe(this.container);
  }

  // Интерактивный выбор BIM-элементов прямо в 3D-презентации (gf#589).
  setSelectHandler(fn) {
    this.onSelect = fn;
  }

  clearSelection() {
    if (this._selBox) {
      this.scene?.remove(this._selBox);
      this._selBox.dispose?.();
      this._selBox = null;
      this.render();
    }
  }

  _pick(ev) {
    if (!this.onSelect || !threeModule || !this.scene || !this.camera) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ptr = new threeModule.Vector2(
      ((ev.clientX - rect.left) / rect.width) * 2 - 1,
      -((ev.clientY - rect.top) / rect.height) * 2 + 1,
    );
    const ray = new threeModule.Raycaster();
    ray.setFromCamera(ptr, this.camera);
    const found = pickBim(ray.intersectObjects(this.scene.children, true));
    this.clearSelection();
    if (found) {
      this._selBox = new threeModule.BoxHelper(found, 0xa16207);
      this.scene.add(this._selBox);
      this.render();
      this.onSelect(found.userData.bim);
    } else {
      this.onSelect(null);
    }
  }

  // После правки дома show создаёт новый canvas и повторно привязывает управление.
  _unbindKeys() {
    if (this._flyRaf) cancelAnimationFrame(this._flyRaf);
    this._flyRaf = 0;
    this._keys?.clear();
    if (this._onKeyDown) window.removeEventListener("keydown", this._onKeyDown);
    if (this._onKeyUp) window.removeEventListener("keyup", this._onKeyUp);
    if (this._onBlur) window.removeEventListener("blur", this._onBlur);
    this.observer?.disconnect();
  }

  dispose() {
    this._unbindKeys();
    this.prescene?.dispose();
    this._dropEnvironments();
    this.renderer?.dispose();
    this.renderer?.forceContextLoss();
  }

  _resize() {
    const { clientWidth: w, clientHeight: h } = this.container;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.render();
  }
}

// Переключатель-радио в `.segmented`: подпись, значение и обработчик смены.
function option(name, value, title, checked, onChange) {
  const label = document.createElement("label");
  label.title = title;
  const input = document.createElement("input");
  input.type = "radio";
  input.name = name;
  input.value = value;
  input.checked = checked;
  input.addEventListener("change", onChange);
  const text = document.createElement("span");
  text.textContent = title;
  label.append(input, text);
  return label;
}

// Веер треугольников выпуклого многоугольника: вершина 0 и пары соседних.
function fan(points) {
  const out = [];
  for (let i = 1; i + 1 < points.length; i++) out.push(points[0], points[i], points[i + 1]);
  return out;
}

// Оси стены: x от левого края, y от земли — сцена держит стену в её центре.
const wallX = (w, x) => x - w.length_m / 2;
const wallY = (w, y) => y - w.height_m / 2;

// Обход контура по/против часовой: грань стены и дыры проёмов обязаны смотреть в одну сторону,
// иначе вырез вывернут и стена исчезает снаружи.
function winding(points, clockwise) {
  const area = points.reduce((sum, [x, y], i) => {
    const [nx, ny] = points[(i + 1) % points.length];
    return sum + (x * ny - nx * y);
  }, 0);
  return (area > 0) === clockwise ? [...points].reverse() : points;
}

// Прямоугольник контура x0, y0, x1, y1 — рамка окна, полотно двери, створка.
function bounds(points) {
  const xs = points.map(([x]) => x), ys = points.map(([, y]) => y);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

// Ключ ребра грани кровли без направления: общие рёбра двух скатов склеиваются, крайние — нет.
function edgeKey(a, b) {
  const key = (p) => p.map((v) => Math.round(v * 1e4)).join(",");
  return [key(a), key(b)].sort().join("|");
}

// SVG → canvas width × height пикселей. Размер в пикселях пишем в сам SVG: без width/height у него нет
// своего размера, Chromium растягивает его по viewBox, а WebKit (iPhone) берёт viewBox в метрах
// как пиксели (9×3 вместо 780×300), рисует поменьше, и поля текстуры остаются прозрачными —
// стены чёрные (gf#277).
async function rasterize(svg, width, height) {
  const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
  root.setAttribute("width", width);
  root.setAttribute("height", height);
  const img = new Image();
  img.src = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(root)],
    { type: "image/svg+xml" }));
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  canvas.getContext("2d").drawImage(img, 0, 0, width, height);
  URL.revokeObjectURL(img.src);
  return canvas;
}
