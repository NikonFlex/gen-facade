"""gf#885 — реальные грани, отметки и обратная сборка через позиции решётки."""

import csv
import json
import math
from enum import StrEnum
from itertools import groupby
from pathlib import Path

import numpy
import pytest

from lume import contracts


def _geometry_api():
    from lume import geometry

    for symbol in ("build_scene", "build_candidate_lattice", "decode_openings"):
        if not hasattr(geometry, symbol):
            pytest.fail(f"gf#885 отсутствует lume.geometry.{symbol}")
    return geometry


def _geometry_bundle():
    fixture = Path(__file__).parents[1] / "fixtures/contracts/valid_bundle.json"
    return json.loads(fixture.read_text(encoding="utf-8"))


def _geometry_house():
    return contracts.HouseSpec.model_validate(_geometry_bundle()["HouseSpec"])


def _geometry_site(samples=()):
    raw = _geometry_bundle()["SiteIR"]
    raw["terrain_samples"] = [dict(x=x, y=y, z=z) for x, y, z in samples]
    if not samples:
        raw["provenance"] = contracts.SiteProvenance.ASSUMED_FLAT_FREE
    return contracts.SiteIR.model_validate(raw)


def _geometry_rect(wing, x, length, span):
    corners = [(x, 0), (x + length, 0), (x + length, span), (x, span)]
    return [
        contracts.WallSegment(
            wall_id=f"{wing}{index}",
            wing_id=wing,
            start=contracts.Point2D(x=a, y=b),
            end=contracts.Point2D(x=c, y=d),
        )
        for index, (a, b) in enumerate(corners)
        for c, d in [corners[(index + 1) % 4]]
    ]


def _geometry_plan(openings=(), *, mixed=False, length=10, span=6):
    raw = _geometry_bundle()["PlanIR"]
    wings = [dict(wing_id="A", full_storeys=2, has_attic=True, eave_height_m=6)]
    walls = _geometry_rect("A", 0, length, span)
    if mixed:
        wings.append(dict(wing_id="B", full_storeys=1, has_attic=False, eave_height_m=3))
        walls.extend(_geometry_rect("B", length, 5, 4))
    raw.update(
        walls=walls,
        wings=wings,
        mode=contracts.PlanMode.WITH_OPENINGS if openings else contracts.PlanMode.BLANK_CUBE,
        contour_shape=contracts.ContourShape.L_SHAPE if mixed else contracts.ContourShape.RECTANGLE,
        openings=openings,
        forbidden_zones_floor1=[],
    )
    return contracts.PlanIR.model_validate(raw)


def _geometry_changed(value, **fields):
    return type(value).model_validate({**value.model_dump(), **fields})


def _geometry_window(key, center, width=0.2, head=2.1):
    return contracts.PlanOpening(
        opening_id=str(key),
        wall_id="A0",
        offset_m=center - width / 2,
        width_m=width,
        height_m=head - 0.9,
        sill_m=0.9,
        is_main_entrance=False,
    )


def _geometry_lattice(api, plan, **options):
    house = _geometry_house()
    built = api.build_scene(plan, _geometry_site(), house)
    return api.build_candidate_lattice(plan, built.scene, house, api.LatticeOptions(**options))


@pytest.mark.parametrize("base", [0.0, 100.0, -4.7])
def test_geometry_floor_transforms_and_reference(base):
    api = _geometry_api()
    args = api.SceneOptions(h_plinth_min_m=0.3, plinth_ref_m=0.65)
    site = _geometry_site([(2, 1, base)])
    built = api.build_scene(_geometry_plan(), site, _geometry_house(), args)
    scene = built.scene
    assert isinstance(scene, contracts.SceneIR)
    assert scene.z_floor0_abs_m == pytest.approx(base + 0.3)
    assert scene.h_plinth_min_m == 0.3 and scene.plinth_ref_m == 0.65
    assert {t.z_terrain_m for t in scene.wall_terrains} == {base}
    local = [1.5, 2.3, 0.72, 1]
    absolute = [1.5, 2.3, base + 1.02, 1]
    for transform, target in [(scene.ifc_transform, absolute), (scene.genplan3d_transform, local)]:
        matrix = numpy.array(transform.matrix)
        assert matrix @ local == pytest.approx(target)
        assert numpy.linalg.inv(matrix) @ target == pytest.approx(local)
    legacy_y = contracts.legacy_y_from_floor0(local[2], scene.plinth_ref_m)
    assert legacy_y == pytest.approx(1.37)
    assert api.floor0_from_legacy_y(legacy_y, scene.plinth_ref_m) == pytest.approx(local[2])


