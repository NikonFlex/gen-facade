// Кликабельность и BIM-карточка для всех 25 типов элементов 3D-модели (gf#654).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  BIM_LABELS,
  bimAwningRoof,
  bimChimney,
  bimColumn,
  bimDeck,
  bimDownspout,
  bimGable,
  bimGutter,
  bimOpening,
  bimPost,
  bimRailing,
  bimRelief,
  bimRoof,
  bimRoofBoard,
  bimRoofOpening,
  bimTrim,
  bimWall,
  bimWallDecor,
  bimWallZone,
  formatBimCard,
  pickBim,
} from "../../genfacade/viewer/static/house3d_bim.js";

const EXPECTED_TYPES = [
  "IfcWall", "IfcRoof", "IfcWindow", "IfcDoor", "GarageDoor",
  "Skylight", "GableWindow", "Molding", "Shutter", "Sill",
  "Canopy", "Porch", "Plinth", "Cornice", "WallZone",
  "WallDecor", "Gable", "RoofBoard", "Chimney", "Gutter",
  "Downspout", "AwningRoof", "Deck", "Column", "Railing",
];

const OPTIONS = {
  kind: { plaster: "Штукатурка", brick: "Кирпич", wood: "Дерево", metal: "Металл", stone: "Камень", glass: "Стекло", tile_roof: "Черепица" },
  door: { panel: "Филёнчатая", glass: "Со стеклом" },
};

test("BIM_LABELS покрывает ровно 25 типов с русскими подписями", () => {
  assert.deepEqual(Object.keys(BIM_LABELS).sort(), [...EXPECTED_TYPES].sort());
  for (const type of EXPECTED_TYPES) {
    assert.ok(typeof BIM_LABELS[type] === "string" && BIM_LABELS[type].length > 1, type);
  }
});

test("bimOpening разделяет окно, дверь и гаражные ворота", () => {
  const base = { x0: 1, y0: 0, x1: 3.5, y1: 2.2, reveal_m: 0.15, frame_color: "#444444" };
  assert.equal(bimOpening(0, { ...base, cls: "window", y0: 0.9 }).type, "IfcWindow");
  assert.equal(bimOpening(0, { ...base, cls: "door", door_style: "panel" }).type, "IfcDoor");
  const garage = bimOpening(1, { ...base, cls: "garage_door" });
  assert.equal(garage.type, "GarageDoor");
  const card = formatBimCard(garage, OPTIONS);
  assert.equal(card.title, "Гаражные ворота · сторона 2");
  assert.ok(!card.title.includes("Окно"));
});

test("кровля, фронтон, окна кровли и доски свеса/конька имеют отдельные типы", () => {
  const roof = { material: "m_roof", color: "#555555", thickness_m: 0.25, wall_material: "m_wall", wall: "#eeeeee", glass: "#88aacc" };
  const kinds = new Map([["m_roof", "tile_roof"], ["m_wall", "plaster"]]);
  assert.equal(bimRoof(roof, 3.2, kinds).type, "IfcRoof");
  assert.equal(bimGable(roof, kinds).type, "Gable");
  const sky = bimRoofOpening("Skylight", [[0, 0, 3], [0.8, 0, 3], [0.8, 1.2, 4], [0, 1.2, 4]], "#88aacc");
  assert.equal(sky.type, "Skylight");
  const gw = bimRoofOpening("GableWindow", [[0, 0, 3], [1.0, 0, 3], [1.0, 0, 4.1], [0, 0, 4.1]], "#88aacc");
  assert.equal(gw.type, "GableWindow");
  const fascia = bimRoofBoard("fascia", 8.5, "#333333");
  const ridge = bimRoofBoard("ridge", 8.5, "#333333");
  assert.equal(fascia.type, "RoofBoard");
  assert.equal(formatBimCard(fascia, OPTIONS).title, "Лобовая доска");
  assert.equal(formatBimCard(ridge, OPTIONS).title, "Коньковая планка");
});

