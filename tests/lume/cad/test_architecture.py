"""Приёмка архитектурного комплекта и исходные сцены для визуальной проверки."""

import json
import struct
from xml.etree import ElementTree

import pytest
from test_cad_package import cad_inputs, cad_scene, cad_sheet

from lume.contracts import detailing, enums, inputs, results, yard
from lume.contracts.style_palettes import get_style_rule


def points(*coords):
    return tuple(inputs.Point2D(x=x, y=y) for x, y in coords)


def rect(x, y, w, h):
    return points((x, y), (x + w, y), (x + w, y + h), (x, y + h))


def lot():
    trees = tuple(
        inputs.TreeObstacle(
            tree_id=k.value,
            position=inputs.Point2D(x=-3, y=i * 6),
            height_m=5,
            crown_radius_m=1.6,
            foliage_kind=k,
            tau_tree=0.4,
        )
        for i, k in enumerate(enums.FoliageKind)
    )
    parcel = rect(-6, -6, 23, 24)
    neighbor = inputs.NeighborMassing(
        neighbor_id="B", footprint=rect(19, 3, 6, 6), h_min_m=3, h_max_m=6
    )
    return inputs.SiteIR(
        site_id="lot",
        provenance=enums.SiteProvenance.GEOJSON_EXPLICIT,
        parcel_polygon=parcel,
        street_red_line=parcel[:2],
        fence_segments=(*parcel, parcel[0]),
        street_setback_m=4,
        neighbor_setback_m=2,
        lat_deg=55,
        lon_deg=37,
        north_azimuth_deg=20,
        terrain_samples=(),
        neighbors=(neighbor,),
        trees=trees,
        view_zones=(),
    )


def garden(slope):
    site = lot()
    option = yard.YardOptionMetrics(
        option_id="A",
        placement_side=yard.YardPlacementSide.REAR,
        direct_sun_pct=74,
        path_length_m=12.5,
        street_visibility_pct=13,
        window_view_pct=91,
    )
    mode = yard.TerrainMode.TERRACED_SLOPE if slope else yard.TerrainMode.FLAT
    return yard.YardLayout(
        yard_id="garden",
        site=site,
        parcel_shape=yard.ParcelShapeKind.RECTANGLE,
        terrain_mode=mode,
        slope_drop_m=slope,
        house_footprint_m=rect(0, 0, 10, 10),
        features=features(),
        candidates=(option,),
        chosen_option_id="A",
        priority=yard.YardPriority.SUN,
    )


def features():
    boxes = [
        (2, 12, 6, 4),
        (2.6, -6, 1.3, 6),
        (-0.6, -0.6, 11.2, 11.2),
        (11, -6, 4, 4),
        (11, -2, 4, 5),
        (-5, 12, 5, 4),
        (12, 4, 3, 5),
        (11, 12, 4, 4),
        (-6, 11, 23, 0.25),
        (4, 10, 2, 2),
        (11, -6, 4, 0.2),
        (2.6, -6, 1.3, 0.2),
    ]
    return tuple(
        yard.YardFeature(
            feature_id=k.value,
            kind=k,
            polygon_m=rect(*b),
            elevation_z_m=-0.5,
            material=enums.MaterialKind.CONCRETE,
        )
        for k, b in zip(yard.YardZoneKind, boxes, strict=True)
    )


def roof(k):
    a, b, c, d = (-0.4, -0.4, 3), (10.4, -0.4, 3), (10.4, 10.4, 3), (-0.4, 10.4, 3)
    if k is enums.RoofKind.FLAT:
        return ((a, b, c), (a, c, d))
    if k is enums.RoofKind.SHED:
        return ((a, b, (*c[:2], 5)), (a, (*c[:2], 5), (*d[:2], 5)))
    inset = {enums.RoofKind.HIP: 3, enums.RoofKind.HALF_HIP: 1}
    x = inset[k] if k in inset else -0.4
    left, r = (x, 5, 5.5), (10 - x, 5, 5.5)
    ends = ((b, c, r), (d, a, left)) if x > 0 else ()
    if k is enums.RoofKind.MANSARD:
        u, v = (-0.4, 1, 4.7), (10.4, 1, 4.7)
        return ((a, b, u), (u, b, v), (u, v, left), (left, v, r), (left, r, c), (c, d, left))
    return ((a, b, r), (a, r, left), (left, r, c), (c, d, left), *ends)


def opening(i, h, r):
    door = i in (1, 2) or i >= 10
    kind = list(detailing.DoorKind)[(i - 1) % 5] if door else None
    return detailing.OpeningDetail(
        opening_id=h.opening_id,
        wall_id=h.wall_id,
        shape=list(enums.OpeningShape)[i % 8],
        is_door=door,
        door_kind=kind,
        sash_count=2,
        muntin_cols=2,
        muntin_rows=3,
        has_transom=i % 2 == 0,
        has_sidelights=i == 1,
        frame_width_m=0.06,
        frame_color=r.frame_color,
        trim_kind=list(detailing.TrimKind)[i % 6],
        casing_width_m=0.09,
        sill_projection_m=0.15,
        sill_thickness_m=0.06,
        shutter_kind=list(detailing.ShutterKind)[i % 4],
        shutter_leaf_width_m=0.27,
        pediment_kind=list(detailing.PedimentKind)[i % 5],
        pediment_rise_m=0.25,
        trim_color=r.trim_color,
        shutter_color=r.shutter_color,
    )


