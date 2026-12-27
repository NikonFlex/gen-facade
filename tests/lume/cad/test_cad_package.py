"""Приёмка экспорта CAD по реальным байтам файлов."""

import csv
import json
import struct
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree

import pytest

from lume.contracts import enums, geometry, inputs, results
from lume.contracts.base import Transform4x4
from lume.contracts.style_registry import SlotGeometryProbe


def cad_api():
    from lume import cad

    for name in ("export_package", "apply_capacity_predicates", "check_roof_stacks", "trace_wall"):
        if not hasattr(cad, name):
            pytest.fail(f"Нет API lume.cad.{name}")
    return cad


def cad_plan(count=3):
    points = [inputs.Point2D(x=x, y=y) for x, y in [(0, 0), (10, 0), (10, 10), (0, 10)]]
    walls = tuple(
        inputs.WallSegment(wall_id=f"W{i}", wing_id="A", start=p, end=points[(i + 1) % 4])
        for i, p in enumerate(points)
    )
    holes = tuple(
        inputs.PlanOpening(
            opening_id=f"O{i}",
            wall_id=f"W{i // 5}",
            offset_m=1 + 1.8 * (i % 5),
            width_m=1,
            sill_m=0 if i in (1, 2) else 1,
            height_m=2 if i in (1, 2) else 1.5,
            is_main_entrance=i == 1,
        )
        for i in range(count)
    )
    return inputs.PlanIR(
        plan_id="cad",
        input_format=enums.InputFormat.METRIC_JSON,
        mode=enums.PlanMode.WITH_OPENINGS,
        contour_shape=enums.ContourShape.RECTANGLE,
        scale_origin=enums.ScaleOrigin.METRIC_NATIVE,
        building_kind=enums.BuildingKind.COTTAGE,
        wings=(inputs.WingSpec(wing_id="A", full_storeys=1, has_attic=False, eave_height_m=3),),
        walls=walls,
        openings=holes,
        forbidden_zones_floor1=(),
    )


def cad_sheet():
    return results.FacadeSheet(
        sheet_id="AR-01",
        roof_kind=enums.RoofKind.FLAT,
        walls_2d=tuple(
            results.Wall2DRecord(wall_id=f"W{i}", width_m=10, height_m=3) for i in range(4)
        ),
        meshes_3d=(),
        roof_stacks=(),
        biome=enums.PresentationBiome.PINE_FOREST,
        items=tuple(
            results.SheetItemRecord(
                item_id=k, label="Ставни", style_evidence=enums.StyleEvidence.ATTESTED
            )
            for k in ("left", "right")
        ),
        warnings=(),
        removed_decor_reasons=(),
    )


def cad_probe(api, instance="left", item=45):
    return api.InstanceProbe(
        instance_id=instance,
        item_id=item,
        opening_id="O0",
        slot=SlotGeometryProbe(
            left_pier_m=1,
            right_pier_m=0.25,
            required_shutter_m=0.25,
            head_clearance_m=0.5,
            required_head_m=0.5,
            sill_height_m=1,
            required_sill_m=1,
            span_width_m=1,
            required_span_m=1,
        ),
    )


@pytest.mark.parametrize(
    ("item", "field", "reason"),
    [
        (45, "required_shutter_m", "простенка"),
        (39, "required_head_m", "зазора"),
        (42, "required_sill_m", "высоты"),
        (22, "required_span_m", "ширины"),
    ],
)
def test_cad_capacity_by_instance(item, field, reason):
    api = cad_api()
    plan, sheet = cad_plan(), cad_sheet()
    before = plan.model_dump()
    probe = cad_probe(api, "left", item)
    fail = probe.model_copy(update={"slot": probe.slot.model_copy(update={field: 1.1})})
    probes = (fail, cad_probe(api, "right", item))
    updated = api.apply_capacity_predicates(sheet, plan, probes)
    assert updated.items == sheet.items[1:] and len(sheet.items) == 2
    assert len(updated.warnings) == len(updated.removed_decor_reasons) == 1
    for message in (updated.warnings[0].message, updated.removed_decor_reasons[0]):
        assert all(word in message for word in ("left", "O0", reason))
    assert plan.model_dump() == before
    blank = plan.model_copy(update={"mode": enums.PlanMode.BLANK_CUBE})
    assert api.apply_capacity_predicates(sheet, blank, probes) == sheet


@pytest.mark.parametrize(
    "change",
    [{"opening_id": "absent"}, {"instance_id": "unknown"}, {"item_id": 1}, {"opening_id": "O1"}],
)
def test_cad_wrong_probe(change):
    api = cad_api()
    probe = cad_probe(api)
    for probes in [(probe, probe), (probe.model_copy(update=change),)]:
        with pytest.raises(ValueError):
            api.apply_capacity_predicates(cad_sheet(), cad_plan(), probes)


