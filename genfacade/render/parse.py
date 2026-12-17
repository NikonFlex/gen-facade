"""SVG листа → элементы и зоны по сторонам: проверка, что SVG несёт всё из JSON."""

from xml.etree import ElementTree

from genfacade.render import sheet_format
from genfacade.schema import Element, ElementClass, FixedField, MaterialZone, Polygon, ZoneRole


def parse_sheet_svg(text: str, *, unique_sides: bool = False
                    ) -> dict[int, tuple[list[Element], list[MaterialZone]]]:
    """Сторона → (элементы, зоны) в том порядке, в каком они на листе."""
    # Разбираем только свой же лист, не чужие файлы — защита defusedxml не нужна.
    root = ElementTree.fromstring(text)  # noqa: S314
    result = {}
    # {*} — тег в любом пространстве имён: у листа оно SVG, и без этого g не найдётся. `.//` — не
    # только корень: у сводного вида (gf#518, Этап C) стороны лежат внутри карточки вида.
    for g in root.findall(".//{*}g"):
        if g.get("class") != sheet_format.FACADE_CLASS:
            continue
        elements = [_element(r) for r in g.findall(f"{{*}}rect[@{sheet_format.CLS}]")]
        zones = [_zone(p) for p in g.findall(f"{{*}}polygon[@{sheet_format.ROLE}]")]
        side = int(_attr(g, sheet_format.SIDE))
        if unique_sides and side in result:
            raise ValueError(f"сторона {side} повторяется в SVG")
        result[side] = (elements, zones)
    return result


def _element(r: ElementTree.Element) -> Element:
    element = Element(
        id=_attr(r, sheet_format.ID), cls=ElementClass(_attr(r, sheet_format.CLS)),
        x_m=float(_attr(r, "x")), y_m=float(_attr(r, "y")),
        w_m=float(_attr(r, "width")), h_m=float(_attr(r, "height")),
        parent=r.get(sheet_format.PARENT),
        material=None if r.get(sheet_format.ZONE_MATERIAL) else r.get(sheet_format.MATERIAL))
    floor = r.get(sheet_format.FLOOR)
    if floor is not None:
        element = element.model_copy(update={"floor": int(floor)})
    variant = r.get(sheet_format.VARIANT)
    if variant:
        element = element.model_copy(update={"variant": sheet_format.decode_variant(variant)})
    fixed = r.get(sheet_format.FIXED)
    if fixed:
        element = element.model_copy(update={"fixed": [FixedField(v) for v in fixed.split(",")]})
    return element


def _zone(p: ElementTree.Element) -> MaterialZone:
    pts: Polygon = []
    for pair in _attr(p, "points").split():
        x, y = pair.split(",")
        pts.append((float(x), float(y)))
    return MaterialZone(shape=pts, material=_attr(p, sheet_format.MATERIAL),
                        role=ZoneRole(_attr(p, sheet_format.ROLE)))


def _attr(node: ElementTree.Element, name: str) -> str:
    """Обязательный атрибут элемента: свой лист (render/svg.py) пишет их всегда;
    нет — лист чужой."""
    value = node.get(name)
    if value is None:
        raise ValueError(f"на листе нет атрибута {name}")
    return value
