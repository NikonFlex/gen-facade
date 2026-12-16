"""Формат листа SVG: общий для записи (svg.py) и разбора (parse.py).

Не настройка, а протокол: лист, записанный с одним значением, не прочитался бы
с другим, поэтому в конфиг не вынесено.
"""

from genfacade import dormers, porch_roofs, roof_items
from genfacade.schema import OpeningVariant, Severity, WallDecorKind

SVG_NS = "http://www.w3.org/2000/svg"

FACADE_CLASS = "facade"  # группа одной стороны
SIDE = "data-side"
CLS = "data-cls"         # элемент — rect с классом
ID = "data-id"
FLOOR = "data-floor"
PARENT = "data-parent"
MATERIAL = "data-material"
# Есть — материал в MATERIAL не свой, а зоны под элементом: в JSON у элемента его нет
# (материал элемента — «если отличается от зоны»), а в SVG материал у каждого элемента.
ZONE_MATERIAL = "data-zone-material"
VARIANT = "data-variant"
FIXED = "data-fixed"
ROLE = "data-role"       # зона отделки — polygon с ролью


# Протокол экспорта. HIDDEN исключает служебную геометрию из DXF.
WALLS, WINDOWS, DOORS, FINISH, ANNOTATIONS, HIDDEN = (
    "WALLS", "WINDOWS", "DOORS", "FINISH", "ANNOTATIONS", "HIDDEN")
CLASS_LAYERS = {
    **dict.fromkeys((
        FACADE_CLASS, "facade-top", "view", "wall", "step-wall", "step-cornice", "outline", "joint",
        "above-eaves", "roof", "roof-outline", "roof-item", "skylight", "skylight-glass",
        "porch-riser", *(kind.value for kind in roof_items.ItemKind),
        *(f"dormer-{part}" for part in dormers.Part),
        *(f"porch-{part}" for part in porch_roofs.Part),
    ), WALLS),
    **dict.fromkeys((
        "mullion", "door-glass", "trim-line", "window-pane", "window-sash",
        "forbidden-zone", "violation", *(level.value for level in Severity),
        *(f"wall-decor-{kind}" for kind in WallDecorKind),
    ), FINISH),
    **dict.fromkeys(("cast-shadow", "background", "trim-frame"), HIDDEN),
    **dict.fromkeys((
        "annotations", "ground", "title", "dim-line", "dim-text", "level-shelf", "level-marker",
        "level-text", "axis-line", "axis-bubble", "axis-text", "spec-swatch", "spec-label",
        "plan-wall", "plan-outline", "plan-window", "plan-door", "plan-entrance", "plan-sealed",
        "plan-forbidden", "plan-label", "plan-legend",
    ), ANNOTATIONS),
    "window-shape": WINDOWS,
}


def _classes(layer: str) -> frozenset[str]:
    return frozenset(name for name, target in CLASS_LAYERS.items() if target == layer)


WALL_PARTS = _classes(WALLS)
FINISH_PARTS = _classes(FINISH)
HIDDEN_PARTS = _classes(HIDDEN)
WINDOW_PARTS = _classes(WINDOWS)
ANNOTATION_PARTS = _classes(ANNOTATIONS)


def num(v: float) -> str:
    """Точное представление числа: разбор должен вернуть то же значение."""
    return repr(float(v))


def encode_variant(v: OpeningVariant) -> str:
    """Вариант строкой; схема переплёта — суффиксом и только если задана: старый лист без неё
    читается тем же `decode_variant` (gf#511)."""
    text = f"{v.kind}:{v.cols}:{v.rows}"
    return text if v.muntin is None else f"{text}:{v.muntin.value}"


def decode_variant(text: str) -> OpeningVariant:
    kind, cols, rows, *rest = text.split(":")
    return OpeningVariant(kind=kind, cols=int(cols), rows=int(rows),
                          muntin=rest[0] if rest else None)