def test_cad_stove_scope():
    api = cad_api()
    kinds = enums.RoofStackKind
    stacks = [
        results.RoofStackRecord(stack_id=f"S{i}", kind=k, height_above_roof_m=h)
        for i, (k, h) in enumerate(
            [
                (kinds.CHIMNEY, 0.5),
                (kinds.CHIMNEY, 2),
                (kinds.VENT_SHAFT, 0.5),
                (kinds.DECOR_BOX, 0.5),
            ]
        )
    ]
    scope = api.StackContext(
        stove_heating=True, combined_roof=True, distance_m=3, projection_height_m=3
    )
    flat = enums.RoofKind.FLAT
    (warning,) = api.check_roof_stacks(flat, stacks, {"S0": scope, "S1": scope})
    assert "S0" in warning.message and "2,0" in warning.message and "5.10" in warning.message
    assert stacks[0].height_above_roof_m == 0.5
    for update in ({"distance_m": 2.99}, {"stove_heating": False}, {"combined_roof": False}):
        assert not api.check_roof_stacks(flat, stacks[:1], {"S0": scope.model_copy(update=update)})
    assert not api.check_roof_stacks(enums.RoofKind.GABLE, stacks, {})
    with pytest.raises(KeyError):
        api.check_roof_stacks(flat, stacks, {})


def cad_scene():
    def translation(x):
        return Transform4x4(matrix=((1, 0, 0, x), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))

    return geometry.SceneIR(
        scene_id="house",
        z_floor0_abs_m=10,
        h_plinth_min_m=0.2,
        plinth_ref_m=0.5,
        wall_terrains=tuple(
            geometry.WallTerrain(wall_id=f"W{i}", z_terrain_m=9.5) for i in range(4)
        ),
        roof_kind=enums.RoofKind.FLAT,
        shading_elements=(),
        ifc_transform=translation(20),
        genplan3d_transform=translation(-5),
    )


def cad_inputs(api, count=3):
    return api.ExportInputs(
        plan=cad_plan(count),
        door_opening_ids={"O1", "O2"},
        terrain_profiles={"W0": ((0, 9.5), (4, 9), (10, 9))},
        wall_thickness_m=0.2,
        roof_triangles=(((0, 0, 3), (10, 0, 3), (10, 10, 3)), ((10, 10, 3), (0, 10, 3), (0, 0, 3))),
        stack_bases={},
        font_bytes=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").read_bytes(),
    )


def test_cad_traces_and_biomes(tmp_path):
    api = cad_api()
    data, sheet, scene = cad_inputs(api), cad_sheet(), cad_scene()
    wall = sheet.walls_2d[0]
    paths = api.trace_wall(wall, scene, data)
    assert paths.plinth == ((0, -0.5), (4, -0.5), (4, -1), (10, -1))
    assert paths.drain[0][1] == 3 and paths.drain[-1][1] == -1
    assert paths.drain[-1][0] > 9.2
    assert not paths.snow_guard
    pitched = scene.model_copy(update={"roof_kind": enums.RoofKind.GABLE})
    guard = api.trace_wall(wall, pitched, data).snow_guard
    assert guard[0][0] < guard[-1][0] and guard[0][1] > 3
    colors = set()
    for biome in enums.PresentationBiome:
        api.export_package(sheet.model_copy(update={"biome": biome}), scene, data, tmp_path)
        root = ElementTree.parse(tmp_path / "facade.svg")
        colors.add(root.find(f".//*[@data-biome='{biome.value}']").attrib["fill"])
    assert len(colors) == 12


