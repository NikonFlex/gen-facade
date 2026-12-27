"""Приёмка измеренных листов и растров на границе lume.data."""

import hashlib
import io
import json

import pytest


def _image(fmt="PNG", *, flat=False, empty=False, tiny=False):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (132, 100), "white")
    draw = ImageDraw.Draw(image)
    if tiny:
        draw.point((2, 2), "black")
    elif not empty:
        draw.rectangle((6, 30, 125, 89), "red")
        if not flat:
            draw.polygon(((6, 29), (65, 6), (125, 29)), "blue")
        draw.rectangle((6, 85, 125, 89), "grey")
        draw.rectangle((12, 65, 21, 84), "black")
        draw.rectangle((40, 35, 54, 49), "black")
        draw.ellipse((70, 61, 84, 75), "black")
        draw.rectangle((70, 68, 84, 78), "black")
        draw.point((93, 51), "black")
    stream = io.BytesIO()
    image.save(stream, format=fmt)
    return stream.getvalue()


def _result(fmt="PNG", flat=False):
    from lume.data import VectorizeOptions, vectorize_facade_raster

    return vectorize_facade_raster(_image(fmt, flat=flat), VectorizeOptions(pixels_per_m=10))


def test_vectorizer_metric_components():
    from lume.contracts.enums import OpeningShape, RoofKind
    from lume.data import VectorizedFacadeResult

    result = _result()
    assert isinstance(result, VectorizedFacadeResult) and result == _result()
    sheet, plan = result.sheet, result.plan
    assert sheet.roof_kind is RoofKind.GABLE
    assert sheet.ridge_height_m == 8.4 and sheet.eave_height_m == 6
    assert sheet.plinth_height_m == 0.5 and sheet.full_storeys == 2
    assert plan.wings[0].eave_height_m == 6 and plan.walls[0].end.x == 12
    upper, arch, door = sorted(sheet.openings, key=lambda o: -o.sill_m)
    assert upper.storey == 2 and upper.shape is OpeningShape.RECTANGULAR
    assert door.storey == 1 and door.is_main_entrance and door.width_m == 1
    assert arch.shape is OpeningShape.ARCHED and arch.storey == 1
    assert sorted(o.offset_m for o in plan.openings) == [0.6, 3.4, 6.4]
    assert sheet.wall_color.lightness == pytest.approx(0.628, abs=0.001)
    assert sheet.roof_color.hue_deg == pytest.approx(264, abs=1)
    assert sheet.frame_color.lightness == 0


def test_vectorizer_ppm_flat_and_failures():
    from lume.contracts.enums import RoofKind
    from lume.data import vectorize_facade_raster

    assert _result("PPM").plan.openings == _result().plan.openings
    flat = _result(flat=True).sheet
    assert flat.roof_kind is RoofKind.FLAT and flat.roof_color is None
    for raw in (b"", b"bad", _image(empty=True), _image(tiny=True), _image("BMP")):
        result = vectorize_facade_raster(raw)
        assert result.failure is not None and result.plan is result.sheet is None


