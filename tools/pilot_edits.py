"""Контрольные пары к размеченному листу пилота. Модели не вызываются."""

from enum import StrEnum

from genfacade.config import Config
from genfacade.models.step1_schema import DoorKind
from genfacade.schema import (
    EPS,
    ElementClass,
    FacadeSheet,
    OpeningKind,
    OpeningVariant,
    PaletteRole,
    Sample,
    TextKind,
    WindowGrid,
)


class Change(StrEnum):
    WINDOW = "window"
    DOOR = "door"
    MATERIAL = "material"
    COLOR = "color"
    DECOR = "decor"


def _window_target(sample: Sample, cfg: Config) -> tuple[list, int]:
    """Самое крупное окно первого этажа, которое допускает заданную сетку 2 × 3."""
    plan = sample.plan
    candidates = []
    if plan is None:
        raise ValueError(f"{sample.id}: нет плана")
    for side, wall in enumerate(sample.sheet.facades):
        for index, opening in enumerate(plan.sides[side].openings):
            if opening.kind is not OpeningKind.WINDOW:
                continue
            hits = [(n, e) for n, e in enumerate(wall.elements)
                    if e.cls is ElementClass.WINDOW and e.floor == 1
                    and abs(e.x_m - opening.x_m) < EPS and abs(e.w_m - opening.width_m) < EPS]
            if len(hits) != 1 or wall.side.index != side:
                raise ValueError(f"{sample.id}: нет однозначного окна {side}/{index}")
            n, elem = hits[0]
            if (elem.w_m / 2 >= cfg.checks.pane_min_w_m
                    and elem.h_m / 3 >= cfg.checks.pane_min_h_m):
                candidates.append((elem.w_m * elem.h_m, side, n, index))
    if not candidates:
        raise ValueError(f"{sample.id}: нет окна для сетки 2 × 3")
    _, side, n, index = max(candidates)
    return ["facades", side, "elements", n, "variant"], index


def _field(data: dict, path: list):
    for key in path:
        data = data[key]
    return data


def _change(data, kind, path, target):
    text, value = target
    return {"kind": kind, "origin": TextKind.TEMPLATE, "text": text,
            "path": path, "before": _field(data, path), "value": value}


def operations(sample: Sample, cfg: Config) -> list[dict]:
    data = sample.sheet.model_dump(mode="json")
    i, = [i for i, m in enumerate(sample.sheet.spec.materials) if m.id == PaletteRole.MAIN]
    main = ["spec", "materials", i]
    path, index = _window_target(sample, cfg)
    current = _field(data, path)
    variant = OpeningVariant() if current is None else OpeningVariant.model_validate(current)
    variant.muntin = WindowGrid.COLONIAL
    variant.cols, variant.rows = 2, 3
    text = (f"На стороне {path[1]} у окна в проёме №{index + 1} сделай колониальный "
            "переплёт в два столбца и три ряда. Больше ничего не меняй.")
    decor = ("Измени только рисунок дверных полотен. Хочу шесть филёнок.", DoorKind.PANEL6)
    if sample.sheet.spec.trim.door == DoorKind.PANEL6:
        decor = ("Сделай дверные полотна гладкими, без филёнок.", DoorKind.PLAIN)
    colors = cfg.models.spec.colors
    material = ("Отделай основные стены кирпичом, сохрани цвет.", "brick")
    if _field(data, [*main, "kind"]) == material[1]:
        material = ("Замени кирпич основных стен на штукатурку, сохрани цвет.", "plaster")
    return [
        _change(data, Change.WINDOW, path, (text, variant.model_dump(mode="json"))),
        _change(data, Change.DOOR, ["spec", "door_color"],
                ("Покрась только дверные полотна в синий цвет.", colors["blue"].hex)),
        _change(data, Change.MATERIAL, [*main, "kind"], material),
        _change(data, Change.COLOR, [*main, "color"],
                ("Сделай основные стены зелёными. Не меняй материал.", colors["green"].hex)),
        _change(data, Change.DECOR, ["spec", "trim", "door"], decor),
    ]


def apply(before: FacadeSheet, change: dict) -> FacadeSheet:
    """Применить к исходному листу ровно одну подготовленную замену."""
    data = before.model_dump(mode="json")
    *parents, key = change["path"]
    item = _field(data, parents)
    if item[key] != change["before"] or item[key] == change["value"]:
        raise ValueError(f"неприменимая замена {change['path']}")
    item[key] = change["value"]
    return FacadeSheet.model_validate(data)


def matches(before: FacadeSheet, after: FacadeSheet, change: dict) -> bool:
    return before != after and after == apply(before, change)
