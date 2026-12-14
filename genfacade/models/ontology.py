"""Общий словарь шага 1. Для открытых строковых полей подсказки берём из реестра."""

import tomllib

from genfacade.config import DEFAULTS
from genfacade.models._ontology_gen import Step1Response
from genfacade.schema import NONE_KIND, RoofKind, WallDecorKind, WindowGrid

_DATA = tomllib.loads(DEFAULTS.joinpath("ontology.toml").read_text())
_LABELS = _DATA["labels"]
FEATURES = _DATA["unsupported"]
UNSUPPORTED_FEATURES = tuple(
    (item["label"], tuple(item["ru"]), tuple(item["en"])) for item in FEATURES
)
STYLE_PATTERNS = tuple((pattern, key) for key, pattern in _DATA["patterns"]["style"].items())
ROOF_PATTERNS = tuple(
    (pattern, RoofKind(key)) for key, pattern in _DATA["patterns"]["roof"].items()
)
DETAIL_PATTERNS = {
    group: tuple((pattern, kind(key), _LABELS[group][key])
                 for key, pattern in _DATA["patterns"][group].items())
    for group, kind in (("wall_decor", WallDecorKind), ("window_grid", WindowGrid))
}
ROOF_RU = {RoofKind(key): f"{title} крыша" for key, title in _LABELS["roof"].items()}
FLOOR_RU = {int(key): title for key, title in _DATA["floors"].items()}

_DEFS = Step1Response.model_json_schema()["$defs"]


def phrases(group, kind):
    return {kind(key): tuple(pair) for key, pair in _DATA["phrases"][group].items()}


def choices(name: str) -> str:
    return "|".join(_DEFS[name]["enum"])


STYLES = tuple(_LABELS["style"])
MATERIALS = tuple(_LABELS["kind"])
VISIBLE_OPTIONS = {
    "door_kind": _DEFS["DoorKind"]["enum"],
    "canopy": (NONE_KIND, *_LABELS["canopy"]),
}
VISIBLE_FIELDS = (
    f"- style: {'|'.join(STYLES)}\n"
    f"- roof_kind: {choices('RoofKind')}\n"
    f"- window_grid: {choices('WindowGrid')}\n"
    f"- door_kind: {choices('DoorKind')}\n"
    f"- canopy: {'|'.join(VISIBLE_OPTIONS['canopy'])}\n"
    f"- wall_decor: {choices('WallDecorKind')}\n"
    f"- material kinds: {'|'.join(MATERIALS)}\n"
    f"- materials: {{{choices('PaletteRole')}: {{kind, color: #rrggbb}}}}\n"
    "- floors: 1..3; shutters, casing, gutters: bool\n"
    "- chimneys: 0..3; skylights: 0..6; dormers: 0..4\n"
)
