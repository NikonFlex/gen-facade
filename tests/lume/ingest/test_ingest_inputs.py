"""Приём входов gf#884 на байтах исходных форматов."""

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import numpy
import pytest
from PIL import Image, ImageDraw

from lume import contracts, ingest
from lume.contracts import ContourShape, InputFormat, PlanMode, RefusalCode, ScaleOrigin

_BOX = [(0, 0), (10, 0), (10, 5), (0, 5)]
_INGEST_SIDES = [
    (0, 0, 5, 60),
    (95, 0, 5, 60),
    (0, 55, 20, 5),
]
_DETAIL = PlanMode.WITH_OPENINGS
_METRIC = InputFormat.METRIC_JSON


def _ingest_api():
    if not hasattr(ingest, "ingest_plan"):
        pytest.fail("gf884: отсутствует ingest_plan")
    return ingest


def _ingest_bytes(data):
    return json.dumps(data).encode()


def _ingest_house(points=_BOX):
    walls = [
        dict(wall_id=f"w{i}", wing_id="main", start=dict(x=x, y=y), end=dict(x=u, y=v))
        for i, ((x, y), (u, v)) in enumerate(zip(points, points[1:] + points[:1], strict=True))
    ]
    return dict(
        walls=walls,
        door_opening_ids=["front", "back"],
        openings=[
            dict(opening_id="front", wall_id="w0", offset_m=1, width_m=1.05, sill_m=0, height_m=2),
            dict(opening_id="back", wall_id="w1", offset_m=1, width_m=1.4, sill_m=0, height_m=2),
            dict(
                opening_id="glass",
                wall_id="w0",
                offset_m=3.100093109869646,
                width_m=1.213,
                sill_m=0.85,
                height_m=1.5,
            ),
        ],
    )


def test_ingest_metric_precision_and_partition():
    api = _ingest_api()
    house = _ingest_house()
    house["partitions"] = [
        dict(wall_id="w0", start_m=4, end_m=4.2, storey_index=1),
        dict(wall_id="w1", start_m=2, end_m=2.1, storey_index=2),
    ]
    result = api.ingest_plan_input(
        _ingest_bytes(house), _METRIC, _DETAIL, api.PlanOptions(full_storeys=2)
    )
    assert isinstance(result, api.PlanInput)
    assert result.door_opening_ids == frozenset({"front", "back"})
    plan = result.plan
    assert plan.scale_origin is ScaleOrigin.METRIC_NATIVE
    assert plan.wings[0].full_storeys == 2
    glass = next(o for o in plan.openings if o.opening_id == "glass")
    assert abs(glass.offset_m - 3.100093109869646) <= 1e-12
    assert abs(glass.width_m - 1.213) <= 1e-12
    assert (glass.sill_m, glass.height_m) == (0.85, 1.5)
    (zone,) = plan.forbidden_zones_floor1
    assert (zone.wall_id, zone.start_m, zone.end_m) == ("w0", 4, 4.2)
    assert zone.reason is contracts.ForbiddenReason.INTERIOR_PARTITION
    assert result.warnings == ("glass",)


def test_ingest_blank_two_doors():
    api = _ingest_api()
    detail = api.ingest_plan_input(_ingest_bytes(_ingest_house()), _METRIC, PlanMode.BLANK_CUBE)
    (entrance,) = detail.plan.openings
    assert entrance.is_main_entrance and entrance.width_m == 1.05
    assert detail.door_opening_ids == frozenset({"front"})


@pytest.mark.parametrize(
    ("points", "shape"),
    [
        (_BOX, ContourShape.RECTANGLE),
        ([(0, 0), (10, 0), (10, 5), (6, 5), (6, 9), (0, 9)], ContourShape.L_SHAPE),
        ([(0, 0), (10, 0), (10, 5), (7, 5), (7, 9), (3, 9), (3, 5), (0, 5)], ContourShape.COMPLEX),
        ([(0, 0), (10, 0), (10, 8), (7, 8), (7, 4), (3, 4), (3, 8), (0, 8)], ContourShape.U_SHAPE),
        ([(0, 0), (10, 0), (10, 5), (7, 5), (6, 6), (4, 6), (3, 5), (0, 5)], ContourShape.COMPLEX),
    ],
)
def test_ingest_vertices(points, shape):
    api = _ingest_api()
    plan = api.ingest_plan(_ingest_bytes(_ingest_house(points)), _METRIC, _DETAIL)
    assert isinstance(plan, contracts.PlanIR)
    assert plan.contour_shape is shape
    assert [(w.start.x, w.start.y) for w in plan.walls] == points


