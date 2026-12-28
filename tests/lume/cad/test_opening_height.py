"""Размеры фиксированного проёма сохраняются и для французского остекления."""

import json

import pytest

from lume import contracts, pipeline
from lume.cad import joinery
from lume.cad.model import Lighting


@pytest.mark.parametrize("sill", [0.0, 0.45, 3.3, 7.05])
def test_french_contour_keeps_explicit_sill(sill):
    opening = contracts.PlanOpening(
        opening_id="high",
        wall_id="side",
        offset_m=5.05,
        width_m=1.0,
        sill_m=sill,
        height_m=1.0,
        is_main_entrance=False,
    )
    detail = contracts.OpeningDetail.model_construct(shape=contracts.OpeningShape.FRENCH)
    assert joinery.contour(opening, detail).bounds == pytest.approx((5.05, sill, 6.05, sill + 1))


@pytest.mark.slow
def test_gallery_attic_frame_and_glass_stay_above_service():
    house = pipeline.hundred_gallery_slots()[82].solve()
    blob = house.mesh(Lighting.DAY)
    doc = json.loads(blob[20 : 20 + int.from_bytes(blob[12:16], "little")])
    nodes = {n["name"]: n for n in doc["nodes"]}

    def height(key):
        node = nodes["opening:" + key]
        attr = doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]
        box = doc["accessors"][attr["POSITION"]]
        return box["min"][1], box["max"][1]

    assert height("wall-1-attic:frame") == pytest.approx((7.05, 8.05))
    assert height("wall-1-attic") == pytest.approx((7.115, 7.985))
    assert height("service:frame") == pytest.approx((0, 2.1))
