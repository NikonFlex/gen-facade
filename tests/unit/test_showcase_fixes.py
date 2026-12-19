"""Регрессионные тесты по итогам аудита 100 домов (gf#776):
1) цвета 2D↔3D (`hatch.py` patternTransform и цвет плоской крыши в `house3d.py`);
2) отсутствие незакрытых вертикальных щелей в многокрылых 3D-крышах (`roof.py` / `house3d.py`);
3) запрет мелких лоскутков и разрезания проёмов акцентной отделкой (`validate.py`).
"""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

from genfacade import accent_repair, config, pipeline, roof
from genfacade.plan.preprocess import preprocess
from genfacade.render import hatch
from genfacade.render.house3d import house_3d
from genfacade.render.svg import pen_for, sheet_svg
from genfacade.schema import (
    ElementClass,
    MaterialZone,
    Mode,
    RoofKind,
    WallGable,
    ZoneRole,
)
from genfacade.train import constraints
from genfacade.viewer import houses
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


def test_clean_defective_accents_drops_slivers_and_window_cuts(house, cfg) -> None:
    f = house.facades[0]
    base = [z for z in f.zones if z.role is not ZoneRole.ACCENT]
    sliver = MaterialZone.rect(ZoneRole.ACCENT, "accent", (0.0, 0.5, 0.4, 1.5))
    win = next(e for e in f.elements if e.cls is ElementClass.WINDOW)
    mid_x = win.x_m + win.w_m / 2
    cutter = MaterialZone.rect(ZoneRole.ACCENT, "accent", (0.0, 0.5, mid_x, house.spec.eaves_m))
    dirty = house.model_copy(
        update={"facades": [f.model_copy(update={"zones": [*base, sliver, cutter]}),
                            *house.facades[1:]]}
    )
    cleaned = accent_repair.clean_defective_accents(dirty, cfg)
    accents = [z for z in cleaned.facades[0].zones if z.role is ZoneRole.ACCENT]
    assert accents == []


def test_studio_thumb_prefers_vector_sheet_over_png() -> None:
    url = houses._thumb("sc-004-demo", {"sheet_json": "sheet.json", "preview": "preview.png"})
    assert url == "/api/runs/sc-004-demo/sheet.svg"


def test_constraints_max_accents_is_two() -> None:
    assert constraints.MAX_ACCENTS == 2


def test_merged_gable_hides_cornice_seam_in_2d_svg(house, cfg) -> None:
    gable_spec = house.spec.model_copy(
        update={
            "roof": house.spec.roof.model_copy(
                update={"kind": RoofKind.GABLE, "pitch_deg": 30.0, "overhang_m": 0.45}
            )
        }
    )
    sheet = house.model_copy(update={"spec": gable_spec})
    root = ElementTree.fromstring(sheet_svg(sheet, cfg))
    merged_sides = set(roof.merged_walls(sheet))
    assert merged_sides
    for g in root.iterfind(".//{*}g[@data-side]"):
        if int(g.get("data-side") or -1) not in merged_sides:
            continue
        for rect in g.iterfind(".//{*}rect[@data-cls='cornice']"):
            assert rect.get("class") == "trim-frame"
            assert rect.get("fill") == "none"


def test_wall_gable_front_overhang_matches_host_overhang(house) -> None:
    spec = house.spec.model_copy(
        update={
            "roof": house.spec.roof.model_copy(
                update={"kind": RoofKind.GABLE, "pitch_deg": 30.0, "overhang_m": 0.45}
            )
        }
    )
    wg = WallGable(side=0, x0_m=2.0, x1_m=8.0, pitch_deg=35.0)
    sheet = house.model_copy(update={"spec": spec, "wall_gables": [wg]})
    built = roof.roofs(sheet)
    assert built is not None and len(built.parts) >= 2
    assert built.parts[-1].gable_overhang == built.parts[0].overhang