def test_ingest_mixed_wings():
    api = _ingest_api()
    house = _ingest_house([(0, 0), (10, 0), (10, 5), (6, 5), (6, 8), (0, 8)])
    house["wings"] = [
        dict(wing_id="main", full_storeys=2, has_attic=True, eave_height_m=6.7),
        dict(wing_id="low", full_storeys=1, has_attic=False, eave_height_m=3.2),
    ]
    house["walls"][1]["wing_id"] = "low"
    plan = api.ingest_plan(_ingest_bytes(house), _METRIC, _DETAIL)
    assert [w.model_dump() for w in plan.wings] == house["wings"]
    assert plan.walls[1].wing_id == "low"


def _ingest_invalid(result, reason):
    assert isinstance(result, ingest.InputRefusal)
    assert result.status is contracts.SearchStatus.NEEDS_INPUT
    assert result.code is RefusalCode.INVALID_PLAN
    assert reason in result.reason.lower()


def test_ingest_no_entry_before_search():
    api = _ingest_api()
    search = Mock()
    house = _ingest_house()
    house.update(openings=[], door_opening_ids=[])
    plan = api.ingest_plan(_ingest_bytes(house), _METRIC, _DETAIL)
    if isinstance(plan, contracts.PlanIR):
        search(plan)
    search.assert_not_called()
    _ingest_invalid(plan, "вход")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(building_kind="mkd"), "mkd"),
        (dict(full_storeys=3), "этаж"),
        (
            dict(wings=[dict(wing_id="main", full_storeys=3, has_attic=False, eave_height_m=9)]),
            "full_storeys",
        ),
        (dict(walls=[]), "контур"),
        (dict(door_opening_ids=[]), "вход"),
        (dict(door_opening_ids=["missing"]), "missing"),
        (dict(partitions=[dict(wall_id="w0", start_m=4, end_m=12)]), "w0"),
        (dict(rooms=dict(adjacencies=[["a", "b"]])), "a"),
    ],
)
def test_ingest_reject_metadata(change, reason):
    api = _ingest_api()
    _ingest_invalid(
        api.ingest_plan(_ingest_bytes(_ingest_house() | change), _METRIC, _DETAIL), reason
    )


@pytest.mark.parametrize(
    ("field", "index", "patch", "reason"),
    [
        ("walls", 0, dict(end=dict(x=11, y=0)), "замк"),
        ("walls", 1, dict(wall_id="w0"), "w0"),
        ("walls", 2, dict(wing_id="unknown"), "unknown"),
        ("openings", 2, dict(offset_m=9.9), "glass"),
        ("openings", 2, dict(offset_m=1.1), "glass"),
        ("openings", 2, dict(offset_m=float("nan")), "finite"),
        ("openings", 2, dict(wall_id="ghost"), "ghost"),
        ("openings", 2, dict(opening_id="front"), "front"),
    ],
)
def test_ingest_contradictions(field, index, patch, reason):
    api = _ingest_api()
    data = _ingest_house()
    data[field][index].update(patch)
    _ingest_invalid(api.ingest_plan(_ingest_bytes(data), _METRIC, PlanMode.BLANK_CUBE), reason)


@pytest.mark.parametrize(
    "points", [[(0, 0), (10, 0), (5, 0)], [(0, 0), (10, 5), (0, 5), (10, 0)], _BOX + [(0, 5)]]
)
def test_ingest_degenerate(points):
    api = _ingest_api()
    raw = _ingest_bytes(_ingest_house(points))
    _ingest_invalid(api.ingest_plan(raw, _METRIC, _DETAIL), "контур")


