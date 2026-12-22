"""Тесты альбомного слайда example.py для GF7 (только синтетика)."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf7 import example


def _project(
    *,
    width: float = 2.3,
    b: float = 0.3,
    t: float = 2.3,
    u_bed: float = 2.875,
    level: float = 3.0,
) -> dict:
    return {
        "input": {
            "level": level,
            "roles": ["street", "side", "garden"],
            "fixed": [
                [{"kind": "window", "u": u_bed, "width": 1.95, "b": 0.95, "t": 2.3}],
                [{"kind": "window", "u": 1.65, "width": width, "b": b, "t": t}],
                [{"kind": "window", "u": 2.3, "width": width, "b": b, "t": t}],
            ],
        }
    }


def _make_house(
    hid: str,
    *,
    blind_ok: bool = True,
    oracle_ok: bool = True,
    distinct: bool = True,
    level: float = 3.0,
) -> dict:
    base_res = {"living": 550.6, "privateRays": 5.0, "garden": 4.6}
    base_proj = _project(level=level)
    p_light = _project(width=2.4, level=level)
    p_priv = _project(u_bed=2.825, level=level)
    p_garden = _project(b=0.2, level=level) if distinct else p_light

    def mk_run(ok: bool, score: float, proj: dict, res: dict) -> dict:
        if not ok:
            return {
                "score": 0.0,
                "steps": [{"accepted": False, "project": None, "result": None}],
            }
        return {
            "score": score,
            "steps": [
                {"accepted": True, "project": proj, "result": res},
                {"accepted": False, "project": None, "result": None},
            ],
        }

    return {
        "id": hid,
        "title": f"{hid} · Скандинавский (Поперечный коридор)",
        "base": {"project": base_proj, "result": base_res},
        "jobs": [
            {
                "goal": "light",
                "text": "Мне важнее свет в гостиной.",
                "runs": {
                    "blind": mk_run(
                        blind_ok,
                        2.8,
                        p_light,
                        {"living": 566.0, "privateRays": 5.0, "garden": 4.8},
                    ),
                    "oracle": mk_run(
                        oracle_ok,
                        2.8,
                        p_light,
                        {"living": 566.0, "privateRays": 5.0, "garden": 4.8},
                    ),
                },
            },
            {
                "goal": "privacy",
                "text": "Важнее скрыть спальню от прохожих.",
                "runs": {
                    "blind": mk_run(
                        blind_ok,
                        20.0,
                        p_priv,
                        {"living": 550.6, "privateRays": 4.0, "garden": 4.6},
                    ),
                    "oracle": mk_run(
                        oracle_ok,
                        20.0,
                        p_priv,
                        {"living": 550.6, "privateRays": 4.0, "garden": 4.6},
                    ),
                },
            },
            {
                "goal": "garden",
                "text": "Увеличьте остекление гостиной со стороны сада.",
                "runs": {
                    "blind": mk_run(
                        blind_ok,
                        5.0,
                        p_garden,
                        {"living": 551.5, "privateRays": 5.0, "garden": 4.83},
                    ),
                    "oracle": mk_run(
                        oracle_ok,
                        5.0,
                        p_garden,
                        {"living": 551.5, "privateRays": 5.0, "garden": 4.83},
                    ),
                },
            },
        ],
    }


def test_build_example_renders_16_9_slide_using_only_blind(tmp_path: Path) -> None:
    data = {
        "houses": [
            # h01 succeeds in oracle only -> MUST be skipped (we only use blind!)
            _make_house("h01", blind_ok=False, oracle_ok=True),
            # h02 has duplicate geometries for light and garden -> MUST be skipped
            _make_house("h02", blind_ok=True, distinct=False),
            # h09 is the first valid house with 3 distinct positive blind geometries
            _make_house("h09", blind_ok=True, distinct=True),
        ]
    }
    in_path = tmp_path / "data.json"
    out_path = tmp_path / "example.html"
    in_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    written = example.build_example(in_path, out_path)
    assert written == out_path
    html = out_path.read_text(encoding="utf-8")

    assert "<script" not in html.lower()
    assert "<link" not in html.lower()
    assert "size: 1280px 720px" in html
    assert "margin: 0" in html
    assert html.count("<svg") == 3

    # Selected h09, success rate without colon
    assert "1 из 3" in html
    assert "Частота трёх разных улучшений:" not in html
    assert "Один дом и три просьбы заказчиков" in html
    assert "h09 · Скандинавский" in html
    assert "Поперечный коридор" not in html

    # Deep links for all 3 goals using blind
    for goal in ("light", "privacy", "garden"):
        assert f"https://nikusya-vps--8867.getbb.app/reference/fine/#h09/{goal}/blind/3" in html

    # Exact requests
    assert "Мне важнее свет в гостиной." in html
    assert "Важнее скрыть спальню от прохожих." in html
    assert "Увеличьте остекление гостиной со стороны сада." in html

    # Real computed deltas and metrics
    assert "+10 см ширины" in html
    assert "Сдвиг на 5 см влево" in html
    assert "−5 см сдвиг" not in html
    assert "Подоконник ниже на 10 см" in html
    assert "низ на 10 см ниже" not in html
    assert "2,875" in html and "2,825" in html
    assert "550,6" in html and "566,0" in html
    assert "5 → 4" in html
    assert "лучей с улицы на 20,0% меньше" in html
    assert "снижение обзора" not in html
    assert "4,60" in html and "4,83" in html
    assert "без INT8" in html
    assert "стена в сад" in html

    # Regression: every SVG must be valid XML with no nested HTML tags and 3 <rect> elements
    import re
    from xml.etree import ElementTree

    svgs = re.findall(r"<svg\b.*?</svg>", html, flags=re.DOTALL)
    assert len(svgs) == 3
    for svg_src in svgs:
        assert "<b>" not in svg_src
        assert "&nbsp;" not in svg_src
        root = ElementTree.fromstring(svg_src)
        rects = root.findall("rect")
        assert len(rects) == 3


def test_svg_uses_true_scale_shift_and_outward_arrows() -> None:
    import re

    b_op = {"u": 2.0, "width": 2.0, "b": 0.3, "t": 2.3, "kind": "window"}
    scale = min(56.0, 126.0 / 2.3)

    # True scale shift (no max(scale, 180) inflation)
    n_shift = {"u": 1.95, "width": 2.0, "b": 0.3, "t": 2.3, "kind": "window"}
    svg_shift = example._render_window_svg(example._Goal.PRIVACY, 3.0, b_op, n_shift, "street")
    assert "2,000 → 1,950 м" in svg_shift
    xs = [float(v) for v in re.findall(r'<rect x="([0-9.]+)"', svg_shift)]
    # First <rect> is background (0), second is new window, third is base window
    assert len(xs) == 3
    assert abs((xs[1] - xs[2]) - (-0.05 * scale)) < 0.2

    # Sill downward arrow outside window has length ~24px down to new sill y
    n_sill = {"u": 2.0, "width": 2.0, "b": 0.2, "t": 2.3, "kind": "window"}
    svg_sill = example._render_window_svg(example._Goal.GARDEN, 3.0, b_op, n_sill, "garden")
    m = re.search(
        r'<line x1="([0-9.]+)" y1="([0-9.]+)" x2="([0-9.]+)" y2="([0-9.]+)"[^>]*marker-end',
        svg_sill,
    )
    assert m is not None
    x1, y1, x2, y2 = (float(g) for g in m.groups())
    assert abs(x1 - x2) < 0.1
    assert abs((y2 - y1) - 24.0) < 0.2
    new_sill_y = 214.0 - 0.2 * scale
    assert abs(y2 - new_sill_y) < 0.2

    # Expansion arrows point outward: right arrow x2 > x1, left arrow x2 < x1
    n_wide = {"u": 2.0, "width": 2.2, "b": 0.3, "t": 2.3, "kind": "window"}
    svg_wide = example._render_window_svg(example._Goal.LIGHT, 3.0, b_op, n_wide, "garden")
    lines = re.findall(
        r'<line x1="([0-9.]+)" y1="([0-9.]+)" x2="([0-9.]+)" y2="([0-9.]+)"[^>]*marker-end',
        svg_wide,
    )
    assert len(lines) == 2
    r_x1, _, r_x2, _ = (float(v) for v in lines[0])
    l_x1, _, l_x2, _ = (float(v) for v in lines[1])
    assert r_x2 > r_x1
    assert l_x2 < l_x1


def test_build_example_errors_when_no_valid_blind_house(tmp_path: Path) -> None:
    data = {"houses": [_make_house("h01", blind_ok=False, oracle_ok=True)]}
    in_path = tmp_path / "data.json"
    in_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="blind"):
        example.build_example(in_path, tmp_path / "out.html")


def test_build_example_fails_on_missing_input(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        example.build_example(tmp_path / "missing.json", tmp_path / "out.html")