def test_vectorizer_uniform_mask_and_single_storey():
    from PIL import Image, ImageDraw

    from lume.data import VectorizeOptions, vectorize_facade_raster

    image = Image.new("L", (90, 50), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((5, 10, 84, 39), 0)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    assert vectorize_facade_raster(buf.getvalue()).failure
    draw.rectangle((20, 15, 29, 26), 255)
    image = image.convert("RGB")
    buf = io.BytesIO()
    image.save(buf, format="PPM")
    result = vectorize_facade_raster(buf.getvalue(), VectorizeOptions(pixels_per_m=10))
    assert result.sheet.full_storeys == 1 and result.sheet.plinth_height_m == 0
    assert not result.plan.openings[0].is_main_entrance


def test_markup_schema_round_trip():
    from lume.data import FacadeMarkupSheet, markup_to_plan_and_spec, synthesize_brief_from_markup

    data = _result().sheet.model_dump(mode="json")
    box = dict(x_m=3, y_m=6.5, width_m=0.6, height_m=1)
    data.update(
        porch_under_roof=True,
        porch=dict(box, x_m=0, y_m=0),
        stacks=[dict(box, kind="chimney"), dict(box, x_m=5, kind="vent_shaft")],
        skylights=[dict(box, x_m=4)],
        dormers=[dict(box, x_m=6)],
        has_attic=True,
    )
    data["openings"][0]["trim_kind"] = "carved_wood"
    sheet = FacadeMarkupSheet.model_validate(data)
    restored = FacadeMarkupSheet.model_validate_json(sheet.model_dump_json())
    assert restored.model_dump(mode="json") == data
    brief = synthesize_brief_from_markup(sheet)
    assert brief == synthesize_brief_from_markup(restored)
    for word in ("конёк", "крыльцо", "дымов", "вентиляц", "слухов", "мансард", "наличник"):
        assert word in brief.lower()
    plan, spec = markup_to_plan_and_spec(restored)
    assert plan.wings[0].has_attic and spec.palette.primary_color == sheet.wall_color
    assert spec.palette.accent_color == sheet.frame_color
    assert "крыльцо" not in synthesize_brief_from_markup(_result(flat=True).sheet).lower()
    with pytest.raises(ValueError):
        sheet.full_storeys = 1


def test_markup_schema_rejects_bad_geometry():
    from lume.data import FacadeMarkupSheet

    data = _result().sheet.model_dump(mode="json")
    first = data["openings"][0]
    for patch in (
        dict(ridge_height_m=6),
        dict(ridge_height_m=9),
        dict(plinth_height_m=6),
        dict(unknown=1),
        dict(openings=[first, first]),
        dict(walls=[]),
        dict(openings=[dict(first, height_m=8)]),
        dict(openings=[dict(first, offset_m=13)]),
        dict(openings=[dict(first, wall_id="absent")]),
        dict(full_storeys=1),
        dict(walls=data["walls"] * 2),
        dict(roof_contour=[]),
    ):
        with pytest.raises(ValueError):
            FacadeMarkupSheet.model_validate(data | patch)


def _project():
    return dict(project_id="p1", mark="[замер]", sheet=_result().sheet.model_dump(mode="json"))


def _record(rows, *, split="test", source="строим.дом.рф", corrupt=False):
    from lume.data import ExamPermit, Record, SourcePin, Split

    body = json.dumps(rows).encode()
    digest = hashlib.sha256(body).hexdigest()
    pin = SourcePin(source_id=source, version="v1", body_sha256=digest)
    return Record(Split(split), pin, lambda: b"[]" if corrupt else body), ExamPermit(pin=pin)


def test_real_corpora_authorize_before_read():
    from lume.data import Purpose, Record, StroimDomProject, load_stroim_dom_corpus

    row, permit = _record([_project()])
    blocked = Record(row.split, row.pin, lambda: pytest.fail("прочитали до допуска"))
    for reason, token in (
        (Purpose.CALIBRATE, permit),
        (Purpose.EXAM, None),
        (Purpose.EXAM, _record([])[1]),
    ):
        with pytest.raises(PermissionError):
            load_stroim_dom_corpus(blocked, reason, token)
    for pair in (_record([], split="train"), _record([], source="other")):
        with pytest.raises(PermissionError):
            load_stroim_dom_corpus(pair[0], Purpose.EXAM, pair[1])
    projects = load_stroim_dom_corpus(row, Purpose.EXAM, permit)
    assert projects == (StroimDomProject.model_validate(_project()),)


def test_real_corpora_integrity():
    from lume.data import Purpose, load_stroim_dom_corpus

    item = _project()
    for rows in ([], [item, item], [item, dict(item, mark="[код]", project_id="p2")]):
        row, permit = _record(rows)
        with pytest.raises(ValueError):
            load_stroim_dom_corpus(row, Purpose.EXAM, permit)
    bad, permit = _record([item], corrupt=True)
    with pytest.raises(ValueError, match="SHA-256"):
        load_stroim_dom_corpus(bad, Purpose.EXAM, permit)


def test_real_corpora_buildingnet():
    from lume.data import BuildingNetEntry, extract_buildingnet_cottages

    def entry(key, kind="house", levels=2, source="BuildingNet"):
        return BuildingNetEntry(
            building_id=key, category=kind, full_storeys=levels, has_attic=True, source=source
        )

    home = entry("a")
    rows = (home, entry("b", "office"), entry("c", levels=3), entry("d", "apartment"))
    with pytest.raises(PermissionError):
        extract_buildingnet_cottages(rows)
    for flag in (1, "true", False):
        with pytest.raises(PermissionError):
            extract_buildingnet_cottages(rows, non_commercial_confirmed=flag)
    with pytest.raises(PermissionError):
        extract_buildingnet_cottages(
            [home, entry("x", source="SYNBUILD-3D")], non_commercial_confirmed=True
        )
    assert extract_buildingnet_cottages(iter(rows), non_commercial_confirmed=True) == (home,)


def test_vectorizer_offset_peak_and_bottom_door():
    from PIL import Image, ImageDraw

    from lume.data import VectorizeOptions, vectorize_facade_raster

    canvas = Image.new("RGB", (110, 67), "white")
    pen = ImageDraw.Draw(canvas)
    pen.polygon(((5, 24), (35, 5), (104, 24)), "#884422")
    pen.rectangle((5, 25, 104, 54), "tan")
    pen.rectangle((65, 34, 73, 54), "navy")
    stream = io.BytesIO()
    canvas.save(stream, format="PNG")
    out = vectorize_facade_raster(stream.getvalue(), VectorizeOptions(pixels_per_m=10))
    assert out.sheet.roof_contour[1].x == pytest.approx(3, abs=0.1)
    assert out.plan.openings[0].is_main_entrance and out.plan.openings[0].sill_m == 0
    assert out.sheet.plinth_height_m == 0 and out.sheet.ridge_height_m == 5
