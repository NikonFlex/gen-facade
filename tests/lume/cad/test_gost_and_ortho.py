"""Приёмка листа А3 по координатам SVG и извлечённому тексту PDF."""

from itertools import pairwise
from math import hypot
from xml.etree import ElementTree

import pdfplumber
import pytest
from test_architecture import points
from test_cad_package import cad_inputs, cad_scene, cad_sheet

from lume import cad
from lume.cad import drawing, model
from lume.contracts import enums, geometry, inputs, results


def wing_house(coords, walls):
    vertices = points(*coords, coords[0])
    segments, records, terrains = [], [], []
    for i, (a, b) in enumerate(pairwise(vertices)):
        key = f"W{i}"
        segments.append(inputs.WallSegment(wall_id=key, wing_id="A", start=a, end=b))
        width = hypot(b.x - a.x, b.y - a.y)
        records.append(results.Wall2DRecord(wall_id=key, width_m=width, height_m=3))
        terrains.append(geometry.WallTerrain(wall_id=key, z_terrain_m=9.5))
    data = cad_inputs(cad)
    holes = tuple(
        h.model_copy(update=dict(wall_id=f"W{w}", offset_m=1.0))
        for h, w in zip(data.plan.openings, walls, strict=True)
    )
    plan = data.plan.model_copy(
        update=dict(walls=tuple(segments), openings=holes, contour_shape=enums.ContourShape.COMPLEX)
    )
    kind = enums.RoofKind.GABLE
    sheet = cad_sheet().model_copy(update=dict(walls_2d=tuple(records), roof_kind=kind))
    scene = cad_scene().model_copy(update=dict(wall_terrains=tuple(terrains), roof_kind=kind))
    return sheet, scene, data.model_copy(update=dict(plan=plan, terrain_profiles={}))


@pytest.fixture(scope="module")
def wing_export(tmp_path_factory):
    folder = tmp_path_factory.mktemp("wing")
    coords = [(0, 0), (10, 0), (10, 4), (6, 4), (6, 10), (0, 10)]
    sheet, scene, data = wing_house(coords, [2, 4, 0])
    a, b, c = (0, 0, 3), (10, 0, 3), (10, 4, 5)
    d, e, f, g = (6, 4, 5), (6, 10, 3), (0, 10, 3), (0, 4, 5)
    triangles = ((a, b, c), (a, c, d), (a, d, g), (g, d, e), (g, e, f))
    stack = results.RoofStackRecord(
        stack_id="pipe", kind=enums.RoofStackKind.CHIMNEY, height_above_roof_m=1
    )
    new = data.model_copy(update=dict(roof_triangles=triangles, stack_bases={"pipe": (3, 4, 5)}))
    cad.export_package(sheet.model_copy(update=dict(roof_stacks=(stack,))), scene, new, folder)
    with pdfplumber.open(folder / "ar_sheet.pdf") as document:
        return ElementTree.parse(folder / "facade.svg").getroot(), document.pages[0].extract_text()


def test_four_complete_views(wing_export):
    root, text = wing_export
    groups = root.findall(".//*[@data-wall]")
    assert len(groups) == text.count("Фасад ") == 4
    for group, axes in zip(groups, ("1-4", "А-Г", "4-1", "Г-А"), strict=True):
        assert group.attrib["data-ortho-view"] == "1"
        assert "Фасад " + axes in group.itertext()
        assert group.find(".//*[@data-kind='stack']") is not None
    south, _, north, _ = groups
    assert north.attrib["data-wall"] == "W4"
    assert [o.attrib["data-opening"] for o in north.findall(".//*[@data-opening]")] == ["O0", "O1"]
    assert south.find(".//*[@data-roof]") is not None
    door = south.find(".//*[@data-opening-mark='Д-1']")
    axis = south.findall(".//*[@data-kind='axis']")
    assert float(door.attrib["x"]) < min(float(p.attrib["points"].split(",")[0]) for p in axis) + 35


def test_courtyard_occlusion():
    coords = [(0, 0), (10, 0), (10, 10), (7, 10), (7, 3), (3, 3), (3, 10), (0, 10)]
    sheet, scene, data = wing_house(coords, [5, 1, 4])
    views = model.elevations(sheet, scene, data)
    root = ElementTree.fromstring(drawing.svg(drawing.pages(sheet, data, views)[0]))
    east = root.findall(".//*[@data-wall]")[1]
    shapes = [s.attrib["data-element-id"] for s in east]
    assert shapes.index("wall:W5") < shapes.index("wall:W1")
    assert [m.attrib["data-opening-mark"] for m in east.findall(".//*[@data-opening-mark]")] == [
        "Д-1"
    ]


def test_quantities_and_colours(wing_export):
    root, text = wing_export
    assert "Ведомость наружной отделки" in text and "Ведомость проёмов" in text
    assert "Итого проёмов: 3 шт. · WWR 1.2%" in root.itertext()
    assert {"Ок-1", "Д-1", "1000×1500", "М²", "114.50", "20.00"} <= set(root.itertext())
    samples = root.findall(".//*[@data-kind='swatch']")
    assert len(samples) == 3
    assert all(sample.attrib["fill"] in root.itertext() for sample in samples)


def test_facade_annotations(wing_export):
    root, _ = wing_export
    badges = root.findall(".//*[@data-kind='opening_mark']")
    assert sorted(b.attrib["data-opening-mark"] for b in badges) == ["Д-1", "Д-1", "Ок-1"]
    assert all(b.attrib["fill"] == "#ffffff" and "data-opening" not in b.attrib for b in badges)
    for group in root.findall(".//*[@data-wall]"):
        assert len(group.findall(".//*[@data-kind='callout']")) >= 3
        assert group.findall(".//*[@data-kind='dimension']")
        assert {"1", "2", "3", "10000", "0.000"} <= set(group.itertext())


def test_title_block_and_inspector(wing_export):
    root, _ = wing_export
    stamp = root.find(".//*[@id='stamp']")
    assert [float(stamp.attrib[k]) for k in "x y width height".split()] == [230, 252, 185, 40]
    assert {"Изм.", "Разраб.", "Пров.", "Стадия", "АР", "Листов"} <= set(root.itertext())
    for node in root.iter():
        assert all(node.attrib[k] for k in "data-element-id data-kind data-material".split())


@pytest.mark.parametrize("count", [18, 19])
def test_schedules_at_limit(count):
    data = cad_inputs(cad, count)
    holes = tuple(
        h.model_copy(update=dict(width_m=0.8 + i / 100)) for i, h in enumerate(data.plan.openings)
    )
    data = data.model_copy(update=dict(plan=data.plan.model_copy(update=dict(openings=holes))))
    views = model.elevations(cad_sheet(), cad_scene(), data)
    pages = drawing.pages(cad_sheet(), data, views)
    assert len(pages) == (1 if count == 18 else 2)
    schedules = {label.text for panel in pages[-1] for label in panel.labels}
    assert "Ведомость наружной отделки" in schedules
    if count == 18:
        assert "Прочие" in schedules
    else:
        assert all("Ведомость" not in label.text for panel in pages[0] for label in panel.labels)
        assert {"Ок-17", "O18"} <= schedules and "Прочие" not in schedules
