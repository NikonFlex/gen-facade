"""Регрессионные тесты по итогам аудита 100 домов (gf#776):
1) цвета 2D↔3D (`hatch.py` patternTransform и цвет плоской крыши в `house3d.py`);
2) отсутствие незакрытых вертикальных щелей в многокрылых 3D-крышах (`roof.py` / `house3d.py`);
3) запрет мелких лоскутков и разрезания проёмов акцентной отделкой (`validate.py`).
"""

from __future__ import annotations

from pathlib import Path

from genfacade import config, pipeline, roof
from genfacade.plan.preprocess import preprocess
from genfacade.render import hatch
from genfacade.render.house3d import house_3d
from genfacade.render.svg import pen_for
from genfacade.schema import (
    ElementClass,
    MaterialZone,
    Mode,
    RoofKind,
    Rule,
    ZoneRole,
)
from genfacade.train import constraints
from genfacade.validate import validate
from tools.showcase_plans import PROCEDURAL_BY_NAME, render_plan_svg


def _count_unclosed_roof_gaps(m3d: dict) -> int:
    """Число незакрытых вертикальных щелей между соседними скатами внутри контура."""
    return len(
        roof.seam_walls(
            m3d["roof"]["faces"] or [],
            m3d["corners"],
            m3d["roof"]["above"] or [],
        )
    )


def test_hatch_pattern_uses_centimeter_scale_transform() -> None:
    cfg = config.load()
    node = hatch.pattern("siding", cfg.library.patterns["siding"], "#3f4244", 0.35)
    assert node.get("patternTransform") == "scale(0.01)"
    assert float(node.get("width") or 0) >= 10.0
    assert float(node.get("height") or 0) >= 10.0


def test_flat_roof_3d_keeps_palette_color_and_material(house, cfg) -> None:
    flat_spec = house.spec.model_copy(
        update={"roof": house.spec.roof.model_copy(update={"kind": RoofKind.FLAT})}
    )
    sheet = house.model_copy(update={"spec": flat_spec, "wings": [], "roofs": []})
    pen = pen_for(sheet, cfg)
    m3d = house_3d(sheet, cfg)
    assert m3d["roof"]["color"] == pen.colors[pen.roof]
    assert m3d["roof"]["material"] == pen.roof


def test_multi_wing_roofs_have_no_unclosed_vertical_gaps(house, cfg) -> None:
    presets = Path(__file__).resolve().parents[1] / "fixtures" / "presets"
    cases = [
        ((presets / "14_porch_recess_12x9.svg").read_text(encoding="utf-8"), RoofKind.HIP, 3),
        ((presets / "09_U_wide_16x10.svg").read_text(encoding="utf-8"), RoofKind.SHED, 2),
        (render_plan_svg(PROCEDURAL_BY_NAME["proc_01_z_villa_15x11.svg"]), RoofKind.HIP, 2),
        (render_plan_svg(PROCEDURAL_BY_NAME["proc_04_pinwheel_14x14.svg"]), RoofKind.GABLE, 2),
    ]
    for svg, roof_kind, floors in cases:
        plan = preprocess(svg, Mode.WITH_OPENINGS, cfg.plan)
        spec = house.spec.model_copy(
            update={
                "floors": floors,
                "floor_heights_m": [2.75] * floors,
                "eaves_m": 0.5 + 2.75 * floors,
                "wing_floors": 1,
                "roof": house.spec.roof.model_copy(
                    update={"kind": roof_kind, "pitch_deg": 30.0, "overhang_m": 0.45}
                ),
            }
        )
        sheet = pipeline.walls(spec, plan, cfg.plan.parts)
        m3d = house_3d(sheet, cfg)
        assert _count_unclosed_roof_gaps(m3d) == 0, f"{roof_kind.value} {floors}f"


def test_validate_rejects_tiny_accent_sliver_and_window_cut(house, cfg) -> None:
    f = house.facades[0]
    base = [z for z in f.zones if z.role is not ZoneRole.ACCENT]
    # 1. Крошечный лоскуток 0.4 × 1.0 м на углу (упирается в x=0, но слишком узкий)
    sliver = MaterialZone.rect(ZoneRole.ACCENT, "accent", (0.0, 0.5, 0.4, 1.5))
    f_sliver = f.model_copy(update={"zones": [*base, sliver]})
    s_sliver = house.model_copy(update={"facades": [f_sliver, *house.facades[1:]]})
    rules_sliver = {v.rule for v in validate(s_sliver, cfg.checks)}
    assert Rule.FINISH in rules_sliver

    # 2. Зона accent, край которой режет окно пополам
    win = next(e for e in f.elements if e.cls is ElementClass.WINDOW)
    mid_x = win.x_m + win.w_m / 2
    cutter = MaterialZone.rect(ZoneRole.ACCENT, "accent", (0.0, 0.5, mid_x, house.spec.eaves_m))
    f_cut = f.model_copy(update={"zones": [*base, cutter]})
    s_cut = house.model_copy(update={"facades": [f_cut, *house.facades[1:]]})
    rules_cut = {v.rule for v in validate(s_cut, cfg.checks)}
    assert Rule.FINISH in rules_cut


def test_constraints_max_accents_is_two() -> None:
    assert constraints.MAX_ACCENTS == 2
