"""Плотность окон на стену (gf#270): диагностический датчик глухого режима и вклад в «лучший
из N».

В глухом режиме модель ставит меньше окон на стену, чем у настоящих домов (1,66 против 1,93).
Датчик показывает, где окон не хватает: по длине стены (короткая/средняя/длинная), этажу
(первый/верхние) и роли стороны (входная/прочие, среди прочих задняя и торец). Сравнение папок
листов «модель против эталона» — `compare_folders`, вывод — `report_json` и `report_markdown`;
`house_density_score` — добавка к оценке дома в глухом режиме.

Стена с нулём окон входит в знаменатель: пустая стена — не отсутствие данных, а измерение.
Этажи — по `measures.storeys` (окна во фронтоне на этажах не считаются, но в `total` входят);
у одноэтажного дома верхний этаж — None. Границы полос длины — `metrics.blind_density`
(config/metrics.toml).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from statistics import mean
from typing import TypedDict

from pydantic import ValidationError

from genfacade.config import Config
from genfacade.metrics import measures
from genfacade.schema import FacadeSheet, Point, SideFacade

BACK_DOT = -0.5  # нормаль прочей стены против входной — задняя


class WallLengthBand(StrEnum):
    """Полоса длины стены: границы — `metrics.blind_density`."""

    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


class FloorGroup(StrEnum):
    FIRST = "first"
    UPPER = "upper"


class SideGroup(StrEnum):
    ENTRANCE = "entrance"
    OTHER = "other"


class SideRole(StrEnum):
    """Роль прочей стороны: задняя — нормаль против входной, иначе торец."""

    ENTRANCE = "entrance"
    BACK = "back"
    SIDE = "side"


class Averages(TypedDict):
    """Среднее число окон на стену: всего и срезами; пустая группа — None."""

    total: float | None
    length: dict[WallLengthBand, float | None]
    floor: dict[FloorGroup, float | None]
    side_group: dict[SideGroup, float | None]
    side_role: dict[SideRole, float | None]


class Report(TypedDict):
    """Сравнение папок: средние модели, эталона и разница (модель − эталон)."""

    model: Averages
    reference: Averages
    delta: Averages


class _Accumulator:
    """Сумма окон и стен группы: среднее — None, когда стен в группе нет."""

    def __init__(self) -> None:
        self.windows = 0
        self.walls = 0

    def add(self, windows: int, walls: int) -> None:
        self.windows += windows
        self.walls += walls

    def average(self) -> float | None:
        return self.windows / self.walls if self.walls else None


def group_averages(sheets: list[FacadeSheet], cfg: Config) -> Averages:
    """Среднее число окон на стену по всем листам: всего, по длине, этажу и стороне."""
    total = _Accumulator()
    length = {band: _Accumulator() for band in WallLengthBand}
    floor = {group: _Accumulator() for group in FloorGroup}
    side_group = {group: _Accumulator() for group in SideGroup}
    side_role = {role: _Accumulator() for role in SideRole}
    for sheet in sheets:
        _add_sheet(sheet, cfg, total, length, floor, side_group, side_role)
    return {
        "total": total.average(),
        "length": {band: acc.average() for band, acc in length.items()},
        "floor": {group: acc.average() for group, acc in floor.items()},
        "side_group": {group: acc.average() for group, acc in side_group.items()},
        "side_role": {role: acc.average() for role, acc in side_role.items()},
    }


def _add_sheet(
    sheet: FacadeSheet,
    cfg: Config,
    total: _Accumulator,
    length: dict[WallLengthBand, _Accumulator],
    floor: dict[FloorGroup, _Accumulator],
    side_group: dict[SideGroup, _Accumulator],
    side_role: dict[SideRole, _Accumulator],
) -> None:
    entrances = [f.side.orientation for f in sheet.facades if f.side.has_entrance]
    for facade in sheet.facades:
        count = len(measures.windows(facade))
        total.add(count, 1)
        length[_band(facade.side.length_m, cfg)].add(count, 1)
        side_group[_group(facade)].add(count, 1)
        side_role[_role(facade, entrances)].add(count, 1)
    _add_floors(sheet, floor)


def _add_floors(sheet: FacadeSheet, floor: dict[FloorGroup, _Accumulator]) -> None:
    """Этажи по стенам без окон во фронтоне; у одноэтажного дома верхнего этажа нет."""
    for facade in measures.storeys(sheet).facades:
        floors = [measures.floor_of(w, sheet.spec) for w in measures.windows(facade)]
        floor[FloorGroup.FIRST].add(sum(1 for k in floors if k == 1), 1)
        if sheet.spec.floors > 1:
            floor[FloorGroup.UPPER].add(sum(1 for k in floors if k > 1), 1)


def _band(length: float, cfg: Config) -> WallLengthBand:
    """Полоса длины без перекрытий: short < short_max_m <= medium < medium_max_m <= long."""
    bands = cfg.metrics.blind_density
    if length < bands.short_max_m:
        return WallLengthBand.SHORT
    if length < bands.medium_max_m:
        return WallLengthBand.MEDIUM
    return WallLengthBand.LONG


def _group(facade: SideFacade) -> SideGroup:
    return SideGroup.ENTRANCE if facade.side.has_entrance else SideGroup.OTHER


def _role(facade: SideFacade, entrances: list[Point]) -> SideRole:
    """Роль стороны: входная; прочая — задняя, если её нормаль против любой входной (скалярное
    произведение меньше -0,5), иначе торец. От порядка входных стен не зависит."""
    if facade.side.has_entrance:
        return SideRole.ENTRANCE
    normal = facade.side.orientation
    if any(normal[0] * entrance[0] + normal[1] * entrance[1] < BACK_DOT
           for entrance in entrances):
        return SideRole.BACK
    return SideRole.SIDE


def house_density_score(sheet: FacadeSheet, target: float) -> float:
    """Оценка плотности дома: отклонение среднего числа окон на стену от цели и доля глухих
    стен. 0 — ровно цель без пустых стен; больше — ближе к цели и меньше пустых стен."""
    counts = [len(measures.windows(f)) for f in sheet.facades]
    if not counts:
        return -abs(0.0 - target) - 1.0
    empty_share = sum(1 for count in counts if not count) / len(counts)
    return -abs(mean(counts) - target) - empty_share


def compare_folders(model: Path, reference: Path, cfg: Config) -> Report:
    """Листы двух папок: средние «модель против эталона» и разница по каждому срезу."""
    ours = group_averages(_sheets_in(model), cfg)
    theirs = group_averages(_sheets_in(reference), cfg)
    return {"model": ours, "reference": theirs, "delta": _delta(ours, theirs)}


def _sheets_in(folder: Path) -> list[FacadeSheet]:
    """Валидные листы папки по имени файла; неразобранный результат пропускается."""
    sheets = []
    for path in sorted(folder.glob("*.json")):
        try:
            sheets.append(FacadeSheet.model_validate_json(path.read_text()))
        except ValidationError:
            continue
    return sheets


def _delta(model: Averages, reference: Averages) -> Averages:
    return {
        "total": _difference(model["total"], reference["total"]),
        "length": {band: _difference(model["length"][band], reference["length"][band])
                   for band in WallLengthBand},
        "floor": {group: _difference(model["floor"][group], reference["floor"][group])
                  for group in FloorGroup},
        "side_group": {group: _difference(model["side_group"][group],
                                          reference["side_group"][group])
                       for group in SideGroup},
        "side_role": {role: _difference(model["side_role"][role], reference["side_role"][role])
                      for role in SideRole},
    }


def _difference(ours: float | None, theirs: float | None) -> float | None:
    return None if ours is None or theirs is None else ours - theirs


def report_json(report: Report) -> str:
    """Отчёт в JSON для файла или stdout прибора."""
    return json.dumps(report, ensure_ascii=False, indent=2)


def report_markdown(report: Report) -> str:
    """Отчёт таблицей Markdown: срез, модель, эталон, разница."""
    rows: list[tuple[str, float | None, float | None, float | None]] = [
        ("total", report["model"]["total"], report["reference"]["total"],
         report["delta"]["total"]),
    ]
    rows += list(_rows("length", report["model"]["length"], report["reference"]["length"],
                       report["delta"]["length"]))
    rows += list(_rows("floor", report["model"]["floor"], report["reference"]["floor"],
                       report["delta"]["floor"]))
    rows += list(_rows("side_group", report["model"]["side_group"],
                       report["reference"]["side_group"], report["delta"]["side_group"]))
    rows += list(_rows("side_role", report["model"]["side_role"],
                       report["reference"]["side_role"], report["delta"]["side_role"]))
    lines = ["| срез | модель | эталон | разница |", "| --- | ---: | ---: | ---: |"]
    lines += [f"| {label} | {_fmt(ours)} | {_fmt(theirs)} | {_fmt(delta)} |"
              for label, ours, theirs, delta in rows]
    return "\n".join(lines)


def _rows[Key: StrEnum](section: str, model: dict[Key, float | None],
          reference: dict[Key, float | None],
          delta: dict[Key, float | None]
          ) -> Iterator[tuple[str, float | None, float | None, float | None]]:
    """Строки среза: имя среза — значение enum, чтобы таблица называла полосы и группы."""
    for key in model:
        yield f"{section}.{key}", model[key], reference[key], delta[key]


def _fmt(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}"