@pytest.mark.parametrize("count", [3, 20])
def test_cad_drawing_and_pages(count, tmp_path):
    api = cad_api()
    data = cad_inputs(api, count)
    result = api.export_package(cad_sheet(), cad_scene(), data, tmp_path)
    assert isinstance(result, results.ExportManifest)
    assert result.requires_sheet2 is (count == 20)
    assert result.embedded_gost_font == "DejaVuSans"
    assert (result.margin_left_mm, result.margin_other_mm) == (20, 5)
    assert (result.stamp_width_mm, result.stamp_height_mm) == (185, 40)
    expected = set(results.REQUIRED_EXPORT_ARTIFACTS)
    assert (
        set(result.artifacts)
        == expected
        == {p.name for p in tmp_path.iterdir() if p.stat().st_size}
    )
    root = ElementTree.parse(tmp_path / "facade.svg").getroot()
    assert (root.attrib["width"], root.attrib["height"]) == ("420mm", "297mm")
    views = root.findall(".//*[@data-wall]")
    assert [v.attrib["data-wall"] for v in views] == [w.wall_id for w in data.plan.walls]
    for view in views:
        labels = " ".join(view.itertext())
        assert "0.000" in labels and "+3.000" in labels and "±" not in labels
    assert "разрез" not in "".join(root.itertext()).lower()
    assert len(root.findall(".//*[@data-opening]")) == count
    for name, box in [("frame", (20, 5, 395, 287)), ("stamp", (230, 252, 185, 40))]:
        rect = root.find(f".//*[@id='{name}']")
        assert tuple(float(rect.attrib[k]) for k in ("x", "y", "width", "height")) == box
    cad_assert_pdf(tmp_path, count)


def cad_assert_pdf(folder, count):
    import pdfplumber

    raw = (folder / "ar_sheet.pdf").read_bytes()
    assert b"/FontFile2" in raw
    with pdfplumber.open(folder / "ar_sheet.pdf") as pdf:
        assert len(pdf.pages) == (2 if count == 20 else 1)
        for page in pdf.pages:
            assert (page.width, page.height) == pytest.approx(
                (420 * 72 / 25.4, 297 * 72 / 25.4), abs=0.01
            )
            assert not page.images
            assert len(page.lines + page.rects + page.curves) > 4
        text = pdf.pages[0].extract_text()
        assert text.count("Фасад ") == 4 and "разрез" not in text.lower()
        assert "Ведомость" in pdf.pages[-1].extract_text()
        if count == 20:
            assert "Ведомость" not in text and "O19" in pdf.pages[1].extract_text()


def test_cad_exchange_coordinates(tmp_path):
    api = cad_api()
    data, scene = cad_inputs(api), cad_scene()
    api.export_package(cad_sheet(), scene, data, tmp_path)
    exchange = results.GenPlan3DExchange.model_validate_json(
        (tmp_path / "genplan3d_exchange.json").read_bytes()
    )
    assert exchange.source_sheet_id == "AR-01" and exchange.openings_count == 3
    assert exchange.ifc_transform == scene.ifc_transform
    rows = json.loads((tmp_path / "openings_instances.json").read_bytes())
    assert [r["opening_id"] for r in rows] == ["O0", "O1", "O2"]
    assert rows[0]["ifc_origin"] == [21, 0, 1] and rows[0]["genplan3d_origin"] == [-4, 0, 1]
    assert [r["kind"] for r in rows] == ["window", "door", "door"]
    csv_rows = list(csv.DictReader((tmp_path / "schedule.csv").read_text().splitlines()))
    for source, row, record in zip(data.plan.openings, rows, csv_rows, strict=True):
        assert row["opening_id"] == record["opening_id"] == source.opening_id
        for key in ("offset_m", "width_m", "height_m", "sill_m"):
            assert float(record[key]) == row[key] == getattr(source, key)


def test_cad_mesh_and_bim(tmp_path):
    api = cad_api()
    stack = results.RoofStackRecord(
        stack_id="vent", kind=enums.RoofStackKind.VENT_SHAFT, height_above_roof_m=0.5
    )
    sheet = cad_sheet().model_copy(update={"roof_stacks": (stack,)})
    data = cad_inputs(api).model_copy(update={"stack_bases": {"vent": (5, 5, 3)}})
    api.export_package(sheet, cad_scene(), data, tmp_path)
    ifc = (tmp_path / "model.ifc").read_text()
    assert "IFC4" in ifc and ifc.count("IFCWALL(") == 4
    assert ifc.count("IFCDOOR(") == 2 and ifc.count("IFCWINDOW(") == 1
    for entity in ("IFCOPENINGELEMENT", "IFCRELVOIDSELEMENT", "IFCRELFILLSELEMENT"):
        assert ifc.count(entity + "(") == 3
    obj = (tmp_path / "mesh.obj").read_text()
    glb = (tmp_path / "mesh.glb").read_bytes()
    assert struct.unpack_from("<4sII", glb) == (b"glTF", 2, len(glb))
    size = struct.unpack_from("<I", glb, 12)[0]
    doc = json.loads(glb[20 : 20 + size])
    names = {m["name"] for m in doc["meshes"]}
    dxf = (tmp_path / "drawing.dxf").read_text().splitlines()
    for name in ("W0", "O0", "O1", "O2", "vent"):
        assert name in names and f"o {name}\n" in obj and name in dxf
    assert "3DFACE" in dxf and obj.count("\nf ") > 48
    assert max(float(s.split()[3]) for s in obj.splitlines() if s.startswith("v ")) == 3.5