def test_geometry_wall_profile_interior_maximum():
    api = _geometry_api()
    samples = [(0, 0, 98), (4, 0, 101.0032), (10, 0, 99), (10, 6, 97), (0, 6, 97)]
    plan, house = _geometry_plan(), _geometry_house()
    built = api.build_scene(plan, _geometry_site(samples), house)
    assert built == api.build_scene(plan, _geometry_site(reversed(samples)), house)
    scene = built.scene
    assert scene.z_floor0_abs_m == pytest.approx(101.454, abs=1e-10)
    summary = {t.wall_id: t.z_terrain_m for t in scene.wall_terrains}
    assert summary["A0"] == 101.0032 and summary["A1"] == 99
    profiles = {p.wall_id: p for p in built.profiles}
    assert profiles.keys() == summary.keys()
    for key, profile in profiles.items():
        assert summary[key] == max(z for _, z in profile.knots)
        assert scene.z_floor0_abs_m - summary[key] >= scene.h_plinth_min_m
    assert profiles["A0"].at(2) == pytest.approx(99.5016)
    assert profiles["A0"].at(10) == 99
    with pytest.raises(ValueError):
        profiles["A0"].at(-0.1)
    wall = [s for s in built.surfaces if s.wall_id == "A0" and s.kind is api.SurfaceKind.WALL]
    assert (4000, 0, -451) in {v for s in wall for v in s.vertices_mm}
    assert (0, 0, -3454) in {v for s in wall for v in s.vertices_mm}


def test_geometry_rejects_ambiguous_inputs():
    api = _geometry_api()
    plan, site, house = _geometry_plan(), _geometry_site(), _geometry_house()
    wrong_site = _geometry_changed(site, provenance=contracts.SiteProvenance.GEOJSON_EXPLICIT)
    conflict = _geometry_site([(0, 0, 1), (0, 0, 2)])
    for invalid in [wrong_site, conflict]:
        with pytest.raises(ValueError):
            api.build_scene(plan, invalid, house)
    wall = plan.walls[0]
    zero = _geometry_changed(wall, end=wall.start)
    orphan = _geometry_changed(wall, wing_id="other")
    for walls in [(wall,), (wall, wall), (zero, *plan.walls[1:]), (orphan, *plan.walls[1:]), ()]:
        with pytest.raises(ValueError):
            api.build_scene(_geometry_changed(plan, walls=walls), site, house)
    with pytest.raises(ValueError):
        api.build_scene(plan, site, house, api.SceneOptions(by_wing={"ghost": api.RoofOptions()}))
    with pytest.raises(ValueError):
        api.RoofOptions(kind=contracts.RoofKind.MANSARD, pitch_deg=20, upper_pitch_deg=30)


def _geometry_faces(api, result, kind, wing="A"):
    return [s.vertices_mm for s in result.surfaces if s.wing_id == wing and s.kind is kind]


def _geometry_check_shell(api, built):
    shades = built.scene.shading_elements
    assert len(shades) == len(built.surfaces) == len({s.element_id for s in shades})
    assert {s.element_id for s in shades} == {s.element_id for s in built.surfaces}
    assert all(s.shading_class is contracts.ShadingClass.ENVELOPE for s in shades)
    assert all(s.attenuation_permille == 1000 for s in shades)
    for surface in built.surfaces:
        points = surface.vertices_mm
        assert all(type(v) is int for point in points for v in point)
        assert len(set(points)) == len(points) >= 3
        assert numpy.linalg.matrix_rank(numpy.array(points) - points[0]) >= 2
    for wing, eave in [("A", 6000), ("B", 3000)]:
        walls = _geometry_faces(api, built, api.SurfaceKind.WALL, wing)
        assert {max(z for _, _, z in face) for face in walls} == {eave}
        assert _geometry_faces(api, built, api.SurfaceKind.EAVE, wing)


