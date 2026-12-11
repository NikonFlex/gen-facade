"""Датчик плотности окон на стену и отбор в «лучшем из N» глухого режима (gf#270).

Один тест на всю задачу (RED): первой проверкой идёт отбор кандидатов конвейера — он падает с
маркером `blind_density_selection_missing`, пока отбор не умеет отличать полупустой дом от
нормально остеклённого. Только после него импортируется реализация датчика и прибора.

Ожидаемый интерфейс (его реализует GREEN):
- `genfacade/metrics/blind_density.py`: enum WallLengthBand, FloorGroup, SideGroup, SideRole;
  `group_averages(sheets, cfg)` — среднее число окон на стену по total/length/floor/side_group/
  side_role без выпадения стен с нулём окон (пустая группа — None); `compare_folders(model,
  reference, cfg)` — отчёт с секциями model/reference/delta; `house_density_score(sheet, target)`;
  `report_json`/`report_markdown` для файлового вывода; config `cfg.metrics.blind_density`
  (short_max_m = 6.0, medium_max_m = 10.0).
- `tools/blind_density_probe.py`: `main(argv)` — сравнение двух папок листов с `--format json|
  markdown`; `selftest() -> int` — самопроверка на двух временных папках.
"""

import importlib
import json
from pathlib import Path

import numpy
import pytest
from simple_house import SIMPLE
from test_layout_model import _tuned

from genfacade import pipeline
from genfacade.metrics import measures
from genfacade.models import stub
from genfacade.plan.preprocess import preprocess
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    Mode,
    Side,
    SideFacade,
)
from genfacade.train.tokens import Answer, TokenError

MARKER = "blind_density_selection_missing"
GROUPS = ("short", "medium", "long", "first", "upper", "entrance", "other", "back", "side")


def _glazed(bare, mode=Mode.BLIND):
    """Годный ответ стаба: стены дома с элементами и зонами."""
    return stub.layout_all(bare, stub.LayoutContext(bare.spec, mode, ""))


def _half_empty(bare, mode=Mode.BLIND):
    """Годный, но полупустой ответ: окна остались только на входной стене."""
    sheet = _glazed(bare, mode)
    facades = []
    for f in sheet.facades:
        if f.side.has_entrance:
            facades.append(f)
            continue
        gone = {e.id for e in f.elements if e.cls is ElementClass.WINDOW}
        facades.append(
            f.model_copy(
                update={
                    "elements": [e for e in f.elements if e.id not in gone and e.parent not in gone]
                }
            )
        )
    return sheet.model_copy(update={"facades": facades})


def _realistic(bare, mode=Mode.BLIND):
    """Годный ответ с реалистичной плотностью: по два окна на каждую стену простого дома."""
    sheet = _glazed(bare, mode)
    extra = {0: (4.6, 1.2), 1: (0.6, 1.0), 2: (6.0, 2.0), 3: (0.4, 1.5)}
    facades = []
    for f in sheet.facades:
        x, w = extra[f.side.index]
        window = Element(
            id=f"extra_{f.side.index}",
            cls=ElementClass.WINDOW,
            x_m=x,
            y_m=1.05,
            w_m=w,
            h_m=1.925,
            floor=1,
            variant={"kind": "regular", "cols": 2, "rows": 2},
        )
        facades.append(f.model_copy(update={"elements": [*f.elements, window]}))
    return sheet.model_copy(update={"facades": facades})


def _counts(sheet):
    return [len(measures.windows(f)) for f in sheet.facades]


class Fake:
    """Подмена обученной модели: ответы очереди, TokenError — неразобранный ответ."""

    path = Path("fake-blind-density")

    def __init__(self, *answers):
        self.queue = list(answers)

    def prompt(self, bare, mode, cfg):
        return mode

    def answers(self, prompt, bare, seed, cfg, n):
        return [self._next(bare) for _ in range(n)]

    def _next(self, bare):
        item = self.queue.pop(0)
        return item if isinstance(item, TokenError) else Answer([], item(bare))

    def redo(self, prompt, bare, old, wall, seed, cfg):
        return self._next(bare)


def _window(i, k, y):
    return Element(
        id=f"w{i}_{k}",
        cls=ElementClass.WINDOW,
        x_m=0.4 + 1.4 * k,
        y_m=y,
        w_m=1.0,
        h_m=1.2,
        floor=None,
    )