def _ingest_room(name, wall):
    return dict(
        room_id=name,
        role=contracts.RoomRole.LIVING,
        storey_index=1,
        in_attic=False,
        wall_ids=[wall],
        privacy_budget=2,
    )


def test_ingest_room_topology():
    api = _ingest_api()
    nodes = [_ingest_room("b", "w1"), _ingest_room("a", "w0"), _ingest_room("c", "w0")]
    topo = api.RoomTopology(rooms=nodes, adjacencies=[("b", "a"), ("a", "b")])
    data = _ingest_house() | dict(rooms=topo.model_dump())
    detail = api.ingest_plan_input(_ingest_bytes(data), _METRIC, _DETAIL)
    graph = api.extract_room_graph(detail.plan, topo)
    assert graph == detail.room_graph
    assert [r.room_id for r in graph.rooms] == ["a", "b", "c"]
    assert graph.adjacencies == (("a", "b"),)
    with pytest.raises(ValueError):
        api.extract_room_graph(detail.plan, api.RoomTopology(rooms=[_ingest_room("d", "lost")]))


def test_ingest_site_sources():
    api = _ingest_api()
    flat = api.ingest_site()
    assert flat == api.ingest_site(None)
    assert flat.provenance is contracts.SiteProvenance.ASSUMED_FLAT_FREE
    assert not flat.neighbors and not flat.trees
    props = dict(
        site_id="lot",
        north_azimuth_deg=23,
        lat_deg=60,
        lon_deg=30,
        terrain_samples=[dict(x=0, y=0, z=32)],
    )
    feature = dict(
        type="Feature",
        properties=props,
        geometry=dict(type="Polygon", coordinates=[_BOX + [_BOX[0]]]),
    )
    site = api.ingest_site(_ingest_bytes(feature))
    assert site == api.ingest_site(
        _ingest_bytes(props | dict(parcel_polygon=[dict(x=x, y=y) for x, y in _BOX]))
    )
    assert site.provenance is contracts.SiteProvenance.GEOJSON_EXPLICIT
    assert site.terrain_samples[0].z == 32 and site.north_azimuth_deg == 23
    assert [(p.x, p.y) for p in site.parcel_polygon] == _BOX


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"{}",
        b'{"parcel_polygon":[]}',
        b'{"lat_deg":999}',
        b'{"type":"Feature","geometry":{"type":"Polygon","coordinates":[[[0,0],[1,1]]]}}',
    ],
)
def test_ingest_site_refusal(bad):
    api = _ingest_api()
    refusal = api.ingest_site(bad)
    assert refusal.code is RefusalCode.INVALID_SITE and refusal.reason
    assert refusal.status is contracts.SearchStatus.NEEDS_INPUT


def test_ingest_genplan_house():
    api = _ingest_api()
    svg = Path("tests/fixtures/simple_house.svg").read_bytes()
    plan = api.ingest_plan(svg, InputFormat.GENPLAN_SVG_PX, _DETAIL)
    assert plan.contour_shape is ContourShape.RECTANGLE
    assert len(plan.walls) == 4
    assert sorted(o.width_m for o in plan.openings) == pytest.approx([0.9, 1, 1.2, 1.5, 2])
    assert plan.scale_origin is ScaleOrigin.DOOR_090_CALIBRATED
    assert plan.openings[0].is_main_entrance
    assert plan.walls[0].wall_id == plan.openings[0].wall_id
    assert plan.walls[0].start.y == plan.walls[0].end.y == 0


def _ingest_svg(strips, arcs=""):
    rects = "".join(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#000000"/>' for x, y, w, h in strips
    )
    return f"<svg>{rects}{arcs}</svg>".encode()


