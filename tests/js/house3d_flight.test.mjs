import assert from "node:assert/strict";
import { test } from "node:test";
import { flightDelta } from "../../genfacade/viewer/static/house3d_flight.js";

function near(actual, expected) {
  assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} ≠ ${expected}`);
}

test("W и S летят вдоль оптической оси при взгляде вниз и вверх", () => {
  for (const elevation of [0.52, -0.8]) {
    const view = { azimuth: Math.PI / 2, elevation };
    for (const sign of [-1, 1]) {
      const { x, y, z } = flightDelta(view, sign, 0, 0, 2);
      near(x, -sign * 2 * Math.cos(elevation));
      near(y, -sign * 2 * Math.sin(elevation));
      near(z, 0);
    }
  }
});

test("стрейф горизонтален, диагональ не ускоряет, подъём вертикален", () => {
  const view = { azimuth: Math.PI / 2, elevation: 1.1 };
  const right = flightDelta(view, 0, 1, 0, 4);
  near(right.z, -4);
  near(right.y, 0);
  const { x, y, z } = flightDelta(view, 1, -1, 0, 4);
  near(Math.hypot(x, y, z), 4);
  near(flightDelta(view, 0, 0, 1, 4).y, 3);
});

test("поворот мышью без рывков у предельного наклона", async () => {
  const { turnView } = await import("../../genfacade/viewer/static/house3d_flight.js");
  const view = { azimuth: 0, elevation: 0 };
  turnView(view, 50, -10);
  assert.ok(view.azimuth < 0 && view.azimuth > -Math.PI / 18);
  assert.ok(view.elevation < 0);
  turnView(view, 0, 2000);
  const limit = view.elevation;
  assert.ok(limit < Math.PI / 2);
  turnView(view, 0, -1);
  assert.ok(view.elevation < limit);
});
