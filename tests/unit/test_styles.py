"""Тесты таблицы стилей и видов кровли (gf#399, gf#452)."""

import random

import pytest
from pydantic import ValidationError

from genfacade.config import Config, StyleTable, load
from genfacade.datasets.synthetic import house, sizes
from genfacade.models import stub
from genfacade.schema import PaletteRole, RoofKind, Trim
from genfacade.train import tokens


@pytest.fixture(scope="module")
def cfg() -> Config:
    return load()


def _specs(cfg: Config, count: int) -> list:
    return [house.house(random.Random(f"house/{seed}"), cfg,  # noqa: S311 — не криптография
                        sizes.pick(seed, cfg.synthetic))[0] for seed in range(count)]


@pytest.mark.slow
def test_styles_table_drives_coherent_synthetic_houses(cfg: Config):
    """Синтетика берёт крышу, материалы и элементы из таблицы стилей: у барнхауса — только
    двускатная крыша и нет ставен, у современного — нет ставен, у шале — нет плоской крыши."""
    by_style: dict[str, list] = {}
    for spec in _specs(cfg, 300):
        by_style.setdefault(spec.style, []).append(spec)
    assert set(by_style) == set(cfg.styles.styles)
    assert all(s.roof.kind is RoofKind.GABLE for s in by_style["barnhouse"])
    assert all(not s.trim.has(Trim.SHUTTERS) for s in by_style["barnhouse"])
    assert all(not s.trim.has(Trim.SHUTTERS) for s in by_style["modern"])
    assert all(s.roof.kind is not RoofKind.FLAT for s in by_style["chalet"])
    assert all(s.roof.kind is not RoofKind.FLAT for s in by_style["classic"])


def test_synthetic_uses_diverse_roof_materials(cfg: Config):
    """gf#452: синтетика ставит разные виды кровли из библиотеки, а не только metal_roof."""
    roofs = {next(m.kind for m in spec.materials if m.id == PaletteRole.ROOF)
             for spec in _specs(cfg, 200)}
    assert {"metal_tile", "profiled_sheet", "shingle_roof", "metal_roof"} <= roofs


def test_new_styles_keep_model_vocabulary_unchanged(cfg: Config):
    """Новые стили из `[model_styles]` не добавляют новых токенов в словарь модели шага 4:
    чекпойнт работает без переобучения."""
    style_tokens = [t for t in tokens.vocabulary(cfg) if t.startswith("style:")]
    assert style_tokens == ["style:", "style:modern", "style:scandinavian", "style:chalet",
                            "style:classic"]
    assert cfg.styles.model_style("barnhouse") == "scandinavian"
    assert cfg.styles.model_style("russian") == "classic"


def test_step1_recognizes_new_styles_and_roof_materials(cfg: Config):
    """Стаб шага 1 распознаёт стили барнхаус/русский и вид материала кровли из текста."""
    barn = stub.spec_model("Одноэтажный барнхаус с фальцевой кровлей", cfg.models.spec)
    assert barn.style == "barnhouse"
    assert barn.roof.kind is RoofKind.GABLE
    assert next(m.kind for m in barn.materials if m.id == PaletteRole.ROOF) == "metal_roof"

    rus = stub.spec_model("Двухэтажный русский бревенчатый дом с мягкой кровлей", cfg.models.spec)
    assert rus.style == "russian"
    assert next(m.kind for m in rus.materials if m.id == PaletteRole.MAIN) == "log"
    assert next(m.kind for m in rus.materials if m.id == PaletteRole.ROOF) == "shingle_roof"


def test_invalid_model_style_mapping_is_refused(cfg: Config):
    """Опечатка в `[model_styles]` отлавливается при загрузке конфига."""
    raw = cfg.styles.model_dump()
    raw["model_styles"] = {"barnhouse": "unknown_style"}
    with pytest.raises(ValidationError):
        StyleTable(**raw)
