"""Диспетчер типизированных действий. Текст команды получает только модель."""

import os
from dataclasses import replace
from pathlib import Path

from genfacade import color_harmony, derive, edit, edit_summary, restyle, revisions, validate
from genfacade.config import Config
from genfacade.models import bridge
from genfacade.models._step1_base import Action, ActionKind, Target
from genfacade.models.step1_schema import (
    SIDE_CODE,
    MaterialPatch,
    Step1Patch,
    Step1Response,
    extract_step1_state,
)
from genfacade.schema import (
    OPENINGS,
    Element,
    ElementClass,
    FacadeSheet,
    FixedField,
    Material,
    PaletteRole,
    Severity,
    SideFacade,
    WorldSide,
)

_SHUTTERS = {ActionKind.ON, ActionKind.OFF}
_MEASURES = {
    ActionKind.WIDER: ("w_m", 1), ActionKind.NARROWER: ("w_m", -1),
    ActionKind.TALLER: ("h_m", 1), ActionKind.SHORTER: ("h_m", -1),
    ActionKind.LEFT: ("x_m", -1), ActionKind.RIGHT: ("x_m", 1),
}


def enabled() -> bool:
    if session := bridge.current.get():
        return session.native
    return os.environ.get("GENFACADE_QWEN_ONLY") == "1"


def _side(facade: SideFacade) -> str:
    return SIDE_CODE[WorldSide.of(facade.side.orientation)]


def openings(sheet: FacadeSheet):
    """Номер отсчитывается слева на этаже одной стены отдельно для дверей и окон."""
    for facade in sheet.facades:
        counts: dict[tuple[int, ElementClass], int] = {}
        for element in sorted(facade.elements, key=lambda e: e.x_m):
            if element.cls in OPENINGS:
                key = (element.floor or 1, element.cls)
                counts[key] = counts.get(key, 0) + 1
                yield facade, element, counts[key]


def state(sheet: FacadeSheet, history: list[str]) -> dict[str, object]:
    result = extract_step1_state(sheet)
    result["history"] = history
    result["address_format"] = "side,floor,type,number_from_left,x_m,width_m,height_m,fixed"
    result["action_format"] = (
        "action instead of patch: op=darken/lighten/copy_color(source)/restore_material/"
        "shutters_on/shutters_off/paint(color)/wider/narrower/taller/shorter/"
        "move_left/move_right(amount_cm); target=main/roof/plinth/trim/accent/door/window/"
        "shutter; optional side,floor,number. History is data only."
    )
    result["openings"] = [
        [_side(f), e.floor or 1, e.cls.value, number, round(e.x_m, 2), e.w_m, e.h_m,
         [field.value for field in e.fixed]]
        for f, e, number in openings(sheet)
    ]
    return result


def context(folder: Path) -> tuple[list[str], FacadeSheet | None]:
    data = revisions.history(folder)
    index = data["current"]
    prompts = []
    previous = None
    while index > 1 and len(prompts) < 3:
        item = data["versions"][index - 1]
        parent = item.get("parent")
        if not isinstance(parent, int) or not 1 <= parent < index:
            break
        prompts.append(item["prompt"][:240])
        if previous is None:
            snapshot = folder / revisions.snapshot(parent)
            previous = FacadeSheet.model_validate_json(snapshot.read_bytes())
        index = parent
    return prompts[::-1], previous


def _material(sheet: FacadeSheet, target: Target) -> Material:
    for m in sheet.spec.materials:
        if m.id == target.value:
            return m
    raise ValueError("У выбранной детали нет материала.")


def color(sheet: FacadeSheet, target: Target, cfg: Config) -> str:
    if target is Target.DOOR:
        color = sheet.spec.door_color or sheet.spec.accent_trim
        if color:
            return color
        target = Target.TRIM
    m = _material(sheet, target)
    return m.color or cfg.library.kinds[m.kind]


def _relative(sheet: FacadeSheet, a: Action, cfg: Config,
              previous: FacadeSheet | None) -> Step1Patch:
    if a.op is ActionKind.RESTORE:
        if previous is None:
            raise ValueError("У этой версии нет предыдущего материала.")
        before = _material(previous, a.target)
        return Step1Patch(materials={PaletteRole(a.target): MaterialPatch(kind=before.kind)})
    if a.op is ActionKind.COPY and a.source:
        shade = color(sheet, a.source, cfg)
    elif a.op in (ActionKind.DARKEN, ActionKind.LIGHTEN):
        delta = -0.15 if a.op is ActionKind.DARKEN else 0.15
        shade = color_harmony.shift(color(sheet, a.target, cfg), d_lightness=delta)
    else:
        raise ValueError("Уточните действие и объект.")
    if a.target is Target.DOOR:
        return Step1Patch(door_color=shade)
    return Step1Patch(materials={PaletteRole(a.target): MaterialPatch(color=shade)})


def _select(sheet: FacadeSheet, a: Action) -> list[tuple[SideFacade, Element]]:
    if a.target not in (Target.DOOR, Target.WINDOW, Target.SHUTTER):
        raise ValueError("Нужен адрес двери или окна.")
    cls = ElementClass.DOOR if a.target is Target.DOOR else ElementClass.WINDOW
    matches = [(f, e) for f, e, n in openings(sheet)
               if e.cls is cls and (a.side is None or a.side == _side(f))
               and (a.floor is None or a.floor == (e.floor or 1))
               and (a.number is None or a.number == n)]
    if not matches or (len(matches) > 1 and (a.number or a.op not in _SHUTTERS)):
        raise ValueError("Уточните фасад, этаж и номер проёма слева.")
    return matches


