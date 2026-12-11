"""Цветовая гармония OKLCH, палитры стилей и акцент обрамления (gf#510)."""

import random
import re

import pytest

from genfacade import metrics
from genfacade.datasets.synthetic import house as synthetic
from genfacade.datasets.synthetic import sizes
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import Element, ElementClass, PaletteRole

HEX = re.compile(r"^#[0-9a-f]{6}$")
ACCENT = "#2b3d30"


def _fill_of(svg: str, element_id: str) -> str:
    """Заливка прямоугольника элемента с этим data-id на листе SVG."""
    tags = re.findall(r"<rect [^>]*>", svg)
    tag = next(tag for tag in tags if f'data-id="{element_id}"' in tag)
    return re.search(r'fill="([^"]+)"', tag).group(1)


def _with_blind(sheet, material: PaletteRole):
    """Копия листа, где у первого окна есть ставня из материала палитры."""
    copied = sheet.model_copy(deep=True)
    facade = copied.facades[0]
    window = next(e for e in facade.elements if e.cls is ElementClass.WINDOW)
    blind = Element(id="gf510-blind", cls=ElementClass.BLIND, x_m=window.x_m,
                    y_m=window.y_m, w_m=0.3, h_m=window.h_m, parent=window.id,
                    material=material)
    facade.elements.append(blind)
    return copied, blind


def _colors(spec) -> dict[PaletteRole, str]:
    """Палитра дома: каждая роль с явным цветом #rrggbb."""
    palette = {}
    for material in spec.materials:
        assert material.color is not None and HEX.fullmatch(material.color)
        palette[PaletteRole(material.id)] = material.color
    assert set(palette) == set(PaletteRole)
    return palette


def _synthetic_palettes(cfg) -> dict[str, list[dict[PaletteRole, str]]]:
    """Палитры синтетики по стилям на фиксированных seed."""
    by_style: dict[str, list[dict[PaletteRole, str]]] = {
        name: [] for name in cfg.styles.styles}
    for seed in range(120):
        spec, _ = synthetic.house(random.Random(f"palette/{seed}"),  # noqa: S311
                                  cfg, sizes.pick(seed, cfg.synthetic))
        assert spec.accent_trim is not None and HEX.fullmatch(spec.accent_trim)
        by_style[spec.style].append(_colors(spec))
    return by_style


def test_color_harmony_scores_and_synthetic_palettes(cfg, house):
    import genfacade.metrics.color_harmony as color_harmony

    assert metrics.score is color_harmony.score

    white = color_harmony.hex_to_oklch("#ffffff")
    assert white[0] == pytest.approx(1.0, abs=1e-3)
    assert white[1] == pytest.approx(0.0, abs=1e-3)
    red = color_harmony.hex_to_oklch("#ff0000")
    assert red[0] == pytest.approx(0.62799, abs=2e-3)
    assert red[1] == pytest.approx(0.25764, abs=2e-3)
    assert red[2] == pytest.approx(29.23, abs=0.05)
    assert color_harmony.hex_to_lab("#ff0000") == pytest.approx(
        (53.2408, 80.0925, 67.2032), abs=1e-2)
    for color in ("#ffffff", "#000000", "#ff0000", "#2b3d30", "#e6decb"):
        assert color_harmony.oklch_to_hex(*color_harmony.hex_to_oklch(color)) == color
        assert color_harmony.lab_to_hex(*color_harmony.hex_to_lab(color)) == color
    assert color_harmony.delta_e00(
        (50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485)) == pytest.approx(2.0425, abs=1e-4)

    classic = {PaletteRole.MAIN: "#e6decb", PaletteRole.PLINTH: "#7b766e",
               PaletteRole.ACCENT: "#f5f3ee", PaletteRole.TRIM: "#f5f3ee",
               PaletteRole.ROOF: "#464a50"}
    acid = {PaletteRole.MAIN: "#00ff00", PaletteRole.PLINTH: "#ff00ff",
            PaletteRole.ACCENT: "#ffff00", PaletteRole.TRIM: "#00ffff",
            PaletteRole.ROOF: "#ff0000"}
    washed = {PaletteRole.MAIN: "#d0d0d0", PaletteRole.PLINTH: "#d4d4d4",
              PaletteRole.ACCENT: "#cccccc", PaletteRole.TRIM: "#d2d2d2",
              PaletteRole.ROOF: "#cecece"}
    verified = color_harmony.score(classic, style="classic")
    assert verified >= 0.6
    assert color_harmony.score(classic) >= 0.6
    assert 0.0 <= color_harmony.score(acid) <= 0.35
    assert 0.0 <= color_harmony.score(washed) <= 0.35
    assert verified > color_harmony.score(acid)
    assert verified > color_harmony.score(washed)

    by_style = _synthetic_palettes(cfg)
    assert all(by_style.values())
    for style, palettes in by_style.items():
        assert len({palette[PaletteRole.MAIN] for palette in palettes}) >= 3
        assert all(color_harmony.score(palette, style=style) >= 0.6 for palette in palettes)

    first, _ = synthetic.house(random.Random("palette/7"),  # noqa: S311
                               cfg, sizes.pick(7, cfg.synthetic))
    second, _ = synthetic.house(random.Random("palette/7"),  # noqa: S311
                                cfg, sizes.pick(7, cfg.synthetic))
    assert ([(m.id, m.color) for m in first.materials]
            == [(m.id, m.color) for m in second.materials])
    assert first.accent_trim == second.accent_trim

    old, old_blind = _with_blind(house, PaletteRole.TRIM)
    old.spec.materials = [m.model_copy(update={"color": None}) for m in old.spec.materials]
    old_svg = sheet_svg(old, cfg)
    old_door = next(e for e in old.facades[0].elements if e.cls is ElementClass.DOOR)
    assert _fill_of(old_svg, old_door.id) == cfg.library.class_fill[ElementClass.DOOR]
    trim_kind = next(m.kind for m in old.spec.materials if m.id == PaletteRole.TRIM)
    assert _fill_of(old_svg, old_blind.id) == cfg.library.kinds[trim_kind]

    fresh, blind = _with_blind(house, PaletteRole.TRIM)
    fresh.spec.accent_trim = ACCENT
    fresh_svg = sheet_svg(fresh, cfg)
    door = next(e for e in fresh.facades[0].elements if e.cls is ElementClass.DOOR)
    assert _fill_of(fresh_svg, door.id) == ACCENT
    assert _fill_of(fresh_svg, blind.id) == ACCENT
    parsed, _ = parse_sheet_svg(fresh_svg)[0]
    assert next(e for e in parsed if e.id == blind.id).material == PaletteRole.TRIM
