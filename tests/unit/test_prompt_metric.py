"""Тесты метрики соответствия текстовому описанию (gf#400)."""

import pytest

from genfacade.config import load
from genfacade.metrics import prompt, table
from genfacade.schema import Element, ElementClass


@pytest.fixture(scope="module")
def cfg():
    return load()


def _with_windows_by_door(house):
    """Ставит на первую сторону дверь по центру и два окна по бокам от неё."""
    f0 = house.facades[0]
    els = [
        Element(id="d1", cls=ElementClass.DOOR, x_m=4.5, y_m=0.5, w_m=0.9, h_m=2.1, floor=1),
        Element(id="w1", cls=ElementClass.WINDOW, x_m=1.5, y_m=1.1, w_m=1.2, h_m=1.5, floor=1),
        Element(id="w2", cls=ElementClass.WINDOW, x_m=7.0, y_m=1.1, w_m=1.2, h_m=1.5, floor=1),
    ]
    return house.model_copy(update={"facades": [f0.model_copy(update={"elements": els}),
                                                *house.facades[1:]]})


def test_spatial_and_count_claims_checked_on_svg(house, cfg):
    """Метрика проверяет по SVG-листу счёт окон на этаже и окна по бокам от двери."""
    sheet = _with_windows_by_door(house)
    ev = prompt.evaluate("Одноэтажный дом, два окна на первом этаже, окна по бокам от двери",
                         sheet, cfg)
    assert ev.score == pytest.approx(1.0)
    assert ev.coverage == pytest.approx(1.0)

    wrong = prompt.evaluate("Три окна на первом этаже, окна по бокам от двери", sheet, cfg)
    assert wrong.score == pytest.approx(0.5)


def test_unverifiable_claims_separated_and_coverage_computed(house, cfg):
    """Непроверяемые детали выделяются отдельно, датчик coverage = verifiable / total."""
    ev = prompt.evaluate("Одноэтажный дом, уютный сад, вид на озеро", house, cfg)
    assert len(ev.unverifiable) == 2
    assert ev.coverage == pytest.approx(1 / 3)
    assert ev.score == pytest.approx(1.0)

    empty = prompt.evaluate("", house, cfg)
    assert empty.score is None and empty.coverage == 0.0


def test_prompts_catalog_and_table_integration(house, cfg):
    """Набор markup/prompts.toml загружается и колонки prompt/prompt_coverage есть в table.row."""
    catalog = prompt.load_prompts(cfg)
    assert len(catalog) >= 15
    assert any(v["origin"] == "manual" for v in catalog.values())
    assert any(v["origin"] == "template" for v in catalog.values())
    assert "prompt" in table.COLUMNS and "prompt_coverage" in table.COLUMNS

    items = [table.Item("h1", _with_windows_by_door(house), [])]
    ref = table.reference(items, cfg)
    row = table.row(items, ref, cfg, prompts={"h1": "Одноэтажный дом, окна по бокам от двери"})
    assert row["prompt"] == pytest.approx(1.0)
    assert row["prompt_coverage"] == pytest.approx(1.0)


def test_human_agreement_protocol_metrics():
    """Протокол согласия с людьми считает Спирмена, ROC-AUC, точность и каппу Флейса."""
    scores = [0.95, 0.85, 0.20, 0.10]
    votes = [[1, 1, 1], [1, 1, 0], [0, 0, 1], [0, 0, 0]]
    got = prompt.human_agreement(scores, votes)
    assert got["roc_auc"] == pytest.approx(1.0)
    assert got["accuracy"] == pytest.approx(1.0)
    assert got["spearman"] > 0.9
    assert got["fleiss_kappa"] > 0.0