def test_ingest_svg_door_arcs_and_partition():
    api = _ingest_api()
    strips = [
        (0, 0, 45, 5),
        (50, 0, 50, 5),
        *_INGEST_SIDES,
        (32, 55, 30, 5),
        (71, 55, 29, 5),
        (46, 3, 2, 27),
    ]
    arcs = '<path d="M20,55 A12,12,0,0,1,32,43"/><path d="M71,55 A9,9,0,0,1,62,46"/>'
    detail = api.ingest_plan_input(_ingest_svg(strips, arcs), InputFormat.GENPLAN_SVG_PX, _DETAIL)
    assert len(detail.door_opening_ids) == 2
    assert len(detail.plan.forbidden_zones_floor1) == 1
    assert sorted(o.width_m for o in detail.plan.openings) == pytest.approx([0.5, 0.9, 1.2])
    assert detail.plan.openings[0].width_m == pytest.approx(0.9)
    assert len(detail.warnings) == 1


def test_ingest_open_court():
    api = _ingest_api()
    strips = [
        (0, 0, 45, 4),
        (51, 0, 49, 4),
        (0, 0, 4, 80),
        (96, 0, 4, 80),
        (41, 0, 4, 44),
        (51, 0, 4, 44),
        (41, 40, 14, 4),
        (0, 76, 30, 4),
        (39, 76, 61, 4),
    ]
    plan = api.ingest_plan(_ingest_svg(strips), InputFormat.GENPLAN_SVG_PX, _DETAIL)
    assert plan.contour_shape is ContourShape.U_SHAPE
    assert len(plan.walls) == 8 and len(plan.openings) == 1
    assert max(w.start.x for w in plan.walls) == pytest.approx(10)
    assert {(4.5, 4), (5.1, 4)} <= {(round(w.start.x, 2), w.start.y) for w in plan.walls}


@pytest.mark.parametrize("encoding", ["PNG", "JPEG"])
def test_ingest_pixels(encoding):
    api = _ingest_api()
    image = Image.new("RGB", (220, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 209, 109), outline="black", width=5)
    draw.rectangle((40, 10, 69, 14), fill="#99ccff")
    draw.rectangle((110, 105, 127, 109), fill="white")
    buf = BytesIO()
    image.save(buf, format=encoding, quality=95)
    payload = buf.getvalue()
    plan = api.ingest_plan(payload, InputFormat.RASTER_PX, _DETAIL)
    assert plan == api.ingest_plan(payload, InputFormat.RASTER_PX, _DETAIL)
    assert len(plan.walls) == 4
    assert sorted(o.width_m for o in plan.openings) == pytest.approx([0.9, 1.5])
    assert max(w.start.x for w in plan.walls) == pytest.approx(10)
    assert max(w.start.y for w in plan.walls) == pytest.approx(5)


@pytest.mark.parametrize(
    ("fmt", "payload"),
    [
        (_METRIC, b"{"),
        (InputFormat.RASTER_PX, b"bad"),
        (InputFormat.RASTER_PX, b"GIF89a"),
        (InputFormat.GENPLAN_SVG_PX, b"<svg>"),
        (InputFormat.GENPLAN_SVG_PX, b"<svg/>"),
        (InputFormat.GENPLAN_SVG_PX, _ingest_svg([(0, 0, 80, 5), (0, 0, 5, 80), (75, 0, 5, 80)])),
        (
            InputFormat.GENPLAN_SVG_PX,
            _ingest_svg([(0, 0, 80, 5), (0, 75, 80, 5), (0, 0, 5, 80), (75, 0, 5, 80)]),
        ),
        (InputFormat.OBJ_3D, b"v 0 0 0"),
        (InputFormat.OBJ_3D, b"f 0 1 2"),
    ],
)
def test_ingest_malformed(fmt, payload):
    api = _ingest_api()
    refusal = api.ingest_plan(payload, fmt, _DETAIL)
    assert refusal.reason.strip()
    _ingest_invalid(refusal, "")


