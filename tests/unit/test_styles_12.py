"""12 архитектурных стилей: матрица совместимости, темы-якоря и сквозная синтетика (gf#514).

Проверяется наблюдаемое: таблица стилей из `docs/styles-research.md`, балл
`metrics/color_harmony.py` у каждой темы, отображение в словарь модели шага 4, согласованность
весов (ставни, наличники, свесы, переплёты, двери), обработка свесов стиля в `house._roof` и
сборка с рендером листа для каждого из 12 стилей.
"""

import random
import re

import pytest
from pydantic import ValidationError

from genfacade import color_harmony
from genfacade.config import Config, PaletteTheme, StyleRule, load
from genfacade.datasets.synthetic import build, house
from genfacade.models import stub
from genfacade.render.svg import sheet_svg
from genfacade.schema import ElementClass, Mode, PaletteRole, RoofKind, WindowGrid
from genfacade.train import tokens

STYLES = (
    "classic", "modern", "scandinavian", "barnhouse", "chalet", "russian",
    "russian_timber", "american", "craftsman", "prairie", "mediterranean", "english",
)
BASE_STYLES = {"classic", "modern", "scandinavian", "chalet"}
# Характерные пары «схема переплёта / вид двери» из docs/styles-research.md §3.4–3.11.
GRID_DOOR_PAIRS = {
    "american": (WindowGrid.COLONIAL, "colonial_transom"),
    "craftsman": (WindowGrid.CRAFTSMAN, "craftsman_glass"),
    "prairie": (WindowGrid.PRAIRIE, "modern_strip"),
    "mediterranean": (WindowGrid.ARCH_FAN, "arched_plank"),
    "scandinavian": (None, "scandi_top_glass"),
    "modern": (None, "modern_strip"),
}
NO_GRIDS = {WindowGrid.COLONIAL, WindowGrid.ARCH_FAN}
HEX = re.compile(r"^#[0-9a-f]{6}$")
SEED = 0  # план одного seed одинаков для всех стилей: у него есть и окна, и вход


@pytest.fixture(scope="module")
def cfg() -> Config:
    return load()


def _only(cfg: Config, style: str) -> Config:
    """Настройки с одним стилем в таблице — синтетика гарантированно берёт именно его."""
    table = cfg.styles.model_copy(update={"styles": {style: cfg.styles.styles[style]}})
    return cfg.model_copy(update={"styles": table})


def _check_themes_and_mapping(cfg: Config) -> None:
    """Темы-якоря: >= 3 на стиль и балл гармонии; стиль — в базовую четвёрку словаря модели."""
    for style in STYLES:
        rule = cfg.styles.styles[style]
        assert cfg.styles.model_style(style) in BASE_STYLES, style
        assert len(rule.theme) >= 3, f"{style}: тем {len(rule.theme)}"
        for theme in rule.theme:
            assert HEX.fullmatch(theme.accent_trim), (style, theme.name)
            assert color_harmony.score(theme.colors, style=style) >= 0.6, (style, theme.name)


def _check_overhangs_and_matrix(cfg: Config) -> None:
    """Матрица совместимости: свесы, ставни, наличники, переплёты и двери стиля."""
    for style in STYLES:
        rule = cfg.styles.styles[style]
        assert rule.overhang_m is not None, f"{style}: нет overhang_m"
        assert rule.gable_overhang_m is not None, f"{style}: нет gable_overhang_m"
        assert rule.window_grid, f"{style}: нет window_grid"
        assert all(w > 0 for w in rule.window_grid.values()), style

    for style in ("barnhouse", "modern"):
        rule = cfg.styles.styles[style]
        assert rule.trim.shutters == {"none": 1}, f"{style}: ставни {rule.trim.shutters}"
        assert not {"pediment", "segment"} & set(rule.trim.casing), style
        assert rule.overhang_m == 0.0 and rule.gable_overhang_m == 0.0, style
        assert not NO_GRIDS & set(rule.window_grid), f"{style}: {sorted(rule.window_grid)}"

    for style in ("chalet", "prairie", "craftsman"):
        assert 0.8 <= cfg.styles.styles[style].overhang_m <= 1.2, style

    for style, (grid, door) in GRID_DOOR_PAIRS.items():
        rule = cfg.styles.styles[style]
        if grid is not None:
            assert grid in rule.window_grid, (style, grid)
        assert rule.trim.door.get(door, 0) > 0, (style, door)


def _roof_of(cfg: Config, kind: RoofKind, overhang: float | None,
             gable: float | None) -> object:
    """Крыша стиля с заданными свесами: вид и уклон — только этот, чтобы жребий не мешал."""
    rule = cfg.styles.styles["classic"].model_copy(update={
        "roof_weights": {kind: 1.0},
        "pitch_deg": {} if kind is RoofKind.FLAT else {kind: 30.0},
        "overhang_m": overhang,
        "gable_overhang_m": gable,
    })
    return house._roof(random.Random(0), rule, cfg)  # noqa: SLF001,S311 — не криптография