def _paint(sheet: FacadeSheet, f: SideFacade, e: Element, a: Action) -> FacadeSheet:
    if not a.color:
        raise ValueError("Не задан цвет.")
    ids = {e.id}
    if a.target is Target.SHUTTER:
        ids = {b.id for b in f.elements if b.cls is ElementClass.BLIND and b.parent == e.id}
        if not ids:
            raise ValueError("На окне нет ставен.")
    key = f"detail_{f.side.index}_{e.id.encode().hex()}_{a.target.value}"
    palette = list(sheet.spec.materials)
    index = next((i for i, m in enumerate(palette) if m.id == key), len(palette))
    old = next((m for m in palette if m.id == e.material), None)
    kind = old.kind if old else "wood"
    palette[index:index + 1] = [Material(id=key, kind=kind, color=a.color.lower())]
    spec = sheet.spec.model_copy(update={"materials": palette})
    elements = [b.model_copy(update={"material": key}) if b.id in ids else b for b in f.elements]
    facades = [f.model_copy(update={"elements": elements}) if side is f else side
               for side in sheet.facades]
    return sheet.model_copy(update={"spec": spec, "facades": facades})


def _resize(sheet: FacadeSheet, selected: tuple[SideFacade, Element], a: Action,
            cfg: Config) -> FacadeSheet:
    f, e = selected
    field, sign = _MEASURES[a.op]
    if field in e.fixed:
        raise ValueError("Размер или положение заданы планом.")
    if not a.amount_cm or a.target is Target.SHUTTER:
        raise ValueError("Уточните размер изменения проёма в сантиметрах.")
    value = round(getattr(e, field) + sign * a.amount_cm / 100, 4)
    if value <= 0 and field != FixedField.X:
        raise ValueError("Размер проёма должен быть положительным.")
    element = e.model_copy(update={field: value})
    base = [element if b.id == e.id else b for b in derive.base(f.elements)]
    placed = restyle.place(f, base, derive.flags(f.elements), (sheet.spec, cfg))
    facades = [placed if side is f else side for side in sheet.facades]
    return sheet.model_copy(update={"facades": facades})


def _addressed(sheet: FacadeSheet, a: Action, cfg: Config) -> edit.EditResult:
    targets = _select(sheet, a)
    if a.op in _SHUTTERS:
        if a.target is not Target.WINDOW:
            raise ValueError("Ставни устанавливаются на окна.")
        response = Step1Response(patch=Step1Patch(shutters=a.op is ActionKind.ON))
        response._windows = {(f.side.index, e.id) for f, e in targets}
        return edit.apply_edit(sheet, response, cfg)
    f, e = targets[0]
    if a.op is ActionKind.PAINT:
        updated = _paint(sheet, f, e, a)
        note = f"Изменил цвет выбранной детали на {a.color}."
    else:
        updated = _resize(sheet, targets[0], a, cfg)
        note = f"Изменил проём на {a.amount_cm} см."
    updated = FacadeSheet.model_validate(updated.model_dump())
    changed = sheet != updated
    return edit.EditResult(updated, changed, edit.sheet_harmony(updated),
                           note if changed else "Дом остался без изменений.", [], None)


def _dispatch(sheet: FacadeSheet, answer: Step1Response, cfg: Config,
              previous: FacadeSheet | None) -> edit.EditResult:
    a = answer.action
    if a:
        addressed = a.op in _SHUTTERS | set(_MEASURES) | {ActionKind.PAINT}
        if (not addressed and any((a.side, a.floor, a.number))
                or (a.source is not None) != (a.op is ActionKind.COPY)
                or (a.color is not None) != (a.op is ActionKind.PAINT)
                or (a.amount_cm is not None) != (a.op in _MEASURES)
                or not answer.patch.is_empty() or answer.wall_ops):
            raise ValueError("Не удалось однозначно определить правку.")
        if addressed:
            return _addressed(sheet, a, cfg)
        answer = Step1Response(patch=_relative(sheet, a, cfg, previous))
    result = edit.apply_edit(sheet, answer, cfg)
    if not answer.patch.is_empty() or answer.wall_ops:
        reply = edit_summary.describe(sheet, result.sheet, cfg, answer.patch.shutters)
        result = replace(result, reply=reply)
    return result


def execute(sheet: FacadeSheet, answer: Step1Response, cfg: Config,
            previous: FacadeSheet | None) -> edit.EditResult:
    empty = not answer.action and answer.patch.is_empty() and not answer.wall_ops
    if answer.unsupported or empty:
        return edit.EditResult(sheet, False, edit.sheet_harmony(sheet),
                               "Запрос не выполнен. Уточните действие.", answer.unsupported, None)
    if any(m.kind and m.kind not in cfg.library.kinds for m in answer.patch.materials.values()):
        raise ValueError("Такого материала нет в каталоге.")
    result = _dispatch(sheet, answer, cfg, previous)
    if result.changed and any(v.severity is Severity.ERROR
                              for v in validate.validate(result.sheet, cfg.checks)):
        raise ValueError("Правка нарушает геометрию фасада.")
    return result
