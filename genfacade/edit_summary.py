"""Сообщения Studio из двух фактических состояний чертежа."""

from genfacade.config import Config
from genfacade.schema import NONE_KIND, ElementClass, FacadeSheet

_ROLES = {"roof": "кровли", "main": "стен", "trim": "обрамления",
          "accent": "второй отделки", "plinth": "цоколя"}


def _count(sheet: FacadeSheet, kind: ElementClass) -> int:
    return sum(e.cls == kind for f in sheet.facades for e in f.elements)


def _with_shutters(sheet: FacadeSheet) -> int:
    return sum(len({e.parent for e in f.elements if e.cls == ElementClass.BLIND})
               for f in sheet.facades)


def _color(color: str | None, cfg: Config) -> str:
    if color is None:
        return "цвет материала"
    for name, shade in cfg.models.spec.colors.items():
        if shade.hex and color.lower() == shade.hex.lower() and name in cfg.drawing.labels.color:
            return cfg.drawing.labels.color[name]
    return color.upper()


def created(sheet: FacadeSheet, cfg: Config) -> str:
    spec = sheet.spec
    labels = cfg.drawing.labels
    style = labels.style.get(spec.style)
    title = f"Создал дом в стиле «{style}»" if style else "Создал дом"
    return (f"{title}. Этажей — {spec.floors}, окон — {_count(sheet, ElementClass.WINDOW)}. "
            f"Крыша {labels.roof[spec.roof.kind]}, уклон {spec.roof.pitch_deg:g}°.")


def _finishes(before: FacadeSheet, after: FacadeSheet, cfg: Config) -> list[str]:
    previous = {m.id: m for m in before.spec.materials}
    labels = cfg.drawing.labels.kind
    notes = []
    for m in after.spec.materials:
        old = previous.get(m.id)
        if old is None:
            continue
        role = _ROLES.get(m.id, "отделки")
        if m.kind != old.kind:
            start, end = labels.get(old.kind, old.kind), labels.get(m.kind, m.kind)
            notes.append(f"Сменил материал {role}. Было — {start}, теперь — {end}.")
        if m.color != old.color:
            notes.append(f"Изменил цвет {role}. Прежний — {_color(old.color, cfg)}, "
                         f"новый — {_color(m.color, cfg)}.")
    return notes


def _openings(before: FacadeSheet, after: FacadeSheet, shutters: bool | None) -> list[str]:
    notes = []
    windows = _count(after, ElementClass.WINDOW)
    if windows != _count(before, ElementClass.WINDOW):
        notes.append(f"Теперь в доме окон — {windows}.")
    fitted = _with_shutters(after)
    if shutters is True or fitted != _with_shutters(before):
        if not windows:
            notes.append("В доме нет окон для ставен.")
        elif not fitted and shutters is not True:
            notes.append("Снял ставни.")
        else:
            notes.append(f"Окон со ставнями — {fitted} из {windows}.")
            if fitted < windows:
                notes.append("На остальных окнах для пары створок не хватает места "
                             "или мешает форма окна. Проёмы не сдвигал.")
    return notes


def describe(before: FacadeSheet, after: FacadeSheet, cfg: Config,
             shutters: bool | None = None) -> str:
    a, b = before.spec, after.spec
    labels = cfg.drawing.labels
    notes = []
    if a.style != b.style:
        notes.append(f"Изменил стиль дома на «{labels.style.get(b.style, b.style)}».")
    if a.floors != b.floors:
        notes.append(f"Этажей было {a.floors}, стало {b.floors}. "
                     f"Высота до карниза — {b.eaves_m:g} м.")
    if a.roof.kind != b.roof.kind:
        notes.append(f"Теперь крыша {labels.roof[b.roof.kind]}.")
    if a.roof.pitch_deg != b.roof.pitch_deg:
        notes.append(f"Изменил уклон крыши с {a.roof.pitch_deg:g}° на {b.roof.pitch_deg:g}°.")
    notes.extend(_finishes(before, after, cfg))
    if (a.door_color or a.accent_trim) != (b.door_color or b.accent_trim):
        notes.append(f"Цвет двери теперь — {_color(b.door_color or b.accent_trim, cfg)}.")
    if a.trim.door != b.trim.door:
        notes.append(f"Заменил дверь. Новый вариант — {labels.door.get(b.trim.door, b.trim.door)}.")
    if a.trim.casing != b.trim.casing:
        notes.append("Снял наличники." if b.trim.casing == NONE_KIND else "Обновил наличники.")
    if a.gutters != b.gutters:
        notes.append("Установил водостоки." if b.gutters else "Снял водостоки.")
    if len(a.chimneys) != len(b.chimneys):
        notes.append(f"Дымовых труб теперь — {len(b.chimneys)}.")
    notes.extend(_openings(before, after, shutters))
    return _message(notes, before == after)


def _message(notes: list[str], unchanged: bool) -> str:
    if unchanged:
        notes.insert(0, "Дом остался без изменений.")
    return " ".join(notes) or "Изменил детали фасада. Результат виден на модели и чертеже."