test("все 25 типов формируют непустую BIM-карточку без пустых значений", () => {
  const kinds = new Map([["m1", "plaster"], ["m2", "brick"], ["m3", "tile_roof"]]);
  const samples = [
    bimWall({ side: 0, length_m: 10, height_m: 3, material: "m1", color: "#eee" }, kinds),
    bimRoof({ material: "m3", color: "#444", thickness_m: 0.2 }, 3, kinds),
    bimOpening(0, { cls: "window", x0: 1, y0: 0.9, x1: 2.2, y1: 2.3, reveal_m: 0.15, frame_color: "#fff" }),
    bimOpening(0, { cls: "door", x0: 4, y0: 0, x1: 5, y1: 2.1, reveal_m: 0.15, frame_color: "#333", door_style: "panel" }),
    bimOpening(1, { cls: "garage_door", x0: 1, y0: 0, x1: 3.6, y1: 2.2, reveal_m: 0.15, frame_color: "#666" }),
    bimRoofOpening("Skylight", [[0, 0, 3], [0.8, 0, 3], [0.8, 1.1, 4]], "#88aacc"),
    bimRoofOpening("GableWindow", [[0, 0, 3.2], [1, 0, 3.2], [1, 0, 4.2]], "#88aacc"),
    bimTrim(0, { cls: "molding", x0: 1, y0: 0.9, x1: 2.2, y1: 2.3, project_m: 0.04, width_m: 0.1, material: "m1", color: "#fff" }, kinds),
    bimTrim(0, { cls: "shutter", x0: 0.5, y0: 0.9, x1: 1.0, y1: 2.3, project_m: 0.03, shape: "louver", side: "left", material: "m1", color: "#2b4" }, kinds),
    bimRelief(0, { cls: "sill", x0: 1, y0: 0.85, x1: 2.2, y1: 0.9, depth: 0.08, shape: "wedge", material: "m1", color: "#ddd" }, kinds),
    bimRelief(0, { cls: "canopy", x0: 3.8, y0: 2.1, x1: 5.2, y1: 2.5, depth: 1.1, shape: "gable", material: "m3", color: "#444" }, kinds),
    bimRelief(0, { cls: "porch", x0: 3.5, y0: 0, x1: 5.5, y1: 0.45, depth: 1.4, steps: 3, material: "m2", color: "#999" }, kinds),
    bimRelief(0, { role: "plinth", cls: null, x0: 0, y0: 0, x1: 10, y1: 0.5, depth: 0.04, material: "m2", color: "#777" }, kinds),
    bimRelief(0, { cls: "cornice", x0: 0, y0: 2.8, x1: 10, y1: 3.0, depth: 0.12, material: "m1", color: "#eee" }, kinds),
    bimWallZone(0, { role: "accent", material: "m2", kind: "brick", color: "#b55" }),
    bimWallDecor(0, "half_timber", { part: "rail", depth: 0.04, color: "#532" }),
    bimGable({ wall_material: "m1", wall: "#eee" }, kinds),
    bimRoofBoard("fascia", 9.2, "#333"),
    bimChimney({ footprint: [[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]], z0: 3.5, z1: 5.2, color: "#844" }),
    bimGutter({ a: [0, 0], b: [10, 0], za: 3.0, zb: 2.95, size: 0.12, color: "#444" }),
    bimDownspout({ path: [[0, 0, 3], [0, 0, 2.7], [0, 0, 0.2], [0, 0.1, 0.15]], diameter: 0.09, radius: 0.045, color: "#444" }),
    bimAwningRoof({ length: 4.2, material: "m3", color: "#444" }, kinds),
    bimDeck({ footprint: [[0, 0], [4, 0], [4, 2], [0, 2]], z0: 0, z1: 0.35, kind: "wood", color: "#864" }),
    bimColumn({ part: "post", a: [0, 0], b: [0, 0], za: 0.35, zb: 2.75, ta: 0.15, tb: 0.15, color: "#864" }),
    bimRailing({ part: "rail-pane", a: [0, 0], b: [2, 0], za: 0.4, zb: 1.3, ta: 0.02, tb: 0.02, color: "#9bd" }),
  ];
  assert.equal(samples.length, 25);
  assert.deepEqual(samples.map((b) => b.type).sort(), [...EXPECTED_TYPES].sort());
  for (const bim of samples) {
    const card = formatBimCard(bim, OPTIONS);
    assert.ok(card.title.length > 0, bim.type);
    assert.ok(card.rows.length > 0, `${bim.type} без свойств`);
    for (const [k, v] of card.rows) {
      assert.ok(k && v != null && String(v).length > 0, `${bim.type}: ${k}`);
    }
  }
  const postBim = bimPost({ size: 0.15, z1: 2.6, color: "#654" });
  assert.equal(postBim.type, "Column");
  const awningGable = bimAwningRoof({ material: "m1", color: "#eee" }, kinds, "gable");
  assert.equal(formatBimCard(awningGable, OPTIONS).title, "Фронтон навеса");
  const decorRail = formatBimCard(bimWallDecor(0, "half_timber", { part: "rail", depth: 0.03, color: "#222" }), OPTIONS);
  assert.deepEqual(decorRail.rows.find(([k]) => k === "Элемент"), ["Элемент", "Ригель"]);
  const fenceRail = formatBimCard(bimRailing({ part: "rail", a: [0, 0], b: [2, 0], za: 0.4, zb: 1.0, color: "#333" }), OPTIONS);
  assert.deepEqual(fenceRail.rows.find(([k]) => k === "Элемент"), ["Элемент", "Ограждение"]);
});

test("pickBim выбирает ближайший видимый меш, поднимается к родителю и игнорирует антураж", () => {
  const grp = { isMesh: false, visible: true, parent: null, userData: { bim: { type: "IfcWindow", side: 0 } } };
  const revealMesh = { isMesh: true, visible: true, parent: grp, userData: {} };
  const hiddenZone = { isMesh: true, visible: false, parent: null, userData: { bim: { type: "WallZone", side: 0 } } };
  const edgeLines = { isMesh: false, visible: true, parent: null, userData: {} };
  const tree = { isMesh: true, visible: true, parent: { visible: true, parent: null, userData: {} }, userData: {} };

  assert.equal(pickBim([{ object: edgeLines }, { object: hiddenZone }, { object: revealMesh }]), grp);
  assert.equal(pickBim([{ object: tree }, { object: revealMesh }]), null);
  assert.equal(pickBim([]), null);

  const hiddenParent = { visible: false, parent: null, userData: { bim: { type: "WallZone" } } };
  const childOfHidden = { isMesh: true, visible: true, parent: hiddenParent, userData: {} };
  assert.equal(pickBim([{ object: childOfHidden }, { object: revealMesh }]), grp);
});