def ornaments(r):
    for i, k in enumerate(detailing.DecorElementKind):
        box = rect(0.04, 0, 0.26, 3)
        if k is detailing.DecorElementKind.TIMBER_BRACE:
            box = points((0.28, 0.1), (0.42, 0.1), (0.95, 2.7), (0.81, 2.7))
        elif i in (3, 5, 6, 9):
            box = rect(0, 2.82, 10, 0.16)
        yield detailing.DecorPlacement(
            decor_id=k.value,
            catalog_item_id=45,
            wall_id=f"W{i % 4}",
            kind=k,
            polygon_m=box,
            projection_m=0.1,
            material=r.palette.secondary_material,
            color=r.palette.secondary_color,
            style_evidence=enums.StyleEvidence.ATTESTED,
        )


def attachments(r):
    for i, k in enumerate(detailing.AttachedKind):
        floor = 3.1 if i >= 5 else 0
        yield detailing.AttachedVolume(
            volume_id=k.value,
            kind=k,
            wall_id=f"W{i % 4}",
            offset_m=2.3 if i < 4 else 6,
            width_m=2,
            depth_m=1.4,
            floor_z_m=floor,
            top_z_m=floor + (1.5 if i >= 5 else 2.7),
            roof_kind=r.preferred_roofs[0],
            step_count=4 if not i else 0,
            column_kind=list(detailing.ColumnKind)[(i + 3) % 6],
            column_count=2,
            railing_kind=list(detailing.RailingKind)[(i + 1) % 6],
            railing_height_m=0.85,
            primary_color=r.palette.primary_color,
            trim_color=r.trim_color,
        )


def surfaces(r, plan):
    zones = tuple(
        detailing.WallFinishZone(
            zone_id=w.wall_id,
            wall_id=w.wall_id,
            role=detailing.WallZoneRole.GROUND_STOREY,
            polygon_m=rect(0, 0, 10, 3),
            color=r.palette.primary_color,
            material=r.palette.primary_material,
            pitch_m=0.14,
            corner_phase_m=0.07,
            orientation=r.texture.orientation,
        )
        for w in plan.walls
    )
    stack = detailing.StackPlacement3D(
        stack_id="flue",
        kind=enums.RoofStackKind.CHIMNEY,
        center_xy_m=inputs.Point2D(x=3, y=4),
        base_z_m=5,
        width_m=0.6,
        depth_m=0.4,
        height_above_roof_m=1.4,
        material=enums.MaterialKind.BRICK,
        color=r.plinth_color,
    )
    return zones, stack


def details(plan, profile, all_parts):
    r = get_style_rule(profile)
    zones, stack = surfaces(r, plan)
    decor = tuple(d for d in ornaments(r) if all_parts or d.kind in r.decor_kinds)
    volumes = tuple(attachments(r))
    return detailing.FacadeDetailPlan(
        house_id="house",
        style_profile_id=profile,
        style_label=r.label,
        roof_material=r.roof_material,
        roof_color=r.roof_color,
        plinth_color=r.plinth_color,
        plinth_material=r.plinth_material,
        finish_zones=zones,
        opening_details=tuple(opening(i, h, r) for i, h in enumerate(plan.openings)),
        decor_placements=decor,
        attached_volumes=volumes if all_parts else volumes[:1],
        roof_stacks_3d=(stack,),
        removed_decor=(),
    )


def example(profile, k, mode, all_parts=False):
    from lume import cad

    assert hasattr(cad, "render_site_plan_svg"), "missing site renderer"
    data = cad_inputs(cad, 15 if all_parts else 10)
    detail = details(data.plan, profile, all_parts)
    doors = frozenset(h.opening_id for h in detail.opening_details if h.is_door)
    change = {"roof_kind": k}
    sheet = cad_sheet().model_copy(update=change)
    scene = cad_scene().model_copy(update=change)
    return (
        sheet,
        scene,
        data.model_copy(
            update=dict(
                details=detail,
                yard=garden(2 if profile == 8 else 0),
                roof_triangles=roof(k),
                lighting_mode=mode,
                door_opening_ids=doors,
            )
        ),
    )


def test_color_and_hatch():
    import shapely

    from lume.cad import hatches, palette

    color = inputs.OklchColor(lightness=0.627955, chroma=0.257683, hue_deg=29.2339)
    assert palette.srgb(color) == "#ff0000"
    assert palette.srgb(color.model_copy(update={"lightness": 0, "chroma": 0})) == "#000000"
    shape = shapely.Polygon([(0, 0), (2, 0), (1, 1)])
    for m in enums.MaterialKind:
        for direction in enums.TextureOrientation:
            lines = list(hatches.lines(shape, m, (0.2, direction, 0.03)))
            if m in (enums.MaterialKind.BRICK, enums.MaterialKind.LOG):
                assert len(lines) > 5
            assert all(shape.buffer(1e-8).covers(line) for line in lines)