@pytest.mark.parametrize("slope", [False, True])
@pytest.mark.parametrize(
    ("kind", "metrics"),
    [
        (contracts.RoofKind.GABLE, (2, 2, 9000)),
        (contracts.RoofKind.FLAT, (1, 0, 6000)),
        (contracts.RoofKind.SHED, (1, 3, 12400)),
        (contracts.RoofKind.HIP, (4, 0, 9000)),
        (contracts.RoofKind.HALF_HIP, (4, 2, 9000)),
        (contracts.RoofKind.MANSARD, (4, 2, 8046)),
    ],
)
def test_geometry_roof_surfaces_per_wing(kind, metrics, slope):
    api = _geometry_api()
    count, gables, peak = metrics
    plan = _geometry_plan(mixed=True)
    site = _geometry_site([(0, 0, 9.5), (10, 6, 10.1)]) if slope else _geometry_site()
    roof = api.RoofOptions(kind=kind, pitch_deg=45, overhang_m=0.4, break_fraction=0.5)
    lower = api.RoofOptions(kind=contracts.RoofKind.GABLE, pitch_deg=30, overhang_m=0)
    args = api.SceneOptions(roof=roof, by_wing={"B": lower})
    built = api.build_scene(plan, site, _geometry_house(), args)
    assert built.scene.roof_kind is kind
    assert built.scene.z_floor0_abs_m == pytest.approx(10.55 if slope else 0.45)
    _geometry_check_shell(api, built)
    panels = _geometry_faces(api, built, api.SurfaceKind.ROOF)
    assert len(panels) == count
    assert sum(_geometry_projected_area(f) for f in panels) == pytest.approx(10800 * 6800)
    xyz = {v for face in panels for v in face}
    assert max(z for _, _, z in xyz) == peak
    assert min(y for _, y, _ in xyz) == -400
    assert max(x for x, _, _ in xyz) == 10400
    ends = _geometry_faces(api, built, api.SurfaceKind.GABLE)
    assert len(ends) == gables
    _geometry_roof_features(kind, ends, xyz)
    annex = _geometry_faces(api, built, api.SurfaceKind.ROOF, "B")
    assert len(annex) == 2 and max(z for face in annex for _, _, z in face) == 4155
    assert min(x for face in annex for x, _, _ in face) == 10000
    assert len(_geometry_faces(api, built, api.SurfaceKind.GABLE, "B")) == 2


def _geometry_projected_area(face):
    edges = zip(face, (*face[1:], face[0]), strict=True)
    return abs(sum(x * b - y * a for (x, y, _), (a, b, _) in edges)) / 2


def _geometry_roof_features(kind, ends, xyz):
    if kind is contracts.RoofKind.HALF_HIP:
        assert (1200, 3000, 9000) in xyz
        assert max(z for face in ends for _, _, z in face) == 7800
    if kind is contracts.RoofKind.GABLE:
        assert (0, 3000, 9000) in ends[0] + ends[1]
        assert (-400, -400, 5600) in xyz
    if kind is contracts.RoofKind.HIP:
        assert (3000, 3000, 9000) in xyz
    if kind is contracts.RoofKind.MANSARD:
        assert (-400, 1500, 7500) in xyz
    if kind is contracts.RoofKind.SHED:
        assert (0, 6000, 12000) in {v for face in ends for v in face}


@pytest.mark.parametrize(("span", "expected"), [(3.998, False), (4, True), (4.002, True)])
def test_geometry_attic_clearance_boundary(span, expected):
    api = _geometry_api()
    plan = _geometry_plan(span=span)
    house = _geometry_house()
    options = api.SceneOptions(roof=api.RoofOptions(pitch_deg=45))
    built = api.build_scene(plan, _geometry_site(), house, options)
    assert built.roofs[0].has_attic is expected
    assert built.roofs[0].rise_mm == round(span * 500)
    no_attic = _geometry_changed(house, has_attic=False)
    other = api.build_scene(plan, _geometry_site(), no_attic, options)
    assert not other.roofs[0].has_attic


