"""Тесты Блока 1 gf#862 на игрушечных примерах (без чтения data/)."""

import json
import tempfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from genfacade.schema import (
    BuildingType,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    Material,
    Opening,
    OpeningKind,
    OpeningVariant,
    Plan,
    Roof,
    RoofKind,
    Sample,
    Side,
    SideFacade,
    Source,
    Split,
    VariantKind,
    WallRun,
)
from tools.hybrid.gf862.grid import (
    AxisMode,
    OpeningShape,
    decode_house,
    encode_house,
    evaluate_roundtrip,
    read_train_sample,
    render_walls,
)


def _toy_spec(floors: int = 2) -> HouseSpec:
    return HouseSpec(
        building_type=BuildingType.COTTAGE,
        floors=floors,
        floor_heights_m=[3.0] * floors,
        plinth_m=0.45,
        eaves_m=3.0 * floors,
        roof=Roof(kind=RoofKind.GABLE, material="metal", pitch_deg=28.0),
        materials=[
            Material(id="plaster", kind="plaster", color="#e8e2d6"),
            Material(id="metal", kind="metal", color="#3f464e"),
        ],
    )


def _toy_sample(
    sample_id: str,
    facades: list[SideFacade],
    *,
    floors: int = 2,
    plan_sides: list[Side] | None = None,
    split: Split = Split.TRAIN,
) -> Sample:
    plan = None
    if plan_sides is not None:
        plan = Plan(
            walls=[],
            outline=[(0.0, 0.0), (0.0, 8.0), (10.0, 8.0), (10.0, 0.0)],
            openings=[],
            sides=plan_sides,
            scale_m_per_px=0.05,
            source=Source.MANUAL,
        )
    return Sample(
        id=sample_id,
        source=Source.MANUAL,
        split=split,
        plan=plan,
        sheet=FacadeSheet(spec=_toy_spec(floors=floors), facades=facades),
    )


def _win(elem_id: str, x: float, y: float, w: float, h: float, floor: int) -> Element:
    return Element(
        id=elem_id,
        cls=ElementClass.WINDOW,
        x_m=x,
        y_m=y,
        w_m=w,
        h_m=h,
        floor=floor,
    )


def _door(elem_id: str, x: float, w: float = 0.9, h: float = 2.1) -> Element:
    return Element(
        id=elem_id,
        cls=ElementClass.DOOR,
        x_m=x,
        y_m=0.0,
        w_m=w,
        h_m=h,
        floor=0,
    )


def test_symmetric_mirror_and_doors_roundtrip() -> None:
    side = Side(index=0, length_m=10.0, orientation=(0.0, -1.0), has_entrance=True)
    # Центры: 1.5, 5.0 (дверь), 8.5 (зеркально относительно 5.0).
    elements = [
        _win("w1", 0.9, 0.9, 1.2, 1.5, 0),
        _door("d1", 4.55, 0.9, 2.1),
        _win("w2", 7.9, 0.9, 1.2, 1.5, 0),
        _win("w3", 0.9, 3.9, 1.2, 1.5, 1),
        _win("w4", 4.4, 3.9, 1.2, 1.5, 1),
        _win("w5", 7.9, 3.9, 1.2, 1.5, 1),
    ]
    sample = _toy_sample("sym-1", [SideFacade(side=side, elements=elements)])
    grid = encode_house(sample)
    assert grid.walls[0].axis_mode is AxisMode.SYMMETRIC_MIRROR
    decoded = decode_house(grid)
    assert len(decoded[0]["openings"]) == 6
    report = evaluate_roundtrip(sample)
    assert report["losses"] == 0
    assert report["max_err_m"] <= 0.05 + 1e-6


