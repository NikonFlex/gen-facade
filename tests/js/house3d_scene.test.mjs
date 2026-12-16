// Биомы 3D-презентации (static/house3d_scene.js, gf#560): по настройке среды сцена выбирает
// покрытие, деревья, кусты, валуны, холмы и дорожки. Здесь — чистые рецепты сцены: без canvas и
// WebGL, чтобы шаблоны биомов проверялись в node.
import assert from "node:assert/strict";
import { test } from "node:test";

import { biomePlan, disposePrescene, groundRecipe, surfaceRecipe, treeParts } from "../../genfacade/viewer/static/house3d_scene.js";

const BIOMES = {
  alpine: { ground_kind: "snow", path_kind: "flagstone", apron_kind: "concrete",
    trees: ["snow_spruce", "snow_spruce", "snow_spruce"], hedge: "none", boulders: 3, hills: true },
  south: { ground_kind: "dry", path_kind: "terracotta", apron_kind: "paving",
    trees: ["cypress", "cypress", "cypress"], hedge: "none", boulders: 2, hills: true },
  birch: { ground_kind: "lawn", path_kind: "brick", apron_kind: "concrete",
    trees: ["birch", "birch", "broadleaf"], hedge: "balls", boulders: 0, hills: false },
  english: { ground_kind: "lawn", path_kind: "cobble", apron_kind: "flagstone",
    trees: ["broadleaf", "broadleaf"], hedge: "hedge", boulders: 0, hills: false },
  modern: { ground_kind: "dark_lawn", path_kind: "gravel", apron_kind: "concrete",
    trees: ["pine", "pine"], hedge: "none", boulders: 3, hills: false },
};

test("biomePlan: пять контрастных биомов различаются покрытием, деревьями и деталями", () => {
  const plans = Object.fromEntries(Object.entries(BIOMES).map(([name, env]) => [name, biomePlan(env)]));
  assert.equal(plans.alpine.ground, "snow");
  assert.deepEqual(plans.alpine.trees.map((tree) => tree.kind), ["snow_spruce", "snow_spruce", "snow_spruce"]);
  assert.ok(plans.alpine.trees.every((tree) => tree.parts.snow > 0));
  assert.equal(plans.alpine.path, "flagstone");
  assert.equal(plans.alpine.hills, true);
  assert.equal(plans.alpine.boulders, 3);

  assert.deepEqual(plans.south.trees.map((tree) => tree.kind), ["cypress", "cypress", "cypress"]);
  assert.ok(plans.south.trees.every((tree) => tree.parts.tall >= 2.5 && tree.parts.narrow));
  assert.equal(plans.south.path, "terracotta");
  assert.equal(plans.south.hills, true);

  assert.ok(plans.birch.trees.some((tree) => tree.kind === "birch" && tree.parts.bark));
  assert.ok(plans.birch.trees.some((tree) => tree.kind === "birch" && tree.parts.stripes >= 3));
  assert.equal(plans.birch.hedge, "balls");

  assert.equal(plans.english.hedge, "hedge");
  assert.ok(plans.english.trees.every((tree) => tree.parts.crowns.some((crown) => crown.r >= 1)));

  assert.equal(plans.modern.ground, "dark_lawn");
  assert.equal(plans.modern.path, "gravel");
  assert.ok(plans.modern.trees.every((tree) => tree.kind === "pine"));
  assert.equal(plans.modern.boulders, 3);

  assert.equal(new Set(Object.values(plans).map((plan) => JSON.stringify(plan))).size, 5);
});

test("treeParts: шесть видов деревьев — ель, ель в снегу, берёза, сосна, лиственное, кипарис", () => {
  const spruce = treeParts("spruce");
  assert.equal(spruce.material, "leaf");
  assert.ok(spruce.crowns.length >= 2 && spruce.crowns.every((crown) => crown.shape === "cone"));

  const snowy = treeParts("snow_spruce");
  assert.ok(snowy.snow > 0);
  assert.ok(snowy.crowns.filter((crown) => crown.snow).length >= 2);

  const birch = treeParts("birch");
  assert.equal(birch.bark, true);
  assert.ok(birch.stripes >= 3);
  assert.ok(birch.crowns.every((crown) => crown.shape === "ball"));

  const pine = treeParts("pine");
  assert.ok(pine.trunk.h >= 2.2);
  assert.ok(Math.max(...pine.crowns.map((crown) => crown.y)) >= 2.8);

  const broadleaf = treeParts("broadleaf");
  assert.ok(broadleaf.crowns.some((crown) => crown.r >= 1));

  const cypress = treeParts("cypress");
  assert.ok(cypress.tall >= 2.5 && cypress.narrow);
  assert.ok(cypress.crowns.every((crown) => crown.r <= 0.6));
});

test("surfaceRecipe: газоны, снег, луг, гравий, плиты, плитняк, булыжник и дерево", () => {
  assert.ok(groundRecipe("snow").snow);
  assert.ok(groundRecipe("dark_lawn").dark);
  assert.ok(groundRecipe("meadow").tufts > 0);
  assert.ok(groundRecipe("steppe").dry);

  assert.ok(surfaceRecipe("gravel").dots > 0);
  assert.ok(surfaceRecipe("wood").planks > 0);
  assert.ok(surfaceRecipe("cobble").stones > 0);
  assert.ok(surfaceRecipe("flagstone").irregular);
  assert.ok(surfaceRecipe("terracotta").warm);
  assert.ok(surfaceRecipe("concrete").slab > 0);
  assert.ok(surfaceRecipe("paving").joint > 0 && surfaceRecipe("brick").joint > 0);
});

test("disposePrescene: удаляет группу ландшафта из сцены и освобождает ресурсы", () => {
  let removed = false, geoDisposed = 0, matDisposed = 0, texDisposed = 0;
  const sharedGeo = { dispose() { geoDisposed += 1; } };
  const children = [
    { isMesh: true, geometry: sharedGeo },
    { isMesh: true, geometry: sharedGeo },
  ];
  const group = {
    removeFromParent() { removed = true; },
    traverse(fn) { children.forEach(fn); },
  };
  disposePrescene(group, [{ dispose() { matDisposed += 1; } }], [{ dispose() { texDisposed += 1; } }]);
  assert.equal(removed, true);
  assert.equal(geoDisposed, 1);
  assert.equal(matDisposed, 1);
  assert.equal(texDisposed, 1);
});