def _check_roof_overhangs(cfg: Config) -> None:
    """Свесы стиля переопределяют крышу: у плоской их нет, у вальмовой нет фронтона."""
    shape = cfg.models.spec.roof_shape
    roof = _roof_of(cfg, RoofKind.GABLE, 0.9, 0.4)
    assert roof.overhang_m == pytest.approx(0.9)
    assert roof.gable_overhang_m == pytest.approx(0.4)

    roof = _roof_of(cfg, RoofKind.GABLE, 0.0, 0.0)
    assert roof.overhang_m == 0.0 and roof.gable_overhang_m == 0.0

    roof = _roof_of(cfg, RoofKind.GABLE, None, None)
    assert roof.overhang_m == pytest.approx(shape.overhang_m[RoofKind.GABLE])
    assert roof.gable_overhang_m == shape.gable_overhang_m.get(RoofKind.GABLE)

    roof = _roof_of(cfg, RoofKind.FLAT, 0.9, 0.4)
    assert roof.overhang_m == 0.0 and roof.gable_overhang_m is None

    roof = _roof_of(cfg, RoofKind.HIP, 0.9, 0.4)
    assert roof.overhang_m == pytest.approx(0.9)
    assert roof.gable_overhang_m is None


def _check_invalid_styles(cfg: Config) -> None:
    """Опечатки стиля ловятся загрузкой конфига, а не рисунком листа."""
    raw = cfg.styles.styles["classic"].model_dump()
    with pytest.raises(ValidationError):
        StyleRule(**{**raw, "window_grid": {WindowGrid.NONE: 0.0}})
    with pytest.raises(ValidationError):
        StyleRule(**{**raw, "window_grid": {"unknown_grid": 1.0}})

    theme = cfg.styles.styles["classic"].theme[0].model_dump()
    colors = dict(theme["colors"])
    colors.pop(PaletteRole.ROOF)
    with pytest.raises(ValidationError):
        PaletteTheme(**{**theme, "colors": colors})
    with pytest.raises(ValidationError):
        PaletteTheme(**{**theme, "accent_trim": "red"})

    data = cfg.model_dump()
    data["styles"]["styles"]["classic"]["trim"]["door"]["wooden_arch"] = 1.0
    with pytest.raises(ValidationError):
        Config(**data)


def _check_recognition(cfg: Config) -> None:
    """Стаб шага 1 распознаёт каждый из 12 стилей по слову из `[spec.style_words]`."""
    for style in STYLES:
        words = cfg.models.spec.style_words.get(style)
        assert words, f"{style}: нет слов в [spec.style_words]"
        spec = stub.spec_model(f"Дом в стиле {words[0]}", cfg.models.spec)
        assert spec.style == style, (style, words[0], spec.style)


@pytest.mark.slow
def test_twelve_styles_matrix_palettes_and_synthetic_render(cfg: Config):
    """R1–R8: таблица 12 стилей, темы, матрица, свесы и дом каждого стиля на листе."""
    found = sorted(cfg.styles.styles)
    assert len(found) == 12 and set(found) == set(STYLES), (
        f"expected 12 architectural styles {list(STYLES)}, got {found}")

    _check_themes_and_mapping(cfg)
    _check_overhangs_and_matrix(cfg)
    _check_roof_overhangs(cfg)
    _check_invalid_styles(cfg)
    _check_recognition(cfg)

    vocab = set(tokens.vocabulary(cfg))
    for style in STYLES:
        styled = cfg.styles.styles[style]
        sheet = build.sample(SEED, _only(cfg, style)).sheet
        spec = sheet.spec
        assert spec.style == style, (style, spec.style)
        assert spec.accent_trim is not None and HEX.fullmatch(spec.accent_trim), style
        assert all(m.color is not None and HEX.fullmatch(m.color) for m in spec.materials), style

        roof = spec.roof
        if roof.kind is RoofKind.FLAT:
            assert roof.overhang_m == 0.0 and roof.gable_overhang_m is None, style
        else:
            assert roof.overhang_m == pytest.approx(styled.overhang_m), (style, roof.kind)
            if roof.kind is RoofKind.HIP:
                assert roof.gable_overhang_m is None, style
            else:
                assert roof.gable_overhang_m == pytest.approx(styled.gable_overhang_m), (
                    style, roof.kind)

        windows = [e for f in sheet.facades for e in f.elements
                   if e.cls is ElementClass.WINDOW]
        doors = [e for f in sheet.facades for e in f.elements if e.cls is ElementClass.DOOR]
        assert windows and doors, style
        muntins = [w.variant.muntin for w in windows if w.variant is not None]
        assert muntins and all(m in styled.window_grid for m in muntins), style
        assert spec.trim.door in cfg.derive.door, (style, spec.trim.door)

        cond = tokens.condition(sheet, Mode.WITH_OPENINGS, cfg)
        assert set(cond) <= vocab, style
        assert f"style:{cfg.styles.model_style(style)}" in cond, style

        svg = sheet_svg(sheet, cfg)
        assert 'class="facade"' in svg, style