def test_regular_rhythm_detection() -> None:
    side = Side(index=0, length_m=12.0, orientation=(0.0, -1.0))
    # Центры: 1.5, 4.0, 6.5 (шаг 2.5 м, но не симметрично относительно 6.0).
    elements = [
        _win("w1", 0.9, 0.9, 1.2, 1.5, 0),
        _win("w2", 3.4, 0.9, 1.2, 1.5, 0),
        _win("w3", 5.9, 0.9, 1.2, 1.5, 0),
    ]
    sample = _toy_sample("reg-1", [SideFacade(side=side, elements=elements)], floors=1)
    grid = encode_house(sample)
    assert grid.walls[0].axis_mode is AxisMode.REGULAR_RHYTHM
    report = evaluate_roundtrip(sample)
    assert report["losses"] == 0
    assert report["max_err_m"] <= 0.05 + 1e-6


def test_free_asymmetric_fallback() -> None:
    side = Side(index=0, length_m=11.0, orientation=(0.0, -1.0))
    elements = [
        _win("w1", 0.8, 0.9, 1.0, 1.5, 0),
        _win("w2", 3.1, 0.9, 1.4, 1.5, 0),
        _win("w3", 8.2, 0.9, 1.2, 1.5, 0),
    ]
    sample = _toy_sample("free-1", [SideFacade(side=side, elements=elements)], floors=1)
    grid = encode_house(sample)
    assert grid.walls[0].axis_mode is AxisMode.FREE_ASYMMETRIC
    report = evaluate_roundtrip(sample)
    assert report["losses"] == 0
    assert report["max_err_m"] <= 0.05 + 1e-6


def test_wide_axis_span_with_supports() -> None:
    side = Side(index=0, length_m=10.0, orientation=(0.0, -1.0))
    elements = [
        _win("w0_l", 1.0, 3.9, 1.2, 1.5, 1),
        _win("w0_c", 4.4, 3.9, 1.2, 1.5, 1),
        _win("w0_r", 7.8, 3.9, 1.2, 1.5, 1),
        # Широкий витраж на первом этаже перекрывает все три верхние оси.
        _win("vitraj", 1.0, 0.3, 8.0, 2.1, 0),
    ]
    sample = _toy_sample("span-1", [SideFacade(side=side, elements=elements)])
    grid = encode_house(sample)
    vitraj = next(p for p in grid.walls[0].primitives if p.elem_id == "vitraj")
    assert vitraj.span_end > vitraj.span_start
    assert len(vitraj.supports) >= 2
    report = evaluate_roundtrip(sample)
    assert report["losses"] == 0
    assert report["max_err_m"] <= 0.05 + 1e-6


def test_elevation_groups_and_head_exception_over_5cm() -> None:
    side = Side(index=0, length_m=12.0, orientation=(0.0, -1.0))
    runs = [
        WallRun(x0_m=0.0, x1_m=7.0, part=0, floors=2, eaves_m=6.0),
        WallRun(x0_m=7.0, x1_m=12.0, part=1, floors=1, eaves_m=3.4),
    ]
    # В части 0 верх окон 2.40, а лестничное окно поднято до 2.80 (остаток +0.40 > 0.05).
    elements = [
        _win("a1", 1.0, 0.9, 1.2, 1.5, 0),
        _win("a2", 3.0, 0.9, 1.2, 1.5, 0),
        _win("stair", 5.0, 1.3, 1.0, 1.5, 0),
        _win("wing1", 8.5, 1.0, 1.4, 1.6, 0),
    ]
    facade = SideFacade(side=side, elements=elements, runs=runs)
    sample = _toy_sample("exc-1", [facade])
    grid = encode_house(sample)
    assert len(grid.elevation_groups) >= 2
    stair = next(p for p in grid.walls[0].primitives if p.elem_id == "stair")
    assert abs(stair.head_residual_m) > 0.05
    report = evaluate_roundtrip(sample)
    assert report["losses"] == 0
    assert report["head_exceptions"] == 1
    assert report["max_err_m"] <= 0.05 + 1e-6
    assert report["hard_max_err_m"] > 0.05
    assert report["house_ok"] is True


