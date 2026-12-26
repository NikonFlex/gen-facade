"""Тесты детерминированного верификатора gf#862 (Блоки 2/3/6)."""

import math
from pathlib import Path

import pytest

from tools.hybrid.gf862.core.verifier import different, portfolio, verify


def _plan_2f() -> dict:
    # 2 стены: wall 0 длина 10м (два этажа с совпадающими span lo=0..5, hi=5..10),
    # wall 1 длина 8м (один span на этаж 0..8).
    return {
        "id": "toy-2f",
        "floors": 2,
        "walls": [
            {
                "length": 10.0,
                "doors": [[4.55, 0.9]],
                "spans": [
                    {"lo": 0.0, "hi": 4.2, "f": 0, "room": "1-1", "use": "living", "area": 20.0},
                    {"lo": 5.8, "hi": 10.0, "f": 0, "room": "1-2", "use": "kitchen", "area": 14.0},
                    {"lo": 0.0, "hi": 4.2, "f": 1, "room": "2-1", "use": "bedroom", "area": 16.0},
                    {"lo": 5.8, "hi": 10.0, "f": 1, "room": "2-2", "use": "bedroom", "area": 16.0},
                ],
            },
            {
                "length": 8.0,
                "doors": [],
                "spans": [
                    {"lo": 0.0, "hi": 8.0, "f": 0, "room": "1-1", "use": "living", "area": 20.0},
                    {"lo": 0.0, "hi": 8.0, "f": 1, "room": "2-1", "use": "bedroom", "area": 16.0},
                ],
            },
        ],
    }


def _valid_walls_2f() -> list[dict]:
    # Нумерация row: 0=wall0 header, 1=wall1 header,
    # 2=(0,0) living, 3=(0,1) kitchen, 4=(0,2) bedroom, 5=(0,3) bedroom,
    # 6=(1,0) living, 7=(1,1) bedroom.
    return [
        {
            "length": 10.0,
            "floors": 2,
            "spacing_mm": 120,
            "belt": 3.0,
            "windows": [
                {"x": 1.2, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 2},
                {"x": 7.2, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 3},
                {"x": 1.2, "y": 3.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 1, "row": 4},
                {"x": 7.2, "y": 3.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 1, "row": 5},
            ],
        },
        {
            "length": 8.0,
            "floors": 2,
            "spacing_mm": 120,
            "belt": 3.0,
            "windows": [
                {"x": 2.0, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 6},
                {"x": 2.0, "y": 3.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 1, "row": 7},
            ],
        },
    ]


def test_valid_2f_full_and_catalog_flags() -> None:
    res = verify(_plan_2f(), _valid_walls_2f())
    assert res["geo"] is True
    assert res["structure"] is True
    assert res["valid"] is True
    assert res["brief"] is True
    assert res["full"] is True
    assert res["errors"] == []
    assert res["head"] == pytest.approx(0.0, abs=1e-7)
    assert res["axis"] == pytest.approx(0.0, abs=1e-7)
    assert res["corner"] == pytest.approx(0.0, abs=1e-7)
    assert res["axisPairs"] == 3
    assert res["beyond"] is False
    assert res["wide"] is False
    assert res["more3"] is False
    assert res["shaped"] is False
    assert res["offGrid"] is False
    assert res["incompatible"] is False


