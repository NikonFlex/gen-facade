"""Проверка окон на экспортированных вершинах двух типов крыш."""

import json
from xml.etree import ElementTree

import numpy as np
import pytest

from lume import contracts, pipeline
from lume.cad.model import Lighting


@pytest.fixture(scope="module")
def modern():
    return pipeline.hundred_gallery_slots()[74].solve()


@pytest.mark.slow
def test_additional_windows_inherit_family(modern):
    fixed = {o.opening_id for o in modern.compiled.context.plan.openings}
    extra = [d for d in modern.solution.details.opening_details if d.opening_id not in fixed]
    assert len(extra) == 4
    assert {d.shape for d in extra} == {contracts.OpeningShape.RECTANGULAR}


def _vertices(blob, name):
    size = int.from_bytes(blob[12:16], "little")
    doc = json.loads(blob[20 : 20 + size])
    mesh = next(n["mesh"] for n in doc["nodes"] if n["name"] == name)
    index = doc["meshes"][mesh]["primitives"][0]["attributes"]["POSITION"]
    acc = doc["accessors"][index]
    offset = doc["bufferViews"][acc["bufferView"]].get("byteOffset", 0)
    start = 28 + size + offset + acc.get("byteOffset", 0)
    return np.frombuffer(blob, "<f4", 3 * acc["count"], start).reshape(-1, 3)


@pytest.mark.slow
@pytest.mark.parametrize("ridge", [False, True])
def test_export_tracks_roof_pitch(modern, ridge):
    house = pipeline.hundred_gallery_slots()[3].solve() if ridge else modern
    blob = house.mesh(Lighting.DAY)
    name = "wall-1-attic"
    # На обеих стенах локальный X идёт вдоль мировой Y, в GLB это −Z.
    slope = 3.5 / 5.2 if ridge else 2.45 / 8.4
    for suffix in (":frame", ""):
        v = _vertices(blob, f"opening:{name}{suffix}")
        x, y = -v[:, 2], v[:, 1]
        for edge in (x.min(), x.max()):
            distance = abs(edge - x[y.argmax()])
            assert distance == pytest.approx((x.max() - x.min()) / 2 if ridge else x.max() - edge)
            assert y[x == edge].max() == pytest.approx(y.max() - slope * distance, abs=1e-5)
    svg = house.solution.svg_bytes
    assert svg is not None
    root = ElementTree.fromstring(svg)
    element = root.find(f".//*[@data-opening='{name}']")
    assert element is not None
    clip = element.attrib["clip-path"][5:-1]
    assert root.find(f".//*[@id='{clip}']/{{*}}polygon") is not None


def test_paired_heads_follow_opposite_slopes():
    from shapely import Polygon

    from lume.geometry.window_heads import head_profile

    gable = Polygon([(0, 3), (4, 5), (8, 3)])
    opening = contracts.PlanOpening(
        opening_id="left",
        wall_id="side",
        offset_m=2.25,
        width_m=1,
        sill_m=3.1,
        height_m=1,
        is_main_entrance=False,
    )
    left = head_profile(gable, opening)
    right = head_profile(gable, opening.model_copy(update={"offset_m": 4.75}))
    assert [p.y for p in left] == [p.y for p in reversed(right)] == pytest.approx([3.6, 4.1])
    assert not head_profile(gable, opening.model_copy(update={"height_m": 0.6}))


@pytest.mark.slow
def test_head_requires_valid_profile(modern):
    from pydantic import ValidationError
    from shapely import Polygon

    from lume.geometry.window_heads import head_profile

    d = next(p for p in modern.solution.details.opening_details if p.head_profile_m)
    o = next(o for o in modern.solution.plan.openings if o.opening_id == d.opening_id)
    assert not head_profile(Polygon(), o)
    assert not head_profile(Polygon([(0, 3), (10, 3), (10, 5), (0, 5)]), o)
    for profile in (d.head_profile_m[:1], d.head_profile_m[::-1]):
        with pytest.raises(ValidationError):
            contracts.OpeningDetail.model_validate({**d.model_dump(), "head_profile_m": profile})
