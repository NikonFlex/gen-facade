"""Общие фикстуры: всё — на одном простом доме (tests/simple_house.py, gf#58).

Дом и фасады — стабы моделей (genfacade/models/): один этаж, плоская крыша (других крыш
пока нет — хозяин 01.10).
"""

import json
from importlib.util import find_spec
from itertools import count

import pytest
from contours import only, only_toml
from simple_house import SIMPLE
from slow_report import Timings

from genfacade import config, pipeline
from genfacade.datasets.synthetic import batch
from genfacade.metrics import calibrate, visual
from genfacade.models import step1_lora, stub
from genfacade.pipeline import walls
from genfacade.plan.preprocess import preprocess
from genfacade.schema import (
    ContourKind,
    Description,
    FacadeSheet,
    Mode,
    Sample,
    Source,
    Split,
    TextKind,
)

LIMIT = "slow_after_s"  # порог долгого теста — в pyproject.toml (gf#443)
_timings = Timings()


def pytest_addoption(parser):
    parser.addini(LIMIT, "тест быстрого набора дольше, с, — кандидат в метку slow (gf#443)")


def pytest_runtest_logreport(report):
    _timings.add(report.nodeid, report.when, report.duration, report.keywords)


def pytest_terminal_summary(terminalreporter, config):
    """Тесты без метки slow дольше порога — строкой в выводе хука и CI: их пометить."""
    limit = float(config.getini(LIMIT))
    if found := _timings.unmarked_over(limit):
        terminalreporter.write_sep("-", f"дольше {limit:g} с без метки slow (gf#443)")
        for nodeid, seconds in found:
            terminalreporter.write_line(f"{seconds:6.1f} с  {nodeid}")


# Обучение и модель — в группе [train] с torch; CI её не ставит, и там эти тесты не собираются.
collect_ignore = [] if find_spec("torch") else [
    "unit/test_fit.py", "unit/test_sampling.py", "unit/test_evaluate.py"]
# FID и KID — в группе [visual] с torch-fidelity; CI её не ставит.
collect_ignore += [] if find_spec("torch_fidelity") else ["unit/test_visual.py"]


@pytest.fixture(autouse=True, scope="session")
def no_inception():
    """FID и KID в таблице — None: Inception на CPU — секунды на растр, а torch есть не везде.
    Прибор FID/KID проверяет tests/unit/test_visual.py, вызывая его напрямую. Подмена — на всю
    сессию: фикстура модуля поднимается раньше фикстуры теста, и при подмене на тест калибровка
    `calibrated` (test_metrics) считала FID через Inception — 572 с из 13 минут прогона (gf#282)."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(visual, "available", lambda: False)
        yield


@pytest.fixture(scope="module")
def half_val(tmp_path_factory):
    """Сборка синтетических домов в своём конфиге, половина — в val: houses → конфиг."""
    def build(houses: int) -> config.Config:
        root = tmp_path_factory.mktemp("synthetic")
        folder = root / "cfg"
        folder.mkdir()
        (folder / "data.toml").write_text(f'[paths]\nsamples_dir = "{root / "data"}"\n')
        (folder / "synthetic.toml").write_text(
            "[build]\nval_share = 0.5\n" + only_toml(ContourKind.RECT))
        cfg = config.load(folder)
        batch.run(range(houses), cfg)
        return cfg
    return build


@pytest.fixture(autouse=True, scope="session")
def stub_layout():
    """Конвейер — на стабе шага 4, даже если в data/models лежит обученная модель: тесты не
    зависят от файлов на диске. Тест модели подменяет `pipeline.trained_model` сам. На всю
    сессию — как `no_inception`: иначе фикстура модуля успевает поднять модель с диска."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(step1_lora.ADAPTER_ENV_VAR, "")
        patch.setattr(pipeline, "trained_model", lambda settings: None)
        yield


@pytest.fixture(scope="session")
def cfg() -> config.Config:
    """Настройки пакета по умолчанию."""
    return config.load()


@pytest.fixture(scope="session")
def rect_cfg(cfg) -> config.Config:
    """Настройки пакета, при которых синтетика — только прямоугольные дома (ступень 1)."""
    return only(cfg, ContourKind.RECT)


@pytest.fixture
def at(tmp_path):
    """Настройки с корнем данных в tmp_path/<имя>; extra — свои строки synthetic.toml,
    train — свои строки train.toml."""
    made = count()

    def load(name: str, extra: str = "", train: str = "") -> config.Config:
        folder = tmp_path / f"cfg-{name}-{next(made)}"
        folder.mkdir()
        (folder / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / name}"\n')
        (folder / "synthetic.toml").write_text(extra)
        (folder / "train.toml").write_text(train)
        return config.load(folder)

    return load


@pytest.fixture
def preprocess_svg(cfg):
    """Препроцессор с настройками по умолчанию: текст SVG или путь → Plan."""
    def run(svg=SIMPLE, mode=Mode.WITH_OPENINGS):
        return preprocess(svg, mode, cfg.plan)

    return run


@pytest.fixture
def simple_svg():
    """Текст простого плана с заменами: (было, стало), … — испортить план для теста отказа."""
    def edit(*replacements: tuple[str, str]) -> str:
        text = SIMPLE.read_text()
        for old, new in replacements:
            assert old in text, old
            text = text.replace(old, new)
        return text

    return edit


@pytest.fixture
def lay_out(cfg):
    """Простой дом после шагов 1–4: стаб шага 1 → план → стены с силуэтами → стаб шага 4.

    svg — план вместо простого, text — описание дома для стаба шага 1.
    """
    def run(mode: Mode = Mode.WITH_OPENINGS, svg=SIMPLE, text: str = "") -> FacadeSheet:
        plan = preprocess(svg, mode, cfg.plan)
        house = stub.spec_model(text, cfg.models.spec)
        return stub.layout_all(walls(house, plan), stub.LayoutContext(house, mode, text))

    return run


@pytest.fixture
def house(lay_out) -> FacadeSheet:
    """Простой дом после шагов 1–4 — как его рисует лист (шаг 6)."""
    return lay_out()


@pytest.fixture
def real(house, monkeypatch):
    """Четыре реальных дома — копии простого."""
    houses = {f"h{i}": house for i in range(4)}
    monkeypatch.setattr(calibrate, "houses", lambda source, split, count, cfg: houses)
    return houses


@pytest.fixture
def sample(house, preprocess_svg) -> Sample:
    """Простой дом как пример датасета: план, эталонные фасады, одно описание."""
    text = Description(kind=TextKind.MANUAL, text="A simple one-storey house with a flat roof.")
    return Sample(id="simple_house", source=Source.SYNTHETIC, split=Split.TRAIN,
                  plan=preprocess_svg(), sheet=house, texts=[text])


@pytest.fixture
def raw_house(lay_out) -> dict:
    """Простой дом как словарь — портить поля в тестах схемы."""
    return json.loads(lay_out().model_dump_json())