def test_room_light_addresses_wide_spans_and_shape_areas() -> None:
    plan = _plan_2f()
    walls = _valid_walls_2f()
    # Оставляем кухне (row 3) круглое окно 0.9x0.9 -> площадь pi/4*0.81 = 0.636 < 0.8.
    # Верх окна 1.5 + 0.9 = 2.4 совпадает с row=2 (0.9 + 1.5 = 2.4).
    walls[0]["windows"][1] = {
        "x": 7.2,
        "y": 1.5,
        "w": 0.9,
        "h": 0.9,
        "shape": "round",
        "floor": 0,
        "row": 3,
    }
    res = verify(plan, walls)
    assert res["valid"] is True
    assert res["brief"] is False
    assert res["full"] is False
    assert res["shaped"] is True
    assert res["beyond"] is True
    light_errs = [e for e in res["errors"] if e["code"] == "room_light"]
    assert len(light_errs) == 1
    assert light_errs[0]["rows"] == [3]

    # Проверка коэффициентов arch (0.9) и slope (0.8):
    # w=1.0, h=0.9 -> arch=0.81 >= 0.8 (ok), slope=0.72 < 0.8 (fail).
    walls[0]["windows"][1]["shape"] = "arch"
    walls[0]["windows"][1]["w"] = 1.0
    walls[0]["windows"][1]["h"] = 0.9
    res_arch = verify(plan, walls)
    assert res_arch["brief"] is True
    assert res_arch["shaped"] is True

    walls[0]["windows"][1]["shape"] = "slope"
    res_slope = verify(plan, walls)
    assert res_slope["brief"] is False
    assert math.isclose(0.8 * 1.0 * 0.9, 0.72)


def test_wide_flag_separate_from_incompatible_checkgrid() -> None:
    plan = _plan_2f()
    walls = _valid_walls_2f()
    # На row=2 (lo=0.0, hi=4.2) от опоры 0.15 до опоры 4.05 => w=3.9 >= 2.4.
    walls[0]["windows"][0] = {
        "x": 0.15,
        "y": 0.9,
        "w": 3.9,
        "h": 1.5,
        "shape": "rect",
        "floor": 0,
        "row": 2,
    }
    # На row=4 сдвинем верхнее окно на 0.02м (вне сетки 5 см):
    # offGrid=True, но в incompatible/beyond НЕ включается.
    walls[0]["windows"][2]["x"] = 1.22
    res_off = verify(plan, walls)
    assert res_off["wide"] is True
    assert res_off["more3"] is False
    assert res_off["offGrid"] is True
    assert res_off["incompatible"] is False
    assert res_off["beyond"] is False

    # Настоящая несовместимость осей по checkGrid:
    # на сетке 5 см, но центры отличаются на 0.10м <= 0.1500001 (offGrid=False).
    walls_axis = _valid_walls_2f()
    walls_axis[0]["windows"][0]["x"] = 1.30
    res_incompat = verify(plan, walls_axis)
    assert res_incompat["offGrid"] is False
    assert res_incompat["incompatible"] is True
    assert res_incompat["beyond"] is True


def test_more3_and_structure_errors_head_corner_axis() -> None:
    plan = _plan_2f()
    walls = _valid_walls_2f()
    # Нарушаем выравнивание верха (head spread > 0.10), пояс угла (corner > 0.10),
    # ось (axis > 0.15) и делаем > 3 типоразмеров.
    walls[0]["belt"] = 3.25
    walls[0]["windows"][0]["h"] = 1.2
    walls[0]["windows"][1]["h"] = 1.6
    walls[0]["windows"][2]["x"] = 1.5
    walls[0]["windows"][2]["w"] = 1.4
    walls[1]["windows"][0]["w"] = 1.6
    res = verify(plan, walls)
    assert res["structure"] is False
    assert res["head"] > 0.10
    assert res["corner"] == pytest.approx(0.25, abs=1e-7)
    assert res["axis"] > 0.15
    assert res["more3"] is True
    assert res["beyond"] is True
    codes = {e["code"] for e in res["errors"]}
    assert {"head_spread", "corner_belt", "axis_align"}.issubset(codes)
    for err in res["errors"]:
        assert len(err["rows"]) >= 1


def test_unlabelled_plan_requires_two_lit_walls_and_5_percent() -> None:
    plan = {
        "id": "unlab",
        "floors": 1,
        "walls": [
            {
                "length": 10.0,
                "doors": [],
                "spans": [
                    {"lo": 0.0, "hi": 10.0, "f": 0, "room": "r0", "use": "unknown", "area": 0}
                ],
            },
            {
                "length": 10.0,
                "doors": [],
                "spans": [
                    {"lo": 0.0, "hi": 10.0, "f": 0, "room": "r1", "use": "unknown", "area": 0}
                ],
            },
        ],
    }
    walls = [
        {
            "length": 10.0,
            "floors": 1,
            "spacing_mm": 120,
            "belt": 0.0,
            "windows": [
                {"x": 2.0, "y": 0.9, "w": 1.0, "h": 1.0, "shape": "rect", "floor": 0, "row": 2}
            ],
        },
        {"length": 10.0, "floors": 1, "spacing_mm": 120, "belt": 0.0, "windows": []},
    ]
    res = verify(plan, walls)
    assert res["geo"] is True
    assert res["brief"] is False
    codes = {e["code"] for e in res["errors"]}
    assert "lit_walls" in codes
    assert "glazing_ratio" in codes