def tags(path):
    root = ElementTree.parse(path)
    for el in root.iter():
        if el.tag.split("}")[-1] in (
            "polyline",
            "polygon",
            "path",
            "rect",
            "text",
            "line",
            "circle",
        ):
            assert all(el.attrib[key] for key in ("data-element-id", "data-kind", "data-material"))
    return {el.attrib["data-kind"] for el in root.findall(".//*[@data-kind]")}


@pytest.mark.parametrize("kind", list(enums.RoofKind))
def test_facades(kind, tmp_path):
    from lume import cad

    sheet, scene, data = example(15, kind, "evening", True)
    result = cad.export_package(sheet, scene, data, tmp_path)
    assert set(result.artifacts) == set(results.REQUIRED_EXPORT_ARTIFACTS) | {"site_plan.svg"}
    kinds = tags(tmp_path / "facade.svg")
    expected = "frame glass hatch cap flashing drain fascia axis step".split()
    assert set(expected) <= kinds
    assert {k.value for k in detailing.DecorElementKind} <= kinds
    assert {k.value for k in detailing.AttachedKind} <= kinds
    tree = ElementTree.parse(tmp_path / "facade.svg")
    if kind is not enums.RoofKind.FLAT:
        assert tree.findall(".//*[@data-roof-face]") and "snow_guard" in kinds
    if kind is enums.RoofKind.GABLE:
        assert tree.findall(".//*[@data-ridge]") and "gable" in kinds
    assert "+6.400" in "".join(tree.getroot().itertext())
    assert len(tree.findall(".//*[@data-opening]")) == 15
    assert (tmp_path / "ar_sheet.pdf").read_bytes().count(b" l\n") > 1000


@pytest.mark.parametrize("mode", ["day", "night"])
def test_scene(mode, tmp_path):
    from lume import cad

    sheet, scene, data = example(8, enums.RoofKind.GABLE, mode)
    cad.export_package(sheet, scene, data, tmp_path)
    raw = (tmp_path / "mesh.glb").read_bytes()
    doc = json.loads(raw[20 : 20 + struct.unpack_from("<I", raw, 12)[0]])
    names = {node["name"] for node in doc["nodes"]}
    assert len(names) == len(doc["nodes"])
    assert {
        "wall:W0",
        "roof:main:0",
        "opening:O0",
        "stack:flue",
        "attached:porch",
        "yard:patio",
        "tree:conifer",
        "yard:terrain",
    } <= names
    assert all("COLOR_0" in m["primitives"][0]["attributes"] for m in doc["meshes"])
    assert "yard:patio" in (tmp_path / "mesh.obj").read_text()
    assert "420\n" in (tmp_path / "drawing.dxf").read_text()
    assert "IFCCOLOURRGB" in (tmp_path / "model.ifc").read_text()
    assert ("light" in tags(tmp_path / "facade.svg")) == (mode != "day")
    assert {"patio", "walkway", "deciduous", "conifer", "fence"} <= tags(tmp_path / "site_plan.svg")
    svg = cad.render_site_plan_svg(data.yard, data.plan, sheet, data.details).decode()
    assert all(s in svg for s in ("74", "12.5", "13", "91", "солнце", "обзор"))


def test_separate_inputs(tmp_path):
    from lume import cad

    sheet, scene, data = example(9, enums.RoofKind.HIP, "day")
    for field in ("details", "yard"):
        single = data.model_copy(update={field: None})
        result = cad.export_package(sheet, scene, single, tmp_path / field)
        assert ("site_plan.svg" in result.artifacts) == (field == "details")
    for kind in enums.RoofKind:
        view = sheet.model_copy(update={"roof_kind": kind})
        assert b"<svg" in cad.render_site_plan_svg(data.yard, data.plan, view)


def test_levels_and_relief(tmp_path):
    from lume import cad

    sheet, scene, data = example(9, enums.RoofKind.GABLE, "night")
    w = data.plan.wings[0].model_copy(update=dict(full_storeys=2))
    plan = data.plan.model_copy(update=dict(wings=(w,)))
    samples = tuple(
        inputs.Point3D(x=x, y=y, z=10 - y * 0.05) for x, y in [(0, 0), (10, 0), (0, 10)]
    )
    site = data.yard.site.model_copy(update=dict(terrain_samples=samples))
    layout = data.yard.model_copy(
        update=dict(site=site, terrain_mode=yard.TerrainMode.GENTLE_SLOPE, slope_drop_m=1)
    )
    updated = data.model_copy(update=dict(plan=plan, yard=layout))
    cad.export_package(sheet, scene, updated, tmp_path)
    assert "+1.500" in (tmp_path / "facade.svg").read_text()
    assert "light" in tags(tmp_path / "site_plan.svg")
    with pytest.raises(ValueError):
        cad.ExportInputs.model_validate({**data.model_dump(), "lighting_mode": "dawn"})