def test_geometry_rotated_square_hip_has_no_duplicate_apex():
    api = _geometry_api()
    plan = _geometry_plan(length=6)
    walls = []
    for wall in plan.walls:
        start, end = [
            contracts.Point2D(x=0.8 * p.x - 0.6 * p.y, y=0.6 * p.x + 0.8 * p.y)
            for p in (wall.start, wall.end)
        ]
        walls.append(_geometry_changed(wall, start=start, end=end))
    roof = api.RoofOptions(kind=contracts.RoofKind.HIP, pitch_deg=45)
    built = api.build_scene(
        _geometry_changed(plan, walls=walls),
        _geometry_site(),
        _geometry_house(),
        api.SceneOptions(roof=roof),
    )
    faces = _geometry_faces(api, built, api.SurfaceKind.ROOF)
    assert len(faces) == 4
    assert all(len(face) == len(set(face)) == 3 and (600, 4200, 9000) in face for face in faces)


@pytest.mark.parametrize(
    ("centers", "expected"),
    [
        ((1, 5, 9), contracts.RhythmMode.MIRROR),
        ((1, 9.05), contracts.RhythmMode.MIRROR),
        ((1, 1.4, 1.8), contracts.RhythmMode.PERIODIC),
        ((1, 1.399, 1.798), contracts.RhythmMode.FREE),
        ((1.012, 2.337, 4.808), contracts.RhythmMode.FREE),
        ((1, 3, 5.05), contracts.RhythmMode.PERIODIC),
        ((1, 3, 5.2), contracts.RhythmMode.FREE),
    ],
)
def test_geometry_rhythm_before_snapping(centers, expected):
    api = _geometry_api()
    plan = _geometry_plan(tuple(_geometry_window(i, x) for i, x in enumerate(centers)))
    result = _geometry_lattice(api, plan)
    rhythm = next(r for r in result.rhythms if r.wall_id == "A0")
    assert rhythm.rhythm_mode is expected
    assert rhythm.axes_m == tuple(round(x * 20) / 20 for x in centers)
    assert len(result.fixed_openings) == len(centers)


@pytest.mark.parametrize(
    ("head", "delta"),
    [(2.22, 0.1), (1.98, -0.1), (2.15, 0), (2.05, 0), (2.151, 0.05), (1.975, -0.1)],
)
def test_geometry_head_signed_half_even(head, delta):
    api = _geometry_api()
    original = _geometry_window("exact", 3.018, 1.275, head)
    result = _geometry_lattice(api, _geometry_plan([original]))
    (placement,) = result.fixed_openings
    frame = next(f for f in result.slot_frames if f.slot_id == placement.slot_id)
    assert frame.head_m == 2.1
    assert frame.head_residual_m == delta
    assert frame.is_head_exception is (delta != 0)
    assert frame.axis_m == 3 and frame.center_m == pytest.approx(3.018)
    assert frame.point_m == pytest.approx((3.018, 0, (0.9 + head) / 2))
    assert tuple(api.decode_openings(result, [placement])) == (original,)


