"""Двуязычные шаблоны и согласование слов для корпуса шага 1."""

import tomllib
from functools import cache

from genfacade.config import DEFAULTS
from genfacade.models import ontology
from genfacade.models.step1_schema import SIDE_CODE
from genfacade.schema import RoofKind

DATA = tomllib.loads(DEFAULTS.joinpath("step1_phrases.toml").read_text())
ALL_SIDES = (*SIDE_CODE.values(), "all")
UNSUPPORTED_FEATURES = ontology.UNSUPPORTED_FEATURES
SYSTEM_PROMPT = DATA["system"].format(
    VISIBLE_FIELDS=ontology.VISIBLE_FIELDS,
    ENV_PHRASES="|".join(DATA["env_phrases"]),
    ALL_SIDES="|".join(ALL_SIDES),
    UNSUPPORTED_FEATURES="|".join(item[0] for item in UNSUPPORTED_FEATURES),
    **{k: ontology.choices(k) for k in (
        "PorchKind", "ColumnStyle", "RailingStyle", "DeckMaterial", "WallOpKind"
    )},
)


@cache
def _morph():
    # Инференс импортирует SYSTEM_PROMPT без обучающих зависимостей.
    from pymorphy3 import MorphAnalyzer

    return MorphAnalyzer()


@cache
def agree(adjective: str, noun: str, case: str) -> str:
    """Род берём из существительного, падеж задаёт шаблон."""
    head = next(p for p in _morph().parse(noun) if p.tag.POS == "NOUN")
    modifier = next(p for p in _morph().parse(adjective) if p.tag.POS == "ADJF")
    target = {"sing", case}
    word = head.inflect(target)
    attr = modifier.inflect(target | {head.tag.gender})
    if not word or not attr:
        raise ValueError(f"Не удалось согласовать {adjective} {noun} ({case})")
    return f"{attr.word} {word.word}"


@cache
def roof_forms(kind: RoofKind) -> tuple[str, str, str]:
    adj, noun = ontology.ROOF_RU[kind].split()
    return (
        agree(adj, DATA["roof_synonym"], "nomn"),
        agree(adj, noun, "ablt"),
        agree(adj, noun, "accs"),
    )


def side_name(code: str, index: int) -> str:
    name = DATA["side_names"][code][index]
    if index or code not in SIDE_CODE.values():
        return name
    return agree(name, DATA["wall_noun"], "nomn")


def _freeze(value):
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def bank(name: str):
    """Старые импорты фразовых банков сохраняют кортежи и ленивую загрузку словаря."""
    if name == "NEG_ROOF_LABELS":
        return {k: (roof_forms(k)[2], DATA["roof_negative_en"][k]) for k in RoofKind}
    if name == "ROOF_PHRASES":
        return {k: (roof_phrases(k), tuple(DATA["roof_en"][k])) for k in RoofKind}
    if name == "SIDE_NAMES":
        return {code: (agree(DATA["side_names"][code][0], DATA["wall_noun"], "accs")
                       if code in SIDE_CODE.values() else side_name(code, 0), side_name(code, 1))
                for code in ALL_SIDES}
    if name.isupper() and name.lower() in DATA:
        return _freeze(DATA[name.lower()])
    raise AttributeError(name)


def roof_phrases(kind: RoofKind) -> tuple[str, str]:
    name, with_roof, _ = roof_forms(kind)
    return DATA["text"]["with_roof"][0].format(roof=with_roof), name