def test_mode2_preserves_unaligned_plan_openings_exactly() -> None:
    opening = Opening(kind=OpeningKind.WINDOW, x_m=1.237, width_m=1.413, external=True)
    side = Side(index=0, length_m=8.0, orientation=(0.0, -1.0), openings=[opening])
    elements = [
        _win("plan_w", 1.237, 0.92, 1.413, 1.48, 0),
        Element(
            id="oval_w",
            cls=ElementClass.WINDOW,
            x_m=4.0,
            y_m=1.4,
            w_m=1.0,
            h_m=1.0,
            floor=0,
            variant=OpeningVariant(kind=VariantKind.OVAL),
        ),
        Element(
            id="slope_w",
            cls=ElementClass.WINDOW,
            x_m=5.8,
            y_m=1.0,
            w_m=1.2,
            h_m=1.4,
            floor=0,
            variant=OpeningVariant(kind=VariantKind.SLOPE),
        ),
    ]
    sample = _toy_sample("m2-1", [SideFacade(side=side, elements=elements)], plan_sides=[side])
    report = evaluate_roundtrip(sample, mode2=True)
    assert report["losses"] == 0
    assert report["mode2_plan_total"] == 1
    assert report["mode2_plan_preserved"] == 1
    assert report["mode2_max_dx_m"] == pytest.approx(0.0, abs=1e-9)
    assert report["mode2_max_dw_m"] == pytest.approx(0.0, abs=1e-9)
    assert report["mode2_e2e"]["windows_expected"] == 1
    assert report["mode2_e2e"]["windows_matched_decode"] == 1
    assert report["mode2_e2e"]["windows_matched_svg"] == 1
    assert report["mode2_e2e"]["windows_missing"] == 0
    assert report["shapes"].get("round") == 1
    assert report["shapes"].get("slope") == 1


def test_mode2_adds_missing_plan_window_without_duplicates_and_empty_not_ok() -> None:
    matched_op = Opening(kind=OpeningKind.WINDOW, x_m=1.23712345, width_m=1.41312345, external=True)
    missing_op = Opening(kind=OpeningKind.WINDOW, x_m=5.55555555, width_m=1.11111111, external=True)
    side = Side(index=0, length_m=8.0, orientation=(0.0, -1.0), openings=[matched_op, missing_op])
    elements = [_win("plan_w", 1.24, 0.92, 1.41, 1.48, 0)]
    sample = _toy_sample("m2-miss", [SideFacade(side=side, elements=elements)], plan_sides=[side])
    report = evaluate_roundtrip(sample, mode2=True)
    e2e = report["mode2_e2e"]
    assert e2e["windows_expected"] == 2
    assert e2e["windows_matched_decode"] == 1 + 1
    assert e2e["windows_matched_svg"] == 2
    assert e2e["windows_added_from_plan"] == 1
    assert e2e["windows_missing"] == 0
    assert e2e["windows_extra_non_plan"] == 0

    empty_sample = _toy_sample(
        "empty-1",
        [SideFacade(side=Side(index=0, length_m=8.0, orientation=(0.0, -1.0)), elements=[])],
    )
    empty_report = evaluate_roundtrip(empty_sample)
    assert empty_report["empty"] is True
    assert empty_report["house_ok"] is False
    assert empty_report["house_ok_no_residual"] is False


def test_render_walls_accepts_contract_dict_verbatim() -> None:
    contract_walls = [
        {
            "length": 9.0,
            "floors": 2,
            "spacing_mm": 150,
            "windows": [
                {"x": 1.2, "y": 0.9, "w": 1.3, "h": 1.4, "shape": "rect", "floor": 0},
                {"x": 4.5, "y": 3.9, "w": 1.2, "h": 1.2, "shape": "round", "floor": 1},
            ],
        }
    ]
    svg = render_walls(contract_walls)
    root = ElementTree.fromstring(svg)
    assert root.tag.endswith("svg")
    assert 'data-x="1.2"' in svg and 'data-w="1.3"' in svg