def test_geometry_shared_axes_normals_and_shapes():
    api = _geometry_api()
    plan = _geometry_plan(mixed=True)
    house = _geometry_house()
    built = api.build_scene(plan, _geometry_site(), house)
    result = api.build_candidate_lattice(plan, built, house)
    assert isinstance(result.lattice, contracts.CandidateLattice)
    frames = {f.slot_id: f for f in result.slot_frames}
    assert len(frames) == len(result.slot_frames) == len(result.lattice.slots)
    assert frames.keys() == {s.slot_id for s in result.lattice.slots}
    east = [f for f in frames.values() if f.wall_id == "A1" and f.axis_m == 3]
    assert {f.storey for f in east} == {1, 2, 3}
    assert {f.head_m for f in east} == {2.1, 5.1, 8.1}
    assert all(f.normal == (1, 0, 0) and f.point_m[:2] == (10, 3) for f in east)
    assert {f.storey for f in frames.values() if f.wall_id == "B0"} == {1}
    assert all(f.axis_m * 20 == pytest.approx(round(f.axis_m * 20)) for f in frames.values())
    slot = result.lattice.slots[0]
    assert len({c.shape for c in slot.candidates}) == len(contracts.OpeningShape) == 8
    assert not any(c.is_mandatory for c in slot.candidates)
    pick = api.Placement(slot_id=slot.slot_id, candidate_id=slot.candidates[0].candidate_id)
    (decoded,) = api.decode_openings(result, [pick])
    assert decoded.width_m == slot.candidates[0].width_m
    assert decoded.offset_m == pytest.approx(frames[slot.slot_id].axis_m - decoded.width_m / 2)
    assert decoded.wall_id == frames[slot.slot_id].wall_id


def test_geometry_pool_cap_after_exact_union_and_position_binding():
    api = _geometry_api()
    sizes = [
        api.ExactSize(width_m=width, height_m=1.332, shape=contracts.OpeningShape.ARCHED)
        for width in (0.717, 0.797, 0.859, 1.031, 1.207)
    ]
    fixed = _geometry_window("plan", 2.173, 1.337)
    plan = _geometry_plan([fixed])
    result = _geometry_lattice(api, plan, exact_sizes=[*sizes, sizes[0]], cap=2)
    (placement,) = result.fixed_openings
    slot = next(s for s in result.lattice.slots if s.slot_id == placement.slot_id)
    pool = slot.candidates
    assert len(pool) == len({c.candidate_id for c in pool}) == 6
    assert all(c.is_mandatory for c in pool)
    assert {(c.width_m, c.height_m, c.shape) for c in pool} == {
        (fixed.width_m, fixed.height_m, contracts.OpeningShape.RECTANGULAR),
        *((s.width_m, s.height_m, s.shape) for s in sizes),
    }
    assert tuple(api.decode_openings(result, [placement])) == (fixed,)
    alternative = next(c for c in pool if c.shape is contracts.OpeningShape.ARCHED)
    (item,) = api.decode_openings(
        result, [_geometry_changed(placement, candidate_id=alternative.candidate_id)]
    )
    assert item.width_m == alternative.width_m and item.height_m == alternative.height_m
    assert item.offset_m == pytest.approx(2.173 - alternative.width_m / 2)
    other = next(s for s in result.lattice.slots if s.slot_id != placement.slot_id)
    with pytest.raises(ValueError):
        api.decode_openings(result, [_geometry_changed(placement, slot_id=other.slot_id)])
    with pytest.raises(ValueError):
        api.decode_openings(result, [placement, placement])


def test_geometry_canonical_hash_covers_frames_and_links():
    api = _geometry_api()
    first = _geometry_window("one", 3.101, 1.317)
    second = _geometry_window("two", 7.212, 0.988)
    plan = _geometry_plan([first, second])
    baseline = _geometry_lattice(api, plan)
    reverse = _geometry_changed(plan, walls=plan.walls[::-1], openings=[second, first])
    assert _geometry_lattice(api, reverse) == baseline
    digest = baseline.lattice.lattice_hash
    assert len(bytes.fromhex(digest)) == 32
    for changed in [
        _geometry_changed(first, offset_m=first.offset_m + 0.000001),
        _geometry_changed(first, opening_id="renamed"),
        _geometry_changed(first, width_m=1.318),
        _geometry_changed(first, is_main_entrance=True),
    ]:
        other = _geometry_lattice(api, _geometry_plan([changed, second]))
        assert other.lattice.lattice_hash != digest
    with pytest.raises(ValueError):
        _geometry_lattice(api, _geometry_plan([first, first]))
    with pytest.raises(ValueError):
        _geometry_lattice(api, _geometry_plan([_geometry_changed(first, wall_id="missing")]))


class _GeometryRecord(StrEnum):
    WINDOW = "window"
    ENTRANCE = "entrance"
    DOOR = "door"


