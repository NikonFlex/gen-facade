"""Лексика фасадов. Более длинные имена закрывают вложенные названия."""

import re
from functools import cache
from typing import cast

from lume.contracts import MaterialKind, OklchColor
from lume.contracts.style_registry import load_style_registry

registry = cache(load_style_registry)

_STYLES = (
    "минимализм|minimalis",
    "хай[- ]?тек|hi[- ]?tech|high tech",
    "современн\\w* архитектур|modern",
    "барнхаус|barnhouse|barn house",
    "скандинав|scandinav",
    "шведск|swedish",
    "финск|finnish",
    "шале|chalet",
    "фахверк|fachwerk|half.timber",
    "русск\\w* деревянн|russian wooden",
    "усадьб|manor",
    "российск\\w* коттедж|russian cottage",
    "классик|классическ|classic",
    "неокласс|neoclass",
    "английск|english",
    "георгиан|georgian",
    "колониальн|colonial",
    "фармхаус|farmhouse",
    "крафтсман|craftsman",
    "райт|прери|wright|prairie",
    "средиземномор|mediterranean",
    "прованс|provence",
    "итальянск|italian",
    "испанск|spanish",
)

_MATERIALS = {
    MaterialKind.STUCCO: r"декоративн\w* штукатур|decorative plaster|стукко",
    MaterialKind.ARTIFICIAL_STONE: r"искусственн\w* кам|cultured stone",
    MaterialKind.NATURAL_STONE: r"природн\w* кам|бут\b|бутов|гранит|камень|granite|stone",
    MaterialKind.TIMBER_CLADDING: "планкен|вагонк|дерев[ояау]|обшивк|timber|wood|cladding",
    MaterialKind.LOG: "бревн|бревен|сруб",
    MaterialKind.BRICK: "кирпич",
    MaterialKind.PLASTER: "штукатур",
    MaterialKind.CONCRETE: "бетон",
    MaterialKind.CLINKER_TILE: "клинкер|clinker",
    MaterialKind.STANDING_SEAM: r"(?:стояч\w* )?фальц",
    MaterialKind.METAL_PANEL: "металлопанел|металлокассет|metal cassette",
    MaterialKind.FIBER_CEMENT: "фиброцемент|fibre cement",
    MaterialKind.COMPOSITE_PANEL: "композит|composite",
    MaterialKind.SLATE: "сланец|сланц",
    MaterialKind.CERAMIC_TILE: "черепиц|керамик|ceramic",
    MaterialKind.GLASS: "стекл",
    MaterialKind.LIME_WASH: "извест|побелк|limewash|whitewash",
}
_COLORS = {
    "бел|white": (0.98, 0, 0),
    "молоч|milky|ivory": (0.95, 0.022, 90),
    "беж|beige": (0.84, 0.05, 79),
    "песоч|sand": (0.79, 0.085, 81),
    "сер(?:ы|а|о|у)|gr[ae]y": (0.62, 0, 0),
    "графит|graphite": (0.33, 0.012, 252),
    "антрацит|anthracite": (0.25, 0.01, 251),
    "черн|black": (0.14, 0, 0),
    "терракот|terracotta": (0.57, 0.13, 40),
    "красн|red": (0.53, 0.19, 28),
    "коричнев|brown": (0.42, 0.07, 54),
    "шоколад|chocolate": (0.31, 0.063, 48),
    "зелен|green": (0.5, 0.11, 146),
    "оливк|olive": (0.54, 0.09, 111),
    "син(?:и|е|я|ю)|blue": (0.44, 0.14, 263),
    "охр|ochre": (0.7, 0.13, 77),
    "светл|light": (0.9, 0.01, 90),
    "темн|dark": (0.28, 0.01, 260),
}
_ITEMS = {
    1: r"балк\w* фахверк\w*|timber beams",
    5: r"пилястр\w*|pilasters?",
    8: r"углов\w* (?:каменн\w* )?руст\w*|quoins?",
    10: r"межэтажн\w* пояс\w*|belt course",
    11: r"карниз\w*|cornice",
    39: r"треугольн\w* сандрик\w*|triangular pediments?",
    40: r"(?:лучков|сегментн)\w* сандрик\w*|segmental pediments?",
    42: r"каменн\w* подоконник\w*|stone sills?",
    45: r"филенчат\w* ставн\w*|ставн\w* филенчат\w*|paneled shutters?",
    46: r"жалюзийн\w* ставн\w*|ставн\w*(?: жалюзийн\w*)?|louvered shutters?|shutters?",
    50: r"переплет\w* craftsman",
    51: r"переплет\w* prairie",
    63: r"двер\w* craftsman",
    54: r"цветочниц\w*|flower boxes",
    75: r"^двускатный$|двускатн\w* козыр\w*|щип\w* над вход\w*|gable canopy",
    89: r"крыльц\w* (?:с|на) колонн\w*|columned porch",
    98: r"террас\w*|terrace",
    107: r"веранд\w*|veranda",
    106: r"балкон\w*|balcony",
    114: r"дымов\w* труб\w*|дымоход\w*|chimney",
    117: r"водосток\w*|водосточн\w* труб\w*|downspout",
    124: r"мансардн\w* ок(?:н|он)\w*(?: в скате)?|skylights?",
    125: r"(?:двускатн\w* )?(?:слухов\w* ок(?:н|он)\w*|люкарн\w*)|(?:gable )?dormers?",
    126: r"односкатн\w* (?:слухов\w* ок(?:н|он)\w*|люкарн\w*)|shed dormers?",
    134: r"(?:настенн\w* )?бра|wall sconces?",
    145: r"вечерн\w* (?:свет|подсветк\w*)|evening light",
    175: r"гаражн\w* ворот\w*|garage doors?",
}


