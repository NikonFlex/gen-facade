"""Profile v1. Relative tolerances are diagnostic conventions, not building regulations."""

from .core import Element

OPENINGS = {"window", "door", "garage_door"}
TRIM = {"molding", "sill", "blind"}
ENTRY = {"canopy", "porch"}
DOORS = {"door", "garage_door"}
TARGETS = {
    "molding": OPENINGS,
    "sill": {"window"},
    "blind": {"window"},
    "canopy": DOORS,
    "porch": {"door"},
}
EPS = 1e-8
EDGE_FRACTION = 0.05
BLIND_GAP = 0.25
BLIND_HEIGHT_ERROR = 0.2
CANOPY_GAP = 0.5


def right(item: Element) -> float:
    return item.x + item.width


def top(item: Element) -> float:
    return item.y + item.height


def intersects(a: Element, b: Element) -> bool:
    return (min(right(a), right(b)) - max(a.x, b.x) > EPS
            and min(top(a), top(b)) - max(a.y, b.y) > EPS)


def _blind(part: Element, window: Element) -> str | None:
    gap = max(window.x - right(part), part.x - right(window))
    if not -EPS <= gap <= BLIND_GAP * window.width + EPS:
        return "Ставня должна стоять сбоку от окна"
    if part.width > window.width + EPS:
        return "Ставня шире окна"
    error = max(abs(part.y - window.y), abs(top(part) - top(window)))
    if error > BLIND_HEIGHT_ERROR * window.height + EPS:
        return "Края ставни не согласованы с высотой окна"
    return None


def mismatch(part: Element, opening: Element) -> str | None:
    """Compare only projected extents. A porch is a landing at the door threshold."""
    if part.type == "blind":
        return _blind(part, opening)
    pad = opening.width * EDGE_FRACTION + EPS
    if part.x > opening.x + pad or right(part) < right(opening) - pad:
        return "Деталь не перекрывает ширину проёма"
    margin = opening.height * EDGE_FRACTION + EPS
    if part.type == "molding":
        if part.y > opening.y + margin or top(part) < top(opening) - margin:
            return "Наличник не охватывает проём по высоте"
    elif part.type == "canopy":
        if not -EPS <= part.y - top(opening) <= CANOPY_GAP * opening.height + EPS:
            return "Козырёк должен располагаться над дверью вблизи её верхнего края"
    elif abs(top(part) - opening.y) > margin:
        return ("Площадка крыльца не совпадает с порогом" if part.type == "porch"
                else "Подоконник не совпадает с нижним краем окна")
    return None


def candidates(part: Element, items: list[Element]) -> list[Element]:
    return [e for e in items if e.type in TARGETS[part.type]
            and (part.parent is None or part.parent == e.id)]


def family(part: Element, items: list[Element]) -> str:
    """Infer an owner only when the projected relation is unambiguous."""
    if part.type not in TARGETS:
        return part.id
    if part.parent:
        return part.parent
    matches = [e.id for e in candidates(part, items) if not mismatch(part, e)]
    return matches[0] if len(matches) == 1 else part.id