def _geometry_tsv_groups():
    data = Path(__file__).parents[3] / "docs/research/mode2-openings.tsv"
    with data.open(encoding="utf-8") as source:
        rows = csv.DictReader(source, delimiter="\t")
        for _, group in groupby(rows, key=lambda row: (row["house"], row["side"])):
            yield [
                contracts.PlanOpening(
                    opening_id=row["id"],
                    wall_id=f"{row['house']}/{row['side']}",
                    offset_m=float(row["x_m"]),
                    width_m=float(row["width_m"]),
                    sill_m=0.87123 if _GeometryRecord(row["kind"]) is _GeometryRecord.WINDOW else 0,
                    height_m=1.45879,
                    is_main_entrance=_GeometryRecord(row["kind"]) is _GeometryRecord.ENTRANCE,
                )
                for row in group
            ]


def test_geometry_mode2_all_exterior_openings():
    api = _geometry_api()
    expected, decoded = {}, []
    for group in _geometry_tsv_groups():
        expected.update({o.opening_id: o for o in group})
        length = max(o.offset_m + o.width_m for o in group) + 1
        plan = _geometry_plan(group, length=length, span=2)
        source = _geometry_changed(plan.walls[0], wall_id=group[0].wall_id)
        plan = _geometry_changed(plan, walls=[source, *plan.walls[1:]])
        result = _geometry_lattice(api, plan, cap=1)
        assert len(result.fixed_openings) == len(group)
        pairs = {(p.slot_id, p.candidate_id) for p in result.fixed_openings}
        assert pairs == {
            (s.slot_id, c.candidate_id)
            for s in result.lattice.slots
            for c in s.candidates
            if c.is_mandatory
        }
        decoded.extend(api.decode_openings(result, result.fixed_openings[::-1]))
    assert len(decoded) == len({o.opening_id for o in decoded}) == len(expected) == 577
    assert sum(o.sill_m > 0 for o in decoded) == 462
    assert sum(o.sill_m == 0 for o in decoded) == 115
    assert sum(o.is_main_entrance for o in decoded) == 65
    for actual in decoded:
        original = expected[actual.opening_id]
        assert original.wall_id == actual.wall_id
        assert original.is_main_entrance == actual.is_main_entrance
        assert original.sill_m == actual.sill_m and original.height_m == actual.height_m
        assert math.isclose(actual.offset_m, original.offset_m, abs_tol=1e-8, rel_tol=0)
        assert math.isclose(actual.width_m, original.width_m, abs_tol=1e-8, rel_tol=0)


def test_geometry_coincident_axes_and_upper_floor():
    api = _geometry_api()
    ground = _geometry_window("ground", 3, 1)
    upper = _geometry_changed(ground, opening_id="high", sill_m=3.9)
    plan = _geometry_plan([ground, upper])
    built = _geometry_lattice(api, plan)
    assert len(built.fixed_openings) == 2
    frames = {f.slot_id: f for f in built.slot_frames}
    assert {frames[p.slot_id].storey for p in built.fixed_openings} == {1, 2}
    assert set(api.decode_openings(built, built.fixed_openings)) == {ground, upper}
    wrong = _geometry_changed(built.fixed_openings[0], slot_id="unknown")
    with pytest.raises(ValueError):
        api.decode_openings(built, [wrong])


def test_geometry_narrow_and_flat_wing():
    api = _geometry_api()
    plan, house = _geometry_plan(length=1, span=8), _geometry_house()
    options = api.SceneOptions(roof=api.RoofOptions(kind=contracts.RoofKind.FLAT))
    build = api.build_scene(plan, _geometry_site(), house, options)
    grid = api.build_candidate_lattice(plan, build, house, api.LatticeOptions(cap=3))
    assert {f.storey for f in grid.slot_frames} == {1, 2}
    assert all(len(s.candidates) == 3 for s in grid.lattice.slots)
    assert not build.roofs[0].has_attic
    assert {s.wall_id for s in grid.slot_frames} == {w.wall_id for w in plan.walls}