def _ingest_mesh(y_up):
    vertices = []
    records = []
    angle = numpy.pi / 6
    c, s = numpy.cos(angle), numpy.sin(angle)
    faces = [
        [
            (0, 0, 0),
            (2, 0, 0),
            (2, 0, 2.1),
            (3.1, 0, 2.1),
            (3.1, 0, 0),
            (10, 0, 0),
            (10, 0, 3.25),
            (0, 0, 3.25),
        ]
    ]
    for (x, y), (u, v) in zip(_BOX[1:], _BOX[2:] + _BOX[:1], strict=True):
        faces.append([(x, y, 0), (u, v, 0), (u, v, 3.25), (x, y, 3.25)])
    faces.append([(x, y, 0) for x, y in _BOX])
    for face in faces:
        for x, y, z in face:
            a, b = 7 + x * c - y * s, 4 + x * s + y * c
            point = (a, z, -b) if y_up else (a, b, z)
            vertices.append(point)
            records.append("v " + " ".join(map(str, point)))
        records.append("f " + " ".join(map(str, range(-len(face), 0))))
    return "\n".join(records).encode(), numpy.array(vertices[-4:])


@pytest.mark.parametrize("y_up", [True, False])
def test_ingest_mesh_alignment(y_up):
    api = _ingest_api()
    payload, base = _ingest_mesh(y_up)
    plan = api.ingest_plan(payload, InputFormat.OBJ_3D, _DETAIL)
    assert plan.scale_origin is ScaleOrigin.METRIC_NATIVE
    assert plan.wings[0].eave_height_m == pytest.approx(3.25)
    (opening,) = plan.openings
    assert opening.width_m == pytest.approx(1.1) and opening.height_m == pytest.approx(2.1)
    matrix = numpy.array(plan.alignment_transform.matrix)
    source = numpy.column_stack((base, numpy.ones(4)))
    projected = source @ matrix.T
    assert numpy.allclose(projected[:, 2:], [[0, 1]])
    assert numpy.allclose(numpy.linalg.inv(matrix) @ projected.T, source.T)
    expected = {(round(x, 7), round(y, 7)) for x, y in projected[:, :2]}
    assert expected == {(round(w.start.x, 7), round(w.start.y, 7)) for w in plan.walls}
    assert sorted(numpy.ptp(projected[:, :2], axis=0)) == pytest.approx([5, 10])


def test_ingest_decoder_boundary():
    api = _ingest_api()
    decoder = Mock(return_value=numpy.zeros((64, 64), dtype=bool))
    plan = api.ingest_plan(
        b"encoded", InputFormat.RASTER_PX, _DETAIL, api.PlanOptions(raster_decoder=decoder)
    )
    decoder.assert_called_once_with(b"encoded")
    _ingest_invalid(plan, "контур")


def test_ingest_obj_open_shell():
    api = _ingest_api()
    payload, _ = _ingest_mesh(False)
    raw = b"\n".join(payload.splitlines()[:9])
    _ingest_invalid(api.ingest_plan(raw, InputFormat.OBJ_3D, _DETAIL), "контур")


def test_ingest_svg_seam_and_window_hint():
    api = _ingest_api()
    strips = [
        (0, 0, 45, 5),
        (46, 0, 54, 5),
        *_INGEST_SIDES,
        (32, 55, 68, 5),
    ]
    raw = _ingest_svg(strips, '<rect x="15" y="0" width="15" height="5" fill="#99ccff"/>')
    plan = api.ingest_plan(raw, InputFormat.GENPLAN_SVG_PX, _DETAIL, api.PlanOptions(seam_px=2))
    (entrance,) = plan.openings
    assert entrance.width_m == pytest.approx(0.9)
    assert max(w.start.x for w in plan.walls) == pytest.approx(7.5)


@pytest.mark.parametrize(
    "data",
    [
        dict(type="Feature", geometry=dict(type="Polygon", coordinates=[_BOX])),
        dict(parcel_polygon=[dict(x=x, y=y) for x, y in _BOX], lat_deg=91),
        dict(parcel_polygon=[dict(x=i, y=i) for i in range(4)]),
    ],
)
def test_ingest_bad_parcel(data):
    api = _ingest_api()
    assert api.ingest_site(_ingest_bytes(data)).code is RefusalCode.INVALID_SITE


def test_ingest_three_storeys_option():
    api = _ingest_api()
    plan = api.ingest_plan(
        _ingest_bytes(_ingest_house()), _METRIC, _DETAIL, api.PlanOptions(full_storeys=3)
    )
    _ingest_invalid(plan, "этаж")