@cache
def _catalog() -> re.Pattern:
    names = {
        i.item_id: re.escape(i.name.casefold().replace("ё", "е"))
        for i in registry().items
        if i.item_id not in (50, 51, 63, 75)
    }
    for number, pattern in _ITEMS.items():
        names[number] = names[number] + "|" + pattern if number in names else pattern
    # Варианты ставен и сандриков должны опережать краткие прилагательные.
    order = [109, 48, 45, 46, 39, 40, 125, 126, 124, 75, 89, 92, 54]
    ids = dict.fromkeys(order + sorted(names, key=lambda i: -len(names[i])))
    return re.compile(r"\b(?:" + "|".join(f"(?P<i{i}>{names[i]})" for i in ids) + r")\b")


def catalog_words(text: str) -> tuple[str, tuple[str, ...]]:
    text = re.sub(r"двускатн\w* и (?=односкатн\w* слухов)", "люкарна и ", text)
    ids = [cast(str, m.lastgroup)[1:] for m in _catalog().finditer(text)]
    rest = _catalog().sub(" ", text)
    ids.extend(re.findall(r"\b(?:override|элемент|item)\s*#?(\d+)", rest))
    return rest, tuple(dict.fromkeys(ids))


def style_words(text: str) -> tuple[str, list[int]]:
    ids = [int(n) for n in re.findall(r"\b(?:стиль|style)\s*#?(\d+)", text)]
    for p in registry().profiles:
        pattern = rf"\b(?:{re.escape(p.label.casefold())}|(?:{_STYLES[p.profile_id - 1]})\w*)\b"
        text, count = re.subn(pattern, " ", text)
        if count:
            ids.append(p.profile_id)
    return text, ids


_ROLES = ("primary", "secondary", "accent")
_MARKERS = (
    "основн|стен|primary|walls?",
    "вторич|второстеп|второй|крыш|кровл|secondary|roof",
    "акцент|рам|столяр|accent|frames?",
)


@cache
def _tokens() -> tuple[re.Pattern, list]:
    pairs: list[tuple[str, int | MaterialKind | OklchColor]] = [
        (r"(?:" + s + r")\w*", i) for i, s in enumerate(_MARKERS)
    ]
    for m, pattern in _MATERIALS.items():
        pairs.append((m.value.replace("_", r"[-_ ]") + "|" + pattern, m))
    pairs.extend(
        (s, OklchColor(lightness=light, chroma=c, hue_deg=h))
        for s, (light, c, h) in _COLORS.items()
    )
    regex = "|".join(f"(?P<t{i}>{s})" for i, (s, _) in enumerate(pairs))
    return re.compile(r"\b(?:" + regex + r")\w*"), [v for _, v in pairs]


def finishes(text: str):
    pattern, values = _tokens()
    role = 0
    used = {}
    for match in pattern.finditer(text):
        value = values[cast(int, match.lastindex) - 1]
        if isinstance(value, int):
            role = value
            used.clear()
            continue
        kind = "material" if isinstance(value, MaterialKind) else "color"
        if kind in used and "," in text[used[kind] : match.start()] and role < 2:
            role += 1
            used.clear()
        used[kind] = match.end()
        yield f"{_ROLES[role]}_{kind}", value
