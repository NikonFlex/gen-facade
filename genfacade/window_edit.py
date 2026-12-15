"""Адресация ставен в существующей системе координат листа."""

import re
from collections.abc import Iterable

from genfacade import derive, restyle
from genfacade.config import Config
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.schema import (
    NONE_KIND,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    SideFacade,
    Trim,
    WorldSide,
)

Address = tuple[int, str]
_DIRECTIONS = {"северн": WorldSide.NORTH, "южн": WorldSide.SOUTH,
               "восточн": WorldSide.EAST, "западн": WorldSide.WEST}
_NUMBERS = ("перв", "втор", "трет", "четверт", "пят", "шест")


def _number(text: str, name: str) -> int | None:
    for number, stem in enumerate(_NUMBERS, 1):
        if re.search(rf"\b{stem}\w*\s+{name}", text):
            return number
    match = re.search(rf"\b(\d{{1,3}})(?:-\w+)?\s+{name}", text)
    return int(match[1]) if match else None


def _windows(facade: SideFacade, floor: int | None) -> Iterable[Element]:
    return (e for e in facade.elements if e.cls is ElementClass.WINDOW
            and (floor is None or (e.floor or 1) == floor))


def select(text: str, sheet: FacadeSheet) -> set[Address]:
    sides = [side for stem, side in _DIRECTIONS.items() if stem in text]
    facades = [f for f in sheet.facades
               if not sides or WorldSide.of(f.side.orientation) in sides]
    floor = _number(text, "этаж")
    if len(sides) > 1 or ("этаж" in text and not floor):
        return set()
    windows = [(f.side.index, w) for f in facades for w in _windows(f, floor)]
    number = _number(text, "окн")
    if "слева" in text or "справа" in text or re.search(r"\b(?:лев|прав)\w*\s+окн", text):
        number = number or 1
    if number is not None:
        if len({(i, w.floor) for i, w in windows}) != 1 or not 1 <= number <= len(windows):
            return set()
        windows.sort(key=lambda pair: pair[1].x_m, reverse="прав" in text)
        windows = [windows[number - 1]]
    elif re.search(r"\bокн(?:о|е|а)\b", text) and len(windows) != 1 and "все" not in text:
        return set()
    return {(i, w.id) for i, w in windows}


def request(text: str, sheet: FacadeSheet) -> Step1Response | None:
    text = text.lower().replace("ё", "е")
    if re.search(r"\b(?:рам|ставн|ставен|наличник)", text) and re.search(
            r"\b(?:цвет|покрас|перекрас|выкрас)", text):
        return Step1Response(unsupported=["window_color"],
                             reply="Цвет отдельной детали окна пока не меняется. Дом сохранён.")
    if not re.search(r"\b(?:ставн|ставен)", text):
        return None
    scoped = r"этаж|слева|справа|фасад|\bокно\b|\bокне\b|\b(?:лев|прав)\w*\s+окн"
    if not re.search(scoped, text) and not any(stem in text for stem in _DIRECTIONS):
        return None
    if re.search(r"\b(?:не|кроме|только не|или|и)\b|цвет|покрас|крыш|двер|размер", text):
        return Step1Response(reply="Уточни адрес окна и действие со ставнями отдельным запросом.")
    selected = select(text, sheet)
    if not selected:
        return Step1Response(reply="Не удалось выбрать окна. Уточни фасад, этаж и номер окна.")
    enabled = not re.search(r"убер|сними|снять|удал|без\b|убрат", text)
    result = Step1Response(patch=Step1Patch(shutters=enabled))
    result._windows = selected
    return result


def _placed(facade: SideFacade, targets: set[Address], enabled: bool,
            context: tuple[HouseSpec, Config]) -> SideFacade:
    ids = {identity for side, identity in targets if side == facade.side.index}
    if not ids:
        return facade
    marks = derive.flags(facade.elements)
    for identity in ids:
        flags = marks.setdefault(identity, set())
        if enabled:
            flags.add(Trim.SHUTTERS)
        else:
            flags.discard(Trim.SHUTTERS)
    return restyle.place(facade, derive.base(facade.elements), marks, context)


def _fitted(sheet: FacadeSheet) -> set[Address]:
    return {(f.side.index, e.parent) for f in sheet.facades for e in f.elements
            if e.cls is ElementClass.BLIND and e.parent is not None}


def apply(sheet: FacadeSheet, response: Step1Response, cfg: Config) -> tuple[FacadeSheet, str]:
    targets = response._windows
    enabled = bool(response.patch.shutters)
    before = _fitted(sheet)
    wanted = before | targets if enabled else before - targets
    if wanted == before:
        return sheet, "На выбранных окнах ставни уже в нужном состоянии."
    trim = sheet.spec.trim
    if enabled and trim.shutters == NONE_KIND:
        trim = trim.model_copy(update={"shutters": "panel"})
    elif not wanted:
        trim = trim.model_copy(update={"shutters": NONE_KIND})
    spec = sheet.spec.model_copy(update={"trim": trim})
    facades = [_placed(f, targets, enabled, (spec, cfg)) for f in sheet.facades]
    result = sheet.model_copy(update={"spec": spec, "facades": facades})
    if _fitted(result) != wanted:
        return sheet, "Ставни не помещаются на выбранных окнах. Дом оставил без изменений."
    action = "Установил" if enabled else "Снял"
    return FacadeSheet.model_validate(result.model_dump()), (
        f"{action} ставни. Изменено окон — {len(wanted ^ before)}.")
