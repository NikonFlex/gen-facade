// Дом объёмом: стены по контуру плана, фасад стороны — текстурой, крыша — плоская плита.
// Данные — /api/runs/<id>/house3d (render/house3d.py): метры плана, y вверх. В сцене three.js
// ось y — вверх, поэтому точка плана (x, y) стоит в (x, высота, −y).
// three.js грузится по адресу из config/viewer.toml только при открытии вкладки.

import { refusedFrom } from "/static/refusal.js";
import { Relief } from "/static/house3d_relief.js";
import { buildPrescene, bumpTexture, skyTexture } from "/static/house3d_scene.js";
import { faceUV, pixels, surfaceOf, wallScale, worldUV } from "/static/house3d_texture.js";

let threeModule = null;

// Два вида 3D (gf#396): технический — как раньше, дешёвый и без теней; презентация — солнце,
// тени, небо и участок для доклада. Переключатель в шапке вкладки, технический по умолчанию.
const MODE = { technical: "technical", presentation: "presentation" };
const ATMOSPHERE = { day: "day", sunset: "sunset" };
const SNAP_NAMES = ["front", "right", "back", "left"];

export class HouseStage {
  // look — [house3d] из config/viewer.toml (через /api/options).
  constructor(container, look) {
    this.container = container;
    this.look = look;
    this.mode = MODE.technical;
    this.atmosphere = ATMOSPHERE.day;
    this.view = { azimuth: -0.6, elevation: 0.52, distance: 1 };
    this.glassMaterial = null;  // общий материал 3D-стёкол окон: одни и те же окна — один вызов
    this.envMaps = new Map();   // атмосфера → карта отражений неба для стёкол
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
    this.view = { ...this.view, distance: this.radius * (this.pretty ? 5 : 3.4) };
    this.render();
  }

