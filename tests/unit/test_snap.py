"""Шаг 5 — привязка к сетке и карнизы частей (gf#614)."""

import pytest

from genfacade.schema import Element, ElementClass, WallRun
from genfacade.snap import snap, snap_side


def test_axes_and_rows(house, cfg):
    windows = [
        Element(id=str(i), cls=ElementClass.WINDOW, x_m=x, y_m=y, w_m=1, h_m=h, floor=floor)
        for i, (x, y, h, floor) in enumerate([
            (1, 1, 1, 1), (3, 1.04, 1.02, 1), (1.06, 4, 1, 2)])
    ]
    wall = house.facades[0].model_copy(update={"elements": windows})
    result = snap_side(wall, cfg.checks)
    left, right, upper = result.elements
    assert left.x_m == upper.x_m == pytest.approx(1.03)
    assert left.y_m == right.y_m == pytest.approx(1.02)
    assert left.h_m == right.h_m == pytest.approx(1.01)
    assert right.x_m == 3 and upper.y_m == 4
    assert snap_side(result, cfg.checks) == result


def test_local_eaves(house, cfg):
    wall = house.facades[0]
    mid = wall.side.length_m / 2
    runs = [WallRun(x0_m=i * mid, x1_m=(i + 1) * mid, part=i, floors=i + 1, eaves_m=h)
            for i, h in enumerate([3.2, 6.0])]
    cornices = [Element(id=str(r.part), cls=ElementClass.CORNICE, x_m=r.x0_m,
                        y_m=r.eaves_m - 0.3, h_m=0.1, w_m=mid) for r in runs]
    wall = wall.model_copy(update={"runs": runs, "elements": cornices, "zones": []})
    spec = house.spec.model_copy(update={"floors": 2, "floor_heights_m": [2.8, 2.8],
                                         "eaves_m": 6.0})
    sheet = house.model_copy(update={"spec": spec, "facades": [wall, *house.facades[1:]]})
    result = snap(sheet, cfg.checks)
    for e, run in zip(result.facades[0].elements, runs, strict=True):
        assert (e.x_m, e.w_m) == (run.x0_m, mid)
        assert e.y_m + e.h_m == pytest.approx(run.eaves_m)
    assert snap(result, cfg.checks) == result