def test_split_gate_refuses_test_and_val_before_loading() -> None:
    side = Side(index=0, length_m=8.0, orientation=(0.0, -1.0))
    elem = _win("w1", 2.0, 0.9, 1.2, 1.5, 0)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        train_path = root / "ok.json"
        test_path = root / "bad_test.json"
        val_path = root / "bad_val.json"
        train_data = _toy_sample(
            "ok-1", [SideFacade(side=side, elements=[elem])], split=Split.TRAIN
        ).model_dump(mode="json")
        train_path.write_text(json.dumps(train_data), encoding="utf-8")
        # Битый хвост после заголовка split подтверждает, что json.loads НЕ вызывается.
        test_path.write_text('{"split": "test", "broken": [', encoding="utf-8")
        val_path.write_text('{"split": "val", "broken": [', encoding="utf-8")

        loaded = read_train_sample(train_path)
        assert loaded.split is Split.TRAIN
        with pytest.raises(PermissionError):
            read_train_sample(test_path)
        with pytest.raises(PermissionError):
            read_train_sample(val_path)


def test_raw_opening_records_keep_orig_flex_hard_and_morphology() -> None:
    side = Side(index=0, length_m=10.0, orientation=(0.0, -1.0))
    elements = [
        _win("w1", 1.0, 0.9, 1.2, 1.5, 0),
        _win("stair", 4.0, 1.3, 1.0, 1.5, 0),
        _door("d1", 7.0, 0.9, 2.1),
    ]
    sample = _toy_sample("raw-1", [SideFacade(side=side, elements=elements)], floors=1)
    report = evaluate_roundtrip(sample)
    assert report["morphology"] == "poly1_1F"
    assert len(report["openings"]) == 3
    for row in report["openings"]:
        for section in ("orig", "flex", "hard"):
            assert set(row[section].keys()) == {"x", "y", "w", "h", "head"}
    assert any(r["is_head_exception"] for r in report["openings"])
    assert report["no_residual_max_err_m"] <= report["max_err_m"]


def test_render_walls_all_shapes_metric_texture_and_dimensions() -> None:
    walls = [
        {
            "length": 10.5,
            "floors": 2,
            "spacing_mm": 120,
            "windows": [
                {"x": 1.0, "y": 0.9, "w": 1.4, "h": 1.5, "shape": "rect", "floor": 0},
                {"x": 3.5, "y": 0.9, "w": 1.4, "h": 1.8, "shape": "arch", "floor": 0},
                {"x": 6.4, "y": 1.2, "w": 1.2, "h": 1.2, "shape": "round", "floor": 0},
                {"x": 8.2, "y": 3.9, "w": 1.5, "h": 1.6, "shape": "slope", "floor": 1},
            ],
        },
        {
            "length": 7.0,
            "floors": 1,
            "spacing_mm": 60,
            "windows": [
                {"x": 2.4, "y": 0.85, "w": 2.2, "h": 1.7, "shape": OpeningShape.RECT, "floor": 0},
            ],
        },
    ]
    svg = render_walls(walls)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "NaN" not in svg and "Infinity" not in svg and "None" not in svg
    assert "10.50 m" in svg or "10.50" in svg
    assert "120 mm" in svg
    assert "+3.00" in svg
    assert "circle" in svg or "ellipse" in svg
    assert "polygon" in svg
    root = ElementTree.fromstring(svg)
    assert root.tag.endswith("svg")


def test_render_walls_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        render_walls([{"length": -1.0, "floors": 1, "spacing_mm": 100, "windows": []}])
    with pytest.raises(ValueError):
        render_walls(
            [
                {
                    "length": 6.0,
                    "floors": 1,
                    "spacing_mm": 100,
                    "windows": [
                        {"x": 1.0, "y": 1.0, "w": 1.0, "h": 1.0, "shape": "hex", "floor": 0}
                    ],
                }
            ]
        )