def test_geo_errors_row_count_door_overlap_and_pier() -> None:
    plan = _plan_2f()
    walls = _valid_walls_2f()
    # На row=2 кладем 3 окна (превышение 0..2), перекрывая дверь на wall 0.
    walls[0]["windows"][0] = {
        "x": 0.5,
        "y": 0.9,
        "w": 1.0,
        "h": 1.5,
        "shape": "rect",
        "floor": 0,
        "row": 2,
    }
    walls[0]["windows"].append(
        {"x": 1.6, "y": 0.9, "w": 1.0, "h": 1.5, "shape": "rect", "floor": 0, "row": 2}
    )
    walls[0]["windows"].append(
        {"x": 2.8, "y": 0.9, "w": 1.0, "h": 1.5, "shape": "rect", "floor": 0, "row": 2}
    )
    # Пересечение с дверью [4.55, 5.45] на row 3.
    walls[0]["windows"][1]["x"] = 5.0
    res = verify(plan, walls)
    assert res["geo"] is False
    codes = {e["code"] for e in res["errors"]}
    assert {"row_count", "pier"}.issubset(codes)


def test_different_and_portfolio_selection() -> None:
    w0 = _valid_walls_2f()
    w1 = _valid_walls_2f()
    # Один адрес с изменением числа окон -> существенно различается.
    w1[0]["windows"].append(
        {"x": 2.8, "y": 0.9, "w": 1.0, "h": 1.5, "shape": "rect", "floor": 0, "row": 2}
    )
    assert different(w0, w1) is True

    w2 = _valid_walls_2f()
    # Один адрес с разницей ширины >= 1.0 м -> существенно различается.
    # Центр сохраняется (0.65 + 2.3/2 = 1.80), чтобы не нарушать ось с row=4.
    w2[0]["windows"][0]["x"] = 0.65
    w2[0]["windows"][0]["w"] = 2.3
    assert different(w0, w2) is True

    w3 = _valid_walls_2f()
    # Малое изменение на 1 адресе -> не различается.
    w3[0]["windows"][0]["x"] = 1.25
    assert different(w0, w3) is False

    w4 = _valid_walls_2f()
    # Изменение формы >= 0.30/shape на двух адресах -> различается.
    w4[0]["windows"][0]["shape"] = "arch"
    w4[1]["windows"][0]["shape"] = "round"
    assert different(w0, w4) is True

    plan = _plan_2f()
    samples = [
        {"walls": w0, "metrics": verify(plan, w0)},
        {"walls": w3, "metrics": verify(plan, w3)},
        {"walls": w4, "metrics": verify(plan, w4)},
        {"walls": w2, "metrics": verify(plan, w2)},
    ]
    assert portfolio(samples) == [0, 2, 3]
    assert portfolio([{"walls": w0, "metrics": {"full": False}}]) == []


def test_base_json_train_smoke_if_present() -> None:
    base_path = Path("outputs/gf862/data/base.json")
    if not base_path.exists():
        pytest.skip("base.json absent")
    import json

    sample = json.loads(base_path.read_text(encoding="utf-8"))[0]
    empty_walls = [
        {
            "length": w["length"],
            "floors": sample["floors"],
            "spacing_mm": 120,
            "belt": 0.0,
            "windows": [],
        }
        for w in sample["walls"]
    ]
    res = verify(sample, empty_walls)
    assert res["geo"] is False
    assert res["full"] is False
    assert len(res["errors"]) >= 1