def _wall_sheet(spec, walls):
    """Лист из стен: (длина, нормаль, вход, окон на 1-м этаже, окон на верхних этажах)."""
    levels = spec.floor_levels()
    facades = []
    for i, (length, normal, entrance, first, upper) in enumerate(walls):
        elements = [_window(i, k, levels[0]) for k in range(first)]
        elements += [_window(i, first + k, levels[1]) for k in range(upper)]
        side = Side(index=i, length_m=length, orientation=normal, has_entrance=entrance)
        facades.append(SideFacade(side=side, elements=elements))
    return FacadeSheet(spec=spec, facades=facades)


def _write_sheets(folder, sheets):
    folder.mkdir(parents=True, exist_ok=True)
    for i, sheet in enumerate(sheets):
        (folder / f"{i}.json").write_text(sheet.model_dump_json())


def test_blind_density_probe_and_best_of(cfg, tmp_path, monkeypatch, capsys):
    """Глухой режим: выбран нормально остеклённый годный дом, датчик считает плотность по длине,
    этажу и стороне, прибор сравнивает папки «модель против эталона»."""
    spec = stub.spec_model("", cfg.models.spec)
    plan = preprocess(SIMPLE.read_text(), Mode.BLIND, cfg.plan)
    bare = pipeline.walls(spec, plan)
    req = pipeline.PlanRun(plan=str(SIMPLE), text="", mode=Mode.BLIND)
    monkeypatch.setattr(pipeline, "_reference", lambda settings, without: numpy.empty((0, 0)))

    # RED: без отбора по плотности по умолчанию берётся первый годный — полупустой.
    model = Fake(_half_empty, _realistic)
    chosen = pipeline.layout(bare, req, _tuned(cfg, best_of=2), model=model)
    counts = _counts(chosen.sheet)
    assert all(a["error"] is None for a in chosen.layout["attempts"])
    assert sum(counts) > len(counts), (
        f"{MARKER}: в глухом режиме best_of выбрал ответ с {sum(counts)} окнами на "
        f"{len(counts)} стенах, а нормально остеклённый кандидат — "
        f"{sum(_counts(_realistic(bare)))}; окна по стенам {counts}"
    )

    model = Fake(_half_empty, _realistic)
    chosen = pipeline.layout(
        bare, req, _tuned(cfg, best_of=2, blind_density_weight=0.0), model=model
    )
    assert _counts(chosen.sheet) == [1, 0, 0, 0]  # выключенный вес не меняет прежний выбор

    open_plan = preprocess(SIMPLE.read_text(), Mode.WITH_OPENINGS, cfg.plan)
    open_bare = pipeline.walls(spec, open_plan)
    open_req = pipeline.PlanRun(plan=str(SIMPLE), text="", mode=Mode.WITH_OPENINGS)
    model = Fake(
        lambda bare: _glazed(bare, Mode.WITH_OPENINGS),
        lambda bare: _realistic(bare, Mode.WITH_OPENINGS),
    )
    chosen = pipeline.layout(open_bare, open_req, _tuned(cfg, best_of=2), model=model)
    assert _counts(chosen.sheet) == [1, 1, 1, 1]  # режим 2 выбирает как раньше

    model = Fake(_half_empty, TokenError("брак для проверки одиночного годного"))
    chosen = pipeline.layout(bare, req, _tuned(cfg, best_of=2, attempts=1), model=model)
    assert _counts(chosen.sheet) == [1, 0, 0, 0]  # один годный с глухими стенами допустим

    from genfacade.metrics import blind_density
    from genfacade.metrics.blind_density import (
        FloorGroup,
        SideGroup,
        SideRole,
        WallLengthBand,
    )

    probe = importlib.import_module("tools.blind_density_probe")
    assert (cfg.metrics.blind_density.short_max_m, cfg.metrics.blind_density.medium_max_m) == (
        6.0,
        10.0,
    )

    sheet = _wall_sheet(
        spec,
        [
            (5.9, (0.0, -1.0), True, 2, 0),
            (6.0, (1.0, 0.0), False, 1, 0),
            (9.999, (0.0, 1.0), False, 3, 0),
            (10.0, (-1.0, 0.0), False, 0, 0),
            (12.0, (0.0, -1.0), False, 2, 0),
        ],
    )
    avg = blind_density.group_averages([sheet], cfg)
    assert avg["total"] == pytest.approx(1.6)  # стена с нулём окон в знаменателе
    assert avg["length"][WallLengthBand.SHORT] == pytest.approx(2.0)
    assert avg["length"][WallLengthBand.MEDIUM] == pytest.approx(2.0)  # 6.0 и 9.999
    assert avg["length"][WallLengthBand.LONG] == pytest.approx(1.0)  # 10.0 и 12.0
    assert avg["floor"][FloorGroup.FIRST] == pytest.approx(1.6)
    assert avg["floor"][FloorGroup.UPPER] is None  # одноэтажный дом
    assert avg["side_group"][SideGroup.ENTRANCE] == pytest.approx(2.0)
    assert avg["side_group"][SideGroup.OTHER] == pytest.approx(1.5)
    assert avg["side_role"][SideRole.ENTRANCE] == pytest.approx(2.0)
    assert avg["side_role"][SideRole.BACK] == pytest.approx(3.0)
    assert avg["side_role"][SideRole.SIDE] == pytest.approx(1.0)

    two = spec.model_copy(update={"floors": 2, "floor_heights_m": [2.75, 2.75], "eaves_m": 6.0})
    storeys = _wall_sheet(
        two,
        [
            (8.0, (0.0, -1.0), True, 3, 1),
            (8.0, (1.0, 0.0), False, 1, 0),
        ],
    )
    floors = blind_density.group_averages([storeys], cfg)
    assert floors["total"] == pytest.approx(2.5)
    assert floors["floor"][FloorGroup.FIRST] == pytest.approx(2.0)
    assert floors["floor"][FloorGroup.UPPER] == pytest.approx(0.5)

    no_entrance = _wall_sheet(
        spec,
        [
            (6.0, (0.0, -1.0), False, 1, 0),
            (8.0, (1.0, 0.0), False, 2, 0),
        ],
    )
    sides = blind_density.group_averages([no_entrance], cfg)
    assert sides["side_group"][SideGroup.ENTRANCE] is None  # входа нет — группа пуста
    assert sides["side_group"][SideGroup.OTHER] == pytest.approx(1.5)

    two_entrances = _wall_sheet(
        spec,
        [
            (6.0, (0.0, -1.0), True, 3, 0),
            (8.0, (1.0, 0.0), True, 1, 0),
            (8.0, (0.0, 1.0), False, 2, 0),
        ],
    )
    sides = blind_density.group_averages([two_entrances], cfg)
    assert sides["side_group"][SideGroup.ENTRANCE] == pytest.approx(2.0)  # оба входа в группе
    assert sides["side_group"][SideGroup.OTHER] == pytest.approx(2.0)

    empty = _wall_sheet(
        spec,
        [
            (10.0, (0.0, -1.0), True, 0, 0),
            (10.0, (1.0, 0.0), False, 0, 0),
        ],
    )
    normal = _wall_sheet(
        spec,
        [
            (10.0, (0.0, -1.0), True, 2, 0),
            (10.0, (1.0, 0.0), False, 2, 0),
        ],
    )
    empty_avg = blind_density.group_averages([empty], cfg)
    normal_avg = blind_density.group_averages([normal], cfg)
    assert empty_avg["total"] == 0.0
    assert normal_avg["total"] == pytest.approx(2.0)
    assert blind_density.house_density_score(empty, 2.0) == pytest.approx(-3.0)
    assert blind_density.house_density_score(normal, 2.0) == pytest.approx(0.0)
    assert blind_density.house_density_score(empty, 2.0) < blind_density.house_density_score(
        normal, 2.0
    )

    model_dir, reference_dir = tmp_path / "model", tmp_path / "reference"
    _write_sheets(model_dir, [normal])
    _write_sheets(
        reference_dir,
        [
            _wall_sheet(
                spec,
                [
                    (10.0, (0.0, -1.0), True, 1, 0),
                    (10.0, (1.0, 0.0), False, 1, 0),
                ],
            )
        ],
    )
    report = blind_density.compare_folders(model_dir, reference_dir, cfg)
    assert report["model"]["total"] == pytest.approx(2.0)
    assert report["reference"]["total"] == pytest.approx(1.0)
    assert report["delta"]["total"] == pytest.approx(1.0)
    payload = json.loads(blind_density.report_json(report))
    assert payload["model"]["total"] == pytest.approx(2.0)
    table = blind_density.report_markdown(report)
    assert all(word in table for word in GROUPS)

    assert probe.selftest() == 0
    assert probe.main([str(model_dir), str(reference_dir), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["model"]["total"] == pytest.approx(2.0)
    assert payload["reference"]["total"] == pytest.approx(1.0)
    assert probe.main([str(model_dir), str(reference_dir), "--format", "markdown"]) == 0
    table = capsys.readouterr().out
    assert all(word in table for word in GROUPS)
