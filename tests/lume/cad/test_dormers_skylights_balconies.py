"""gf#927. Пересечения проверяем на треугольниках, общих для всех 3D-экспортов."""

import json

import numpy
import pytest
import shapely
from test_architecture import example, rect

from lume.cad import palette, roof
from lume.cad.model import Lighting, elevations
from lume.cad.solids import solids
from lume.contracts import AttachedKind, DecorElementKind, RoofKind, SearchStatus


def _scene(kind, cover):
    sheet, scene, data = example(4, RoofKind.GABLE, Lighting.DAY)
    volume = data.details.attached_volumes[0].model_copy(
        update=dict(kind=kind, roof_kind=cover, floor_z_m=3.45, top_z_m=4.55, offset_m=4)
    )
    detail = data.details.model_copy(update=dict(attached_volumes=(volume,)))
    empty = data.plan.model_copy(update=dict(openings=()))
    changes = dict(plan=empty, details=detail, door_opening_ids=frozenset(), yard=None)
    return sheet, scene, data.model_copy(update=changes), volume


def _parts(sheet, scene, data):
    views = elevations(sheet, scene, data)
    return {p.name: p for p in solids(views, sheet, data)}


def _area(faces):
    return sum(numpy.linalg.norm(numpy.cross(b - a, c - a)) / 2 for a, b, c in numpy.array(faces))


@pytest.mark.parametrize("kind", [AttachedKind.DORMER_GABLE, AttachedKind.DORMER_SHED])
def test_dormer_cut(kind):
    cover = RoofKind.GABLE if kind is AttachedKind.DORMER_GABLE else RoofKind.SHED
    sheet, scene, data, volume = _scene(kind, cover)
    parts = _parts(sheet, scene, data)
    faces = [f for k, p in parts.items() if k.startswith("roof:main:") for f in p.faces]
    # Вертикаль в точке пересечения ската с горизонтальной осью окна.
    mid = (volume.top_z_m + volume.floor_z_m) / 2
    ray = shapely.Point(5, (mid - 3) * 5.4 / 2.5 - 0.4)
    assert not any(shapely.Polygon(f).covers(ray) for f in faces)
    assert _area(faces) < _area(data.roof_triangles) - 1
    key = "attached:" + volume.volume_id
    for i in range(2):
        cheek = parts[f"{key}:cheek:{i}"]
        points = {p for tri in cheek.faces for p in tri}
        assert all(x == pytest.approx(4 + 2 * i) for x, y, z in points)
        assert sum(abs(z - 3 - (y + 0.4) * 2.5 / 5.4) < 1e-6 for x, y, z in points) >= 2
    assert any(0 < roof.plane(f)[2] < 0.999 for f in parts[key + ":roof"].faces)
    assert parts[key + ":glass"].color == palette.GLASS
    night = data.model_copy(update=dict(lighting_mode=Lighting.NIGHT))
    assert _parts(sheet, scene, night)[key + ":glass"].color == palette.LIGHT


def test_skylight_parallel_to_host():
    sheet, scene, data, _ = _scene(AttachedKind.PORCH, RoofKind.FLAT)
    item = data.details.decor_placements[0].model_copy(
        update=dict(
            catalog_item_id=124,
            kind=DecorElementKind.FRIEZE_PANEL,
            wall_id="W0",
            polygon_m=rect(2, 3.42, 0.8, 0.52),
        )
    )
    detail = data.details.model_copy(update=dict(decor_placements=(item,), attached_volumes=()))
    parts = _parts(sheet, scene, data.model_copy(update=dict(details=detail)))
    key = "decor:" + item.decor_id
    assert key + ":glass" in parts
    nx, ny, nz, k = roof.plane(data.roof_triangles[0])
    glass = parts[key + ":glass"]
    for tri in glass.faces:
        normal = roof.plane(tri)
        assert 0.15 < normal[2] < 0.98
        assert normal[:3] == pytest.approx((nx, ny, nz))
        assert normal[3] - k == pytest.approx(0.045, abs=1e-6)


@pytest.mark.parametrize(
    ("kind", "cover", "count"),
    [
        (AttachedKind.PORCH, RoofKind.GABLE, 2),
        (AttachedKind.CANOPY, RoofKind.HIP, 3),
        (AttachedKind.VERANDA, RoofKind.SHED, 1),
    ],
)
def test_sloping_cover(kind, cover, count):
    sheet, scene, data, volume = _scene(kind, cover)
    parts = _parts(sheet, scene, data)
    key = "attached:" + volume.volume_id
    if cover is RoofKind.GABLE:
        assert key + ":tympanum" in parts
    part = parts[key + ":roof"]
    planes = {roof.plane(f) for f in part.faces}
    assert len({p[:3] for p in planes if 0.1 < p[2] < 0.999}) == count
    xyz = numpy.array(part.faces).reshape(-1, 3)
    assert xyz[:, 1].min() == pytest.approx(-volume.depth_m - 0.14)
    assert xyz[:, 1].max() == pytest.approx(0)
    assert xyz[:, 2].max() >= volume.top_z_m + 0.35


def _balcony(house, nodes):
    assert house.full_storeys == 2
    balconies = [a for a in house.details.attached_volumes if a.kind is AttachedKind.BALCONY]
    assert balconies
    for a in balconies:
        anchor = next(o for o in house.plan.openings if o.opening_id == a.anchor_opening_id)
        assert anchor.sill_m >= a.floor_z_m > 2.5
        key = "attached:" + a.volume_id
        assert key in nodes and any(n.startswith(key + ":rail:") for n in nodes)


@pytest.mark.parametrize("profile", [4, 12, 21])
def test_showcase_rooftops(profile, monkeypatch):
    from lume.pipeline import showcase

    # Изолируем индексацию GLB от паспорта SVG и дорогой штриховки чертежей.
    monkeypatch.setattr(showcase, "_vectors", lambda *args: {})
    house = showcase.build_showcase_house(profile)
    assert house.result.search_status is SearchStatus.COMPLETED
    blob = showcase.render_showcase_views(house, Lighting.EVENING)["mesh.glb"]
    doc = json.loads(blob[20 : 20 + int.from_bytes(blob[12:16], "little")])
    nodes = {entry["name"] for entry in doc["nodes"]}
    if profile == 21:
        _balcony(house, nodes)
    else:
        dormers = [a for a in house.details.attached_volumes if a.catalog_item_id in (125, 126)]
        windows = [d for d in house.details.decor_placements if d.catalog_item_id == 124]
        assert dormers and windows
        for a in dormers:
            assert a.kind in (AttachedKind.DORMER_GABLE, AttachedKind.DORMER_SHED)
            cheek = f"attached:{a.volume_id}:cheek:0"
            assert cheek in nodes and house.passports[cheek].catalog_item_id == a.catalog_item_id
        assert all(f"decor:{d.decor_id}:glass" in nodes for d in windows)
    assert nodes and nodes <= house.passports.keys()
