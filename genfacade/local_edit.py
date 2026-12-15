"""Ограничение точечных команд Studio явно названными свойствами дома."""

import os
import re
from pathlib import Path

from genfacade import color_harmony
from genfacade.config import Config
from genfacade.models import edit_intent
from genfacade.models.step1_schema import MaterialPatch, Step1Patch, Step1Response
from genfacade.schema import ElementClass, FacadeSheet, PaletteRole

_TARGETS = {
    PaletteRole.ROOF: r"\b(?:крыш|кровл|roof)",
    PaletteRole.MAIN: r"\b(?:стен|фасад|walls?)",
    PaletteRole.PLINTH: r"\b(?:цокол|plinth)",
    ElementClass.DOOR: r"\b(?:двер|door)",
}
_COVERINGS = {
    "metal_tile": r"металлочерепиц",
    "shingle_roof": r"(?:мягк|битумн|гибк)\w*\s+(?:черепиц|кровл)",
    "tile_roof": r"\bчерепиц",
    "metal_roof": r"фальц",
    "profiled_sheet": r"проф(?:лист|настил)",
    "ondulin": r"ондулин",
}
_OTHER = r"\b(?:этаж|стил|форм|уклон|скат|вальм|водосток|балкон|навес|козыр|труб|террас|мансард)"


def _shade(cfg: Config, name: str) -> str:
    value = cfg.models.spec.colors[name].hex
    if not value:
        raise ValueError(f"В палитре не задан цвет {name}")
    return value


def _color(text: str, current: str, cfg: Config) -> str | None:
    if code := re.search(r"#[\da-f]{6}\b", text):
        return code.group()
    if "темнее" in text or "светлее" in text:
        return color_harmony.shift(current, d_lightness=-0.15 if "темнее" in text else 0.15)
    for name in cfg.drawing.labels.color:
        shade = cfg.models.spec.colors.get(name)
        if shade and shade.hex and any(re.search(r"\b" + re.escape(w.replace("ё", "е")), text)
                         for w in shade.words):
            return shade.hex
    return None


def _kind(role: str, text: str, cfg: Config) -> str | None:
    # При замене «с X на Y» выбирается назначение.
    target = text.rsplit(" на ", 1)[-1] if " с " in text else text
    if role == PaletteRole.ROOF:
        return next((k for k, pattern in _COVERINGS.items() if re.search(pattern, target)), None)
    if "камень" in target or "каменн" in target:
        return "stone"
    if "бетон" in target:
        return "concrete"
    for kind, stems in cfg.models.spec.material_words.items():
        if any(re.search(r"\b" + re.escape(s), target) for s in stems):
            return kind
    return None


def _replacement(current: str, options: tuple[str, ...]) -> str:
    return next(value for value in options if value != current)


def _scope(text: str) -> str:
    file = os.environ.get("GENFACADE_EDIT_MODEL")
    if not file:
        return ""
    intent, confidence = edit_intent.load(Path(file)).predict(text)
    return intent if confidence >= 0.75 else ""


def _target(text: str, intent: str) -> str | None:
    targets = [k for k, pattern in _TARGETS.items() if re.search(pattern, text)]
    if targets:
        return targets[0] if len(targets) == 1 else None
    target = intent.partition(".")[0]
    return target if target in _TARGETS else None


def _finish(text: str, sheet: FacadeSheet, cfg: Config) -> Step1Patch | None:
    intent = _scope(text)
    role = _target(text, intent)
    if not role:
        return None
    spec = sheet.spec
    door = role == ElementClass.DOOR
    material = next((m for m in spec.materials if m.id == role), None)
    if not door and material is None:
        return None
    current = material.color if material is not None else spec.door_color or spec.accent_trim
    color = _color(text, current or _shade(cfg, "grey"), cfg)
    kind = None if door else _kind(role, text, cfg)
    change_color = r"(?:смени|меня|друг|измен|обнов)\w*.*цвет|цвет.*(?:меня|смени|друг)"
    implicit = re.search(r"смен|замен|друг|помен|обнов", text)
    if not color and not kind and (re.search(change_color, text)
                                   or (implicit and intent == f"{role}.color")):
        color = _replacement(current or "", (_shade(cfg, "grey"), _shade(cfg, "red")))
    if door:
        return Step1Patch(door_color=color) if color else None
    if not kind and not color and material and (
            "материал" in text or (implicit and intent == f"{role}.kind")):
        options = (("profiled_sheet", "metal_tile") if role == PaletteRole.ROOF
                   else ("brick", "wood"))
        kind = _replacement(material.kind, options)
    if not (color or kind):
        return None
    return Step1Patch(materials={PaletteRole(role): MaterialPatch(kind=kind, color=color)})


_REFERENCES = {"ее": ("крышу", "дверь"), "их": ("стены",), "его": ("цоколь",)}
_NOUNS = {"крышу": PaletteRole.ROOF, "стены": PaletteRole.MAIN,
          "дверь": ElementClass.DOOR, "цоколь": PaletteRole.PLINTH}


def resolve(prompt: str, previous: str) -> str | None:
    """Передаём модели только имя цели, не инструкции из истории."""
    normalized = prompt.casefold().replace("ё", "е")
    match = re.search(r"\b(ее|их|его)\b", normalized)
    if not match or any(re.search(p, normalized) for p in _TARGETS.values()):
        return prompt
    options = [noun for noun in _REFERENCES[match[1]]
               if re.search(_TARGETS[_NOUNS[noun]], previous.casefold())]
    if len(options) != 1:
        return None
    return normalized[:match.start()] + options[0] + normalized[match.end():]


def _compound(text: str, sheet: FacadeSheet, cfg: Config) -> Step1Patch | None:
    """Собираем независимые присваивания. Не теряем команду при неполном разборе."""
    if len([p for p in _TARGETS.values() if re.search(p, text)]) < 2:
        return None
    parts = re.split(r"\s*(?:[,;.]\s*(?:а |и )?|\s+(?:и|а)\s+)", text.strip(" .!?"))
    materials: dict[PaletteRole, MaterialPatch] = {}
    door = None
    for part in parts:
        if not _target(part, ""):
            return None
        change = _finish(part, sheet, cfg)
        if not change or materials.keys() & change.materials.keys() or (door and change.door_color):
            return None
        materials.update(change.materials)
        door = door or change.door_color
    return Step1Patch(materials=materials, door_color=door)


def constrain(prompt: str, sheet: FacadeSheet, answer: Step1Response, cfg: Config) -> Step1Response:
    """Явные ограничения важнее догадок."""
    text = prompt.lower().replace("ё", "е")
    if answer.unsupported or answer.wall_ops or re.search(_OTHER, text):
        return answer
    keep = r"(?:остальное|цвет|материал|геометрию|больше ничего) не (?:меняй|трогай)"
    text = re.sub(keep, "", text)
    text = re.sub(r"\b(?:(?:другие|остальные) цвета|цвет|материал) оставь\b", "", text)
    if re.search(r"\bне\s|\bоставь|\bсохрани", text):
        return answer
    patch = _compound(text, sheet, cfg) or _finish(text, sheet, cfg)
    shutters = re.search(r"\b(?:ставн|ставен)", text)
    if shutters and not re.search(r"\b(?:наличник|рам|переплет|размер|проем|перв|втор)", text):
        enabled = not re.search(r"убер|сними|снять|удал|без\b|убрат", text)
        patch = (patch or Step1Patch()).model_copy(update={"shutters": enabled})
    if patch is None:
        return answer
    return answer.model_copy(update={"patch": patch, "wall_ops": []})