def test_cad_invalid_export(tmp_path):
    api = cad_api()
    data = cad_inputs(api)
    for change in (
        {"door_opening_ids": set()},
        {"door_opening_ids": {"O1", "bad"}},
        {"terrain_profiles": {"W0": ((0, 10), (10, 9))}},
        {"terrain_profiles": {"W0": ((4, 9), (2, 9))}},
        {"font_bytes": b"broken"},
    ):
        with pytest.raises(ValueError):
            api.export_package(cad_sheet(), cad_scene(), data.model_copy(update=change), tmp_path)
    plan = data.plan
    for invalid in (
        plan.openings * 2,
        (plan.openings[0].model_copy(update={"offset_m": 11}), *plan.openings[1:]),
    ):
        with pytest.raises(ValueError):
            api.export_package(
                cad_sheet(),
                cad_scene(),
                data.model_copy(update={"plan": plan.model_copy(update={"openings": invalid})}),
                tmp_path,
            )
    assert not list(tmp_path.iterdir())


def test_cad_reject_inconsistent_geometry(tmp_path):
    api = cad_api()
    data, sheet = cad_inputs(api), cad_sheet()
    for change in (
        {"walls_2d": sheet.walls_2d[:-1]},
        {"roof_kind": enums.RoofKind.HIP},
        {"sheet_id": "😀"},
        {"walls_2d": sheet.walls_2d * 2},
    ):
        with pytest.raises(ValueError):
            api.export_package(sheet.model_copy(update=change), cad_scene(), data, tmp_path)
    assert not list(tmp_path.iterdir())


def test_cad_no_holes_and_slopes(tmp_path):
    api = cad_api()
    data, sheet, scene = cad_inputs(api), cad_sheet(), cad_scene()
    change = {"roof_kind": enums.RoofKind.GABLE}
    data = data.model_copy(
        update={
            "plan": cad_plan(0),
            "door_opening_ids": frozenset(),
            "terrain_profiles": {},
            "roof_triangles": (((0, 0, 3), (10, 0, 3), (5, 5, 5)),),
        }
    )
    api.export_package(
        sheet.model_copy(update=change), scene.model_copy(update=change), data, tmp_path / "pitched"
    )
    root = ElementTree.parse(tmp_path / "pitched/facade.svg")
    assert "+5.000" in "".join(root.getroot().itertext())
    assert json.loads((tmp_path / "pitched/openings_instances.json").read_bytes()) == []


def test_cad_empty_write_refused(tmp_path, monkeypatch):
    api = cad_api()
    data = cad_inputs(api)

    def cad_empty_write(self, content):
        return self.write_text("") if content else 0

    monkeypatch.setattr(Path, "write_bytes", cad_empty_write)
    with pytest.raises(OSError):
        api.export_package(cad_sheet(), cad_scene(), data, tmp_path)


def cad_gable(api):
    a, b, c, d = (0, 0, 3), (10, 0, 3), (10, 10, 3), (0, 10, 3)
    left, right = (0, 5, 5), (10, 5, 5)
    triangles = ((a, b, right), (a, right, left), (left, right, c), (left, c, d))
    change = {"roof_kind": enums.RoofKind.GABLE}
    return (
        cad_sheet().model_copy(update=change),
        cad_scene().model_copy(update=change),
        cad_inputs(api).model_copy(update={"roof_triangles": triangles}),
    )


def test_cad_roof_outline_without_tessellation(tmp_path):
    api = cad_api()
    api.export_package(*cad_gable(api), tmp_path)
    root = ElementTree.parse(tmp_path / "facade.svg")
    for wall in ("W0", "W2"):
        group = root.find(f".//*[@data-wall='{wall}']")
        roof = group.find("./{*}polyline[@data-roof]")
        points = [tuple(map(float, p.split(","))) for p in roof.attrib["points"].split()]
        assert points[0] == points[-1]
        assert len({x for x, y in points}) == len({y for x, y in points}) == 2
        for line in group.findall("./{*}polyline"):
            path = [tuple(map(float, p.split(","))) for p in line.attrib["points"].split()]
            assert not any(abs(x - u) > 50 and abs(y - v) > 10 for (x, y), (u, v) in pairwise(path))
    import pdfplumber

    with pdfplumber.open(tmp_path / "ar_sheet.pdf") as doc:
        for curve in doc.pages[0].curves:
            assert not any(
                abs(x - u) > 300 and abs(y - v) > 30 for (x, y), (u, v) in pairwise(curve["pts"])
            )