  render() {
    const { azimuth: a, elevation: e, distance: d } = this.view;
    const c = this.center;
    this.camera.position.set(c.x + d * Math.cos(e) * Math.sin(a), c.y + d * Math.sin(e),
      c.z + d * Math.cos(e) * Math.cos(a));
    this.camera.lookAt(c);
    this.renderer.render(this.scene, this.camera);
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
    this.radius = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs), data.eaves_m) / 2;
    this.relief = new Relief(THREE, this.look, data.trim);
    this.materials = new Map();  // цвет или id материала → материал: выступов десятки, видов — единицы
    this.tiles = new Map();  // id материала → { texture, size_m } ячейки рисунка
    this.kinds = new Map(Object.entries(data.kinds ?? {}));  // id материала → вид библиотеки
    this.skies = new Map();  // атмосфера → текстура неба
    this.prescene = buildPrescene(THREE, { look: this.look, data, center: this.center, radius: this.radius });
    this.prescene.group.visible = this.pretty;
    this.scene.add(this.prescene.group);
    // 3D-стёкла окон (gf#529): плоские меши поверх стен — бликуют только в презентации.
    this.glazing = new THREE.Group();
    this.glazing.visible = this.pretty;
    this.scene.add(this.glazing);
  }

  // Шаг текстур стен — желаемый px_per_m, но чтобы стена влезла в MAX_TEXTURE_SIZE видеокарты и
  // не больше texture_max_px, а все стены вместе — в бюджет памяти (gf#353).
  _wallScale(walls) {
    const gl = this.renderer.getContext();
    const maxSide = Math.min(this.look.texture_max_px, gl.getParameter(gl.MAX_TEXTURE_SIZE));
    return wallScale(walls.map((w) => [w.length_m, w.height_m]), this.look.px_per_m, maxSide,
      this.look.texture_budget_mpx * 1e6);
  }

  // Ячейки рисунков материалов (swatches дома) → повторяющиеся текстуры: кровлю и выступы
  // выкладывают ими тем же шагом, что на листе. Ячейка мала, поэтому шаг — желаемый px_per_m.
  async _tiles(THREE, swatches) {
    await Promise.all(Object.entries(swatches).map(async ([id, s]) => {
      const canvas = await rasterize(s.svg, pixels(s.width_m, this.look.px_per_m),
        pixels(s.height_m, this.look.px_per_m));
      const texture = new THREE.CanvasTexture(canvas);
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
      texture.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
      this.tiles.set(id, { texture, size_m: [s.width_m, s.height_m] });
    }));
  }

  // Материал кровли, выступа или стены: рисунок материала палитры, если он есть у дома, иначе
  // цвет. Режим решает, чем красить: технический — Lambert, как раньше; презентация — Standard с
  // шероховатостью, рельефом и собственным стеклом (gf#396). spec — { id, color, side, kind, map,
  // span }: id — материал палитры (рисунок берётся из tiles), map — своя текстура (стена), span —
  // её размер в метрах (рельеф идёт тем же шагом, что рисунок).
  _material(THREE, spec) {
    const tile = spec.id != null ? this.tiles.get(spec.id) : null;
    const map = spec.map ?? tile?.texture ?? null;
    const kind = spec.kind ?? (spec.id != null ? this.kinds.get(spec.id) : null);
    const key = [spec.id, spec.color, spec.side, kind, map?.uuid, spec.span].join("|");
    if (this.materials.has(key)) return this.materials.get(key);
    const shared = { ...(spec.side && { side: spec.side }), ...(spec.span && { alphaTest: 0.5 }) };
    let material;
    if (!this.pretty) {
      material = new THREE.MeshLambertMaterial({ ...(map ? { map } : { color: spec.color }), ...shared });
    } else if (kind === "glass") {
      material = new THREE.MeshPhysicalMaterial({ color: this.look.presentation.glass, roughness: 0.08,
        metalness: 0.1, clearcoat: 0.9, clearcoatRoughness: 0.05, ...shared });
    } else {
      const surface = surfaceOf(kind);
      const bump = bumpTexture(THREE, surface.grain).clone();
      bump.needsUpdate = true;
      const [w, h] = spec.span ?? tile?.size_m ?? [1, 1];
      bump.repeat.set(w / surface.tile_m, h / surface.tile_m);
      material = new THREE.MeshStandardMaterial({ ...(map ? { map } : { color: spec.color }),
        roughness: surface.roughness, metalness: surface.metalness, bumpMap: bump,
        bumpScale: surface.bump * 0.02, ...shared });
    }
    material.userData.gf = { ...spec, kind };
    this.materials.set(key, material);
    return material;
  }

  // Сменить материалы у всех мешей, построенных через _material: кэш другой, а он ещё держит
  // текстуры вида. Переключение режима — редкое действие, пересборка материалов дешева.
  _rematerial(THREE) {
    for (const m of this.materials.values()) {
      m.bumpMap?.dispose();
      m.dispose();
    }
    this.materials.clear();
    this.scene.traverse((o) => {
      if (o.isMesh && o.material?.userData?.gf) o.material = this._material(THREE, o.material.userData.gf);
    });
  }

  _roof(THREE, data) {
    if (data.roof.faces.length) return this._slopes(THREE, data.roof);
    // Дом из частей разной высоты (gf#322): плита над каждой частью на её карнизе.
    const slabs = data.roof.slabs || [{ shape: data.roof.flat, height_m: data.eaves_m }];
    for (const { shape, height_m } of slabs) this._slab(THREE, shape, height_m, data.roof);
  }

  // Дымовая труба, желоб и водосточные трубы (gf#454): план (x, y) и высота → сцена (x, высота, −y).
  _items(THREE, items) {
    const at = ([x, y], h) => new THREE.Vector3(x, h, -y);
    const add = (geo, color, position) => {
      const mesh = new THREE.Mesh(geo, this._material(THREE, { color }));
      mesh.position.copy(position);
      mesh.add(this._edges(THREE, geo));  // рёбра — дочерние: повторяют поворот
      this.scene.add(mesh);
      return mesh;
    };
    for (const c of items.chimneys) this._prism(THREE, c);
    for (const g of items.gutters) {
      const [a, b] = [at(g.a, g.z - g.size / 2), at(g.b, g.z - g.size / 2)];
      const geo = new THREE.BoxGeometry(a.distanceTo(b), g.size, g.size);
      const mesh = add(geo, g.color, a.clone().add(b).multiplyScalar(0.5));
      mesh.rotation.y = Math.atan2(g.b[1] - g.a[1], g.b[0] - g.a[0]);
    }
    for (const p of items.pipes) {
      const r = p.diameter / 2;
      add(new THREE.CylinderGeometry(r, r, p.z_top, 12), p.color, at(p.center, p.z_top / 2));
      const [from, to] = [at(p.center, p.z_top), at(p.elbow, p.z_top)];
      if (from.distanceTo(to) < 1e-6) continue;
      const elbow = add(new THREE.CylinderGeometry(r, r, from.distanceTo(to), 12), p.color,
        from.clone().add(to).multiplyScalar(0.5));
      elbow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.clone().sub(from).normalize());
    }
  }

  // Призма по четырём углам в плане от z0 до z1 (труба, настил под навесом).
  _prism(THREE, c) {
    const shape = new THREE.Shape(c.footprint.map(([x, y]) => new THREE.Vector2(x, y)));
    const geo = new THREE.ExtrudeGeometry(shape, { depth: c.z1 - c.z0, bevelEnabled: false });
    geo.rotateX(-Math.PI / 2);
    const mesh = new THREE.Mesh(geo, this._material(THREE, { color: c.color }));
    mesh.position.set(0, c.z0, 0);
    mesh.add(this._edges(THREE, geo));
    this.scene.add(mesh);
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
      mesh.add(this._edges(THREE, geo));
      this.scene.add(mesh);
    }
    const faces = items.awning_faces || [];
    if (faces.length) {  // те же грани и рисунок, что у скатов дома (`_slopes`): без шва на стыке
      this._slopes(THREE, { ...roof, faces, above: [], windows: [], skylight_frames: [], skylights: [] });
    }
    const gables = items.awning_gables || [];
    if (gables.length) {  // фронтон навеса — стена дома, тем же рисунком, что стена над карнизом
      this._slopes(THREE, { ...roof, faces: [], above: gables, windows: [],
        skylight_frames: [], skylights: [] });
    }
    for (const d of items.decks || []) this._prism(THREE, d);  // настил под навесом
    for (const p of items.posts || []) {
      const geo = new THREE.BoxGeometry(p.size, p.z1, p.size);
      const mesh = new THREE.Mesh(geo, this._material(THREE, { color: p.color }));
      mesh.position.copy(at(p.center, p.z1 / 2));
      mesh.rotation.y = Math.atan2(p.u[1], p.u[0]);
      mesh.add(this._edges(THREE, geo));
      this.scene.add(mesh);
    }
  }

  _slab(THREE, outline, height, roof) {
    const shape = new THREE.Shape(outline.map(([x, y]) => new THREE.Vector2(x, y)));
    const geo = new THREE.ExtrudeGeometry(shape, { depth: roof.thickness_m, bevelEnabled: false });
    geo.rotateX(-Math.PI / 2);  // (x, y) плана → (x, −z); выдавливание — вверх
    const slab = new THREE.Mesh(geo, this._material(THREE, {
      id: roof.material, color: roof.color || this.look.roof }));
    slab.position.y = height;
    this.scene.add(slab, this._edges(THREE, geo, slab.position));
  }

  // Скаты и стены над карнизом (gf#320): многоугольники (x, y плана, высота) → треугольники
  // (стены над карнизом выпуклые — веер, скаты — по плану); (x, y, h) плана → (x, h, −y) сцены, как у стен.
  _slopes(THREE, roof) {
    const parts = [[roof.faces, roof.material, roof.color || this.look.roof],
      [roof.above, roof.wall_material, roof.wall || this.look.roof],
      // окна во фронтоне (gf#321): стекло чуть перед гладким многоугольником фронтона
      [roof.windows || [], null, roof.glass, "glass"],
      // мансардные окна (gf#456): рама и стекло на верху кровли, высоты уже с толщиной кровли
      [roof.skylight_frames || [], null, this.look.edges],
      [roof.skylights || [], null, roof.glass, "glass"]];
    for (const [shapes, id, color, kind] of parts) {
      const material = this._material(THREE, { id, color, side: THREE.DoubleSide, kind });
      for (const shape of shapes) {
        const lift = shapes === roof.faces ? roof.thickness_m : 0;  // грань ската — низ плиты (gf#447)
        const points = shape.map(([x, y, h]) => new THREE.Vector3(x, h + lift, -y));
        let tris = fan(points.map((_, i) => i));
        if (shapes === roof.faces) {
          // скат плоский, но после обрыва на стене соседней части не обязательно выпуклый: по плану
          const flat = shape.map(([x, y]) => new THREE.Vector2(x, y));
          tris = THREE.ShapeUtils.triangulateShape(flat, []).flat();
        }
        const geo = new THREE.BufferGeometry().setFromPoints(tris.map((i) => points[i]));
        geo.computeVertexNormals();
        if (this.tiles.has(id)) this._faceUV(THREE, geo, points, tris, this.tiles.get(id).size_m);
        this.scene.add(new THREE.Mesh(geo, material), this._edges(THREE, geo));
        // Низ свеса и торцы кровли — сплошным цветом без UV-рисунка (gf#447, gf#399)
        if (lift) this._slopeBody(THREE, points, tris, lift,
          this._material(THREE, { color, side: THREE.DoubleSide }));
      }
    }
  }

  // Толща ската (gf#447): points — верх плиты (грань, поднятая на t), низ — грань, торцы —
  // вертикальные четырёхугольники по всем рёбрам: внутренние спрятаны под соседними скатами.
  _slopeBody(THREE, points, tris, t, material) {
    const down = new THREE.Vector3(0, -t, 0);
    const low = points.map((p) => p.clone().add(down));
    const pos = [];
    const add = (...ps) => ps.forEach((p) => pos.push(p.x, p.y, p.z));
    tris.forEach((i) => add(low[i]));
    points.forEach((a, i) => {
      const j = (i + 1) % points.length;
      add(low[i], low[j], points[j], low[i], points[j], points[i]);
    });
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.computeVertexNormals();
    this.scene.add(new THREE.Mesh(geo, material), this._edges(THREE, geo));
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
    const geo = new THREE.PlaneGeometry(w.length_m, w.height_m);
    const wall = new THREE.Mesh(geo, this._material(THREE, {
      id: `wall:${w.side}`, kind: this.kinds.get(w.material), map: texture, span: [w.length_m, w.height_m],
    }));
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
    this._glazing(THREE, w, wall);
    this._relief(THREE, w, wall.rotation.y);
    this.render();
  }

  // 3D-стёкла окон стены (gf#529): многоугольники остекления из house3d.py — тонкие плоскости
  // MeshPhysicalMaterial чуть наружу от текстуры. Свой блик солнца и неба, общий материал на дом.
  _glazing(THREE, w, wall) {
    if (!w.glazing?.length) return;
    this.glassMaterial ??= new THREE.MeshPhysicalMaterial({
      color: this.look.presentation.glass, roughness: 0.06, metalness: 0.1,
      envMap: this._env(THREE, this.atmosphere === ATMOSPHERE.sunset),
      clearcoat: 0.9, clearcoatRoughness: 0.05, transparent: true, opacity: 0.86,
      side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    });
    const frame = new THREE.Group();
    frame.position.copy(wall.position);
    frame.rotation.y = wall.rotation.y;
    for (const poly of w.glazing) {
      const shape = new THREE.Shape(poly.map(([x, y]) => new THREE.Vector2(
        x - w.length_m / 2, y - w.height_m / 2)));
      const mesh = new THREE.Mesh(new THREE.ShapeGeometry(shape), this.glassMaterial);
      mesh.position.z = this.look.glazing_lift_m;
      mesh.renderOrder = 1;
      mesh.userData.glazing = true;  // не бросает тень: стекло пропускает свет
      frame.add(mesh);
    }
    this.glazing.add(frame);
  }

  // Выступы стены (цоколь, карниз, подоконник, козырёк, крыльцо): форму по классу и виду строит
  // Relief (house3d_relief.js) в осях стены — x от её левого края, y от земли, z наружу.
  _relief(THREE, w, turn) {
    const frame = new THREE.Group();
    const [[lx, ly], [rx, ry]] = [w.left, w.right];
    frame.position.set((lx + rx) / 2, 0, -(ly + ry) / 2);
    frame.rotation.y = turn;
    for (const r of w.relief) {
      const material = this._material(THREE, { id: r.material, color: r.color });
      for (const raw of this.relief.geometries(r, w)) {
        const geo = this.tiles.has(r.material) ? this._worldUV(THREE, raw, this.tiles.get(r.material).size_m) : raw;
        geo.translate(-w.length_m / 2, 0, 0);
        frame.add(new THREE.Mesh(geo, material), this._edges(THREE, geo));
      }
    }
    this.scene.add(frame);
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
    this.fit();  // участок шире дома: при смене вида вписываем заново
  }

  // Освещение презентации: день или закат. Технический режим атмосферы не имеет.
  setAtmosphere(name) {
    if (!(name in ATMOSPHERE) || name === this.atmosphere) return;
    this.atmosphere = name;
    if (this.renderer && this.pretty) this._style();
    this.render();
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
        light.hidden = !this.pretty;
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
    light.hidden = !this.pretty;
    this.lightBox = light;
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

  // Фон, туман, свет и тени по режиму и атмосфере. В техническом — ровно прежняя сцена.
  _style() {
    const THREE = threeModule, pres = this.look.presentation, pretty = this.pretty;
    const sunset = this.atmosphere === ATMOSPHERE.sunset;
    this.renderer.shadowMap.enabled = pretty;
    this.renderer.toneMapping = pretty ? THREE.ACESFilmicToneMapping : THREE.NoToneMapping;
    this.renderer.toneMappingExposure = pretty ? pres.exposure : 1;
    this.scene.background = pretty ? this._sky(THREE, sunset) : new THREE.Color(this.look.background);
    // Туман: поле уходит к горизонту и тает в цвете неба — видимого края у газона нет.
    this.scene.fog = pretty ? new THREE.FogExp2(sunset ? pres.fog_sunset : pres.fog_day,
      pres.fog_density) : null;
    this.tech.visible = !pretty;
    this.sunGroup.visible = pretty;
    if (this.ground) this.ground.visible = !pretty;  // газон презентации закрывает круг
    if (this.prescene) this.prescene.group.visible = pretty;
    if (this.glazing) this.glazing.visible = pretty;
    this._sun(sunset);
    const env = pretty ? this._env(THREE, sunset) : null;
    if (this.glassMaterial) this._reflect(this.glassMaterial, env);
    this.scene.traverse((o) => {
      if (!o.isMesh) return;
      const glass = o.userData.glazing === true;  // 3D-стёкла не отбрасывают тень
      o.castShadow = o.receiveShadow = pretty && !glass;
      if (o.material?.userData?.gf?.kind === "glass") this._reflect(o.material, env);
    });
  }

  // Солнце и подсветка неба: положение — по азимуту и высоте из настроек, тени — по размеру дома.
  _sun(sunset) {
    const pres = this.look.presentation, c = this.center;
    const elevation = sunset ? pres.sun_sunset_elevation : pres.sun_day_elevation;
    const azimuth = sunset ? pres.sun_sunset_azimuth : pres.sun_day_azimuth;
    const reach = Math.max(this.radius * 4, 30);
    this.sun.position.set(c.x + reach * Math.cos(elevation) * Math.sin(azimuth),
      c.y + reach * Math.sin(elevation), c.z + reach * Math.cos(elevation) * Math.cos(azimuth));
    this.sun.target.position.copy(c);
    this.sun.target.updateMatrixWorld();
    this.sun.color.set(sunset ? pres.sun_sunset : pres.sun_day);
    this.sun.intensity = sunset ? pres.sun_sunset_intensity : pres.sun_day_intensity;
    this.hemi.color.set(sunset ? pres.hemi_sunset_sky : pres.hemi_day_sky);
    this.hemi.groundColor.set(sunset ? pres.hemi_sunset_ground : pres.hemi_day_ground);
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

  // Небо презентации — canvas-градиент, один на атмосферу.
  _sky(THREE, sunset) {
    const key = sunset ? ATMOSPHERE.sunset : ATMOSPHERE.day;
    if (!this.skies.has(key)) {
      this.skies.set(key, sunset
        ? skyTexture(THREE, this.look.presentation.sky_sunset_top, this.look.presentation.sky_sunset_bottom)
        : skyTexture(THREE, this.look.presentation.sky_day_top, this.look.presentation.sky_day_bottom));
    }
    return this.skies.get(key);
  }

  // Карта отражений неба для стёкол (gf#529): шесть граней неба в кубическую текстуру, одна на
  // атмосферу. Только стёкла получают её в envMap, стены и земля остаются матовыми: в сцене нет
  // environment, а у матовых материалов envMap не задан.
  _env(THREE, sunset) {
    const key = sunset ? ATMOSPHERE.sunset : ATMOSPHERE.day;
    if (!this.envMaps.has(key)) {
      const pres = this.look.presentation;
      const top = sunset ? pres.sky_sunset_top : pres.sky_day_top;
      const bottom = sunset ? pres.sky_sunset_bottom : pres.sky_day_bottom;
      const faces = [];
      for (let i = 0; i < 6; i++) {  // +x, −x, +y (небо), −y (земля), +z, −z
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = 32;
        const ctx = canvas.getContext("2d");
        if (i === 2 || i === 3) {
          ctx.fillStyle = i === 2 ? top : bottom;
        } else {
          const grad = ctx.createLinearGradient(0, 0, 0, 32);
          grad.addColorStop(0, top);
          grad.addColorStop(1, bottom);
          ctx.fillStyle = grad;
        }
        ctx.fillRect(0, 0, 32, 32);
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
    el.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      const start = { x: e.clientX, y: e.clientY, view: { ...this.view } };
      el.setPointerCapture(e.pointerId);
      const move = (ev) => {
        const k = 0.008;
        this.view.azimuth = start.view.azimuth - (ev.clientX - start.x) * k;
        this.view.elevation = Math.min(1.5, Math.max(0.02, start.view.elevation + (ev.clientY - start.y) * k));
        this.render();
      };
      el.addEventListener("pointermove", move);
      el.addEventListener("pointerup", () => el.removeEventListener("pointermove", move), { once: true });
    });
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      const d = this.view.distance * Math.exp(e.deltaY * 0.0015);
      this.view.distance = Math.min(this.radius * 12, Math.max(this.radius * 0.8, d));
      this.render();
    }, { passive: false });
    el.addEventListener("dblclick", () => this.fit());
    this.observer = new ResizeObserver(() => this._resize());
    this.observer.observe(this.container);
  }

  // Отдать WebGL-контекст: у браузера их немного (на телефоне — около 8), а страница проверки
  // открывает по четыре дома на каждом шаге.
  dispose() {
    this.observer?.disconnect();
    this.prescene?.dispose();
    this._dropEnvironments();
    this.glassMaterial?.dispose();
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
