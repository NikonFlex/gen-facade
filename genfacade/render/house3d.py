"""Дом объёмом для просмотра: стены по контуру плана, фасад стороны — текстурой, крыша — скатами
из roof.py (над прямоугольным домом, gf#320) или плоская, стена над карнизом — цветом стены;
выступы (цоколь, карниз, подоконник, козырёк, крыльцо) идут отдельно и несут класс и вид — форму
по ним строит viewer/static/house3d_relief.js (gf#305). Проёмы (gf#534) — вырез в стене, откос
глубиной по материалу, 3D-рама с переплётом и стеклом, дверь, наличник и ставня; размеры и глубина
откосов — в [house3d] drawing.toml.

Это просмотр листа, а не 3D-модель для GenPlan: окна в 3D-конвертер — шаг 7, его делает Егор
(docs/decisions.md, 21.09 — «для демонстрации достаточно натянуть фасад на куб»). Координаты —
метры плана, y вверх. Сторона i идёт от угла i к углу i+1 по часовой; снаружи её левый край —
угол i+1, от него отсчитывается x фасада (как оси листа в render/svg.py).
"""

import math
from typing import NamedTuple

import shapely

from genfacade import dormers, parts, porch_roofs, roof, roof_items, skylights, window_shape
from genfacade.config import Config, House3d
from genfacade.derive import DERIVED
from genfacade.render import shapes, trim
from genfacade.render.decor import wall_decor
from genfacade.render.svg import (
    Pen,
    Top,
    arch_shutter_contour,
    deck_fill,
    decor_fill,
    door_glass,
    door_panes,
    element_fill,
    element_material,
    facade_svg,
    foot_of,
    mullion_segments,
    pen_for,
    porch_fill,
    swatch,
)
from genfacade.schema import (
    EPS,
    OPENINGS,
    DeckMaterial,
    Element,
    ElementClass,
    FacadeSheet,
    MaterialZone,
    PaletteRole,
    Point,
    Polygon,
    SideFacade,
    VariantKind,
    ZoneRole,
    signed_area,
)
from genfacade.unfold import plan_corners

TRIM_OF = {cls: trim for trim, cls in DERIVED.items()}  # класс выводимого элемента → его вид у дома
BUILT_TRIMS = (ElementClass.MOLDING, ElementClass.BLIND)  # наличник и ставня: 3D-мешем (gf#534)


def house_3d(sheet: FacadeSheet, cfg: Config) -> dict:
    """Углы контура, высота карниза и стены: края в плане, нормаль наружу, выпуклость левого угла,
    SVG фасада. Контур не ортогональный или не замкнут — PlanError из plan_corners."""
    raw = sheet
    sheet = porch_roofs.settled(sheet, cfg)
    corners = plan_corners([f.side for f in sheet.facades])
    pen = pen_for(sheet, cfg)
    look = _look(sheet, cfg.drawing.house3d)
    whole = _gable_walls(sheet)
    walls: list[dict] = [{
        "side": f.side.index,
        "left": corners[(k + 1) % len(corners)],
        "right": corners[k],
        "normal": f.side.orientation,
        "length_m": f.side.length_m,
        "convex_left": _convex(corners, (k + 1) % len(corners)),
        "height_m": max((y for _, y in (whole[k].facade if k in whole else f).silhouette or []),
                        default=sheet.spec.eaves_m),
        # Силуэт стены (x от левого края, высота): обводка — по нему, а не по прямоугольнику
        # текстуры, иначе у стены со ступенью рамка висит над нижней частью (gf#431). Нет — рамка.
        # У стены с фронтоном силуэт — вместе с фронтоном: одна грань, одна текстура.
        "outline": (whole[k].facade if k in whole else f).silhouette,
        # Основной материал стены — им режим «Презентация» выбирает рельеф поверхности (gf#396);
        # на текстуре стены он уже залит рисунком, метры — как у зоны основной отделки.
        "material": (main := next((z.material for z in f.zones if z.role is ZoneRole.MAIN), None)),
        # Цвет стены — откосам проёмов: в текстуре он уже нарисован, а откосам нужна заливка.
        "color": pen.colors.get(main or "", pen.cfg.library.fill.wall),
        # Проёмы объёмом (gf#534): вырез в стене, откос глубиной по материалу, 3D-рама, стекло.
        "openings": _openings(f, whole.get(k), pen, look, sheet.spec.eaves_m),
        # Наличники и ставни — 3D-мешами наружу от стены, а не рисунком (gf#534).
        "trims": _trims(f, whole.get(k), pen, look, sheet.spec.eaves_m),
        # Стилевой декор стены (gf#542): куски балок, руста и пилястр и их выступ из стены.
        **_decor(whole[k].facade if k in whole else f, pen),
        # Зоны второй отделки (акцент, пояс) для PBR в «Презентации» (gf#563).
        "zones": _wall_zones(f, whole.get(k), pen, look, sheet.spec.eaves_m),
        "svg": _wall_svg(f, whole.get(k), pen, look),
        "relief": _relief(f, pen, look, _concave_adj_eaves(sheet, corners, k)),
        # Остекление окон и остеклённых дверей (gf#529): по этим многоугольникам режим
        # «Презентация» строит 3D-стёкла — бликуют окна, а не стена.
        "glazing": _glazing(f, whole.get(k), pen, look, cfg, sheet.spec.eaves_m),
    } for k, f in enumerate(sheet.facades)]
    roof_part = _roof(sheet, pen, corners, look)
    used: set[str] = {
        m for m in (
            *(r["material"] for w in walls for r in w["relief"]),
            *(z["material"] for w in walls for z in w["zones"]),
            roof_part["material"], roof_part["wall_material"], *(w["material"] for w in walls),
        ) if isinstance(m, str)
    }
    swatches = {m: s for m in used if (s := swatch(m, pen)) is not None}
    # Виды материалов палитры (кирпич, дерево, штукатурка…): по ним 3D выбирает шероховатость и
    # рельеф поверхности — в смотрелке нет таблицы видов, только сыгранные рисунки (gf#396).
    kinds = {m: pen.kinds[m] for m in used}
    return {"corners": corners, "eaves_m": sheet.spec.eaves_m,
            "trim": cfg.sheet.trim.model_dump(), "walls": walls, "roof": roof_part,
            "items": _items(sheet, cfg) | _awnings(raw, pen, roof_part), "swatches": swatches,
            "kinds": kinds, "pbr": cfg.library.pbr(),
            # Окружение 3D-презентации (gf#560): стиль дома и его биом из drawing.toml. Стиля нет
            # в таблице 12 — окружение по умолчанию; ручной выбор среды делает смотрелка.
            "style": sheet.spec.style,
            "environment": cfg.styles.environment(sheet.spec.style,
                                                  cfg.drawing.house3d.environment_default)}


class Whole(NamedTuple):
    """Стена вместе с фронтоном: сторона с силуэтом в одну грань, стена над карнизом и зона
    фронтона листа (`roof.sheet_gables`)."""

    facade: SideFacade
    above: list[Polygon]
    zone: Polygon | None


def _gable_walls(sheet: FacadeSheet) -> dict[int, Whole]:
    """Стены, у которых над карнизом идёт фронтон, — со силуэтом вместе с ним. В 3D это одна грань
    с одной текстурой: фронтон отдельной гранью давал шов по карнизу и разрезал окна, что стоят
    через карниз (хозяин 14.11: «почему есть какая-то линия, после которой дома по-другому
    выглядят»). Фронтон, не слившийся со стеной в один многоугольник, остаётся гранью крыши.
    Слияние — `roof.merged_walls`: его же берёт лист, чтобы шва не было и в 2D."""
    return {k: Whole(sheet.facades[k].model_copy(update={"silhouette": whole.silhouette}),
                     whole.above, whole.zone)
            for k, whole in roof.merged_walls(sheet).items()}


def _wall_svg(f: SideFacade, whole: Whole | None, pen: Pen, look: House3d) -> str:
    """Текстура стены; у стены с фронтоном — вместе с ним: стена над карнизом основной отделкой,
    окна во фронтоне — тем же рисунком, что окна под карнизом."""
    if whole is None:
        return facade_svg(_flat(f, look), pen)
    over = Top(above=whole.above, gable=whole.zone, merged=True)
    return facade_svg(_flat(whole.facade, look), pen, over)


def _wall_limit(f: SideFacade, whole: Whole | None, eaves: float,
                offset: float) -> tuple[shapely.Polygon, window_shape.Gable | None]:
    """Грань стены для окон: её высота (со щипцом, если он слит) и место окна во фронтоне —
    общее у остекления (gf#529) и проёмов (gf#534)."""
    face = whole.facade if whole is not None else f
    height = max((y for _, y in face.silhouette or []), default=eaves)
    gable = (window_shape.gable_room(f.side.length_m, eaves, whole.zone, offset)
             if whole is not None and whole.zone is not None else None)
    return shapely.box(0.0, 0.0, f.side.length_m, height), gable


def _glazing(f: SideFacade, whole: Whole | None, pen: Pen, look: House3d,
             cfg: Config, eaves: float) -> list[Polygon]:
    """Остекление стены (gf#529) в метрах фасада: окна — по контуру вида (`window_shape`), двери
    с вариантным стеклом — по областям стекла листа (`door_glass`). Окно ужимается на раму на
    `glazing_inset_m` и режется по грани стены: часть окна выше карниза у стены без слитого
    фронтона уже стекло кровли (roof.windows)."""
    limit, gable = _wall_limit(f, whole, eaves, cfg.checks.slope_offset_m)
    out: list[Polygon] = []
    for e in f.elements:
        if e.cls is ElementClass.WINDOW:
            out += _clipped(window_shape.outline(e, gable), look.glazing_inset_m, limit)
        elif e.cls is ElementClass.DOOR:
            for x, y, w, h in door_glass(e, pen):
                out += _clipped([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], 0.0, limit)
    return out


def _clipped(shape: Polygon, inset: float, limit: shapely.Geometry) -> list[Polygon]:
    """Многоугольник, ужатый внутрь на `inset` и обрезанный гранью стены. Пустое сжатие —
    прежний контур: стекло не должно исчезать у маленького окна."""
    part = shapely.Polygon(shape)
    if inset > 0:
        shrunk = part.buffer(-inset, join_style="mitre")
        part = max((g for g in getattr(shrunk, "geoms", [shrunk]) if g.geom_type == "Polygon"),
                   key=lambda g: g.area, default=part)
    cut = part.intersection(limit)
    return [[(x, y) for x, y in g.exterior.coords[:-1]]
            for g in getattr(cut, "geoms", [cut]) if g.geom_type == "Polygon" and g.area > EPS]


def _opening_shape(e: Element, gable: window_shape.Gable | None) -> Polygon:
    """Контур проёма в метрах фасада: у окна — по виду (арка, овал, срез скатом), у двери —
    прямоугольник рамки."""
    if e.cls is ElementClass.WINDOW:
        return window_shape.outline(e, gable)
    box = shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
    return [(x, y) for x, y in box.exterior.coords[:-1]]


def _largest(geom: shapely.Geometry) -> shapely.Polygon | None:
    """Наибольший многоугольник пересечения: проём, срезанный гранью стены, — один вырез."""
    best = None
    for part in getattr(geom, "geoms", [geom]):
        if part.geom_type == "Polygon" and not part.is_empty:
            if best is None or part.area > best.area:
                best = part
    return best


def _openings(f: SideFacade, whole: Whole | None, pen: Pen, look: House3d,
              eaves: float) -> list[dict]:
    """Проёмы стены объёмом (gf#534): полигон в метрах фасада, глубина откоса по материалу стены
    и виду окна, рама, переплёт, вид двери, стекло. Окно целиком выше грани стены — оно в кровле,
    выреза в стене нет."""
    limit, gable = _wall_limit(f, whole, eaves, pen.cfg.checks.slope_offset_m)
    material = next((z.material for z in f.zones if z.role is ZoneRole.MAIN), None)
    found = []
    for e in f.elements:
        if e.cls not in OPENINGS:
            continue
        part = _largest(shapely.Polygon(_opening_shape(e, gable)).intersection(limit))
        if part is not None and part.area > EPS:
            found.append(_opening(e, part, pen, look, material, f))
    return found


def _opening(e: Element, part: shapely.Polygon, pen: Pen, look: House3d,
             material: str | None, f: SideFacade) -> dict:
    """Запись проёма: прямоугольник, контур, класс, откос, рама и переплёт, дверь и стекло."""
    variant = e.variant.kind if e.variant is not None else None
    glass = door_glass(e, pen) if e.cls is ElementClass.DOOR else []
    return {
        "x0": part.bounds[0], "y0": part.bounds[1], "x1": part.bounds[2], "y1": part.bounds[3],
        "outline": [(x, y) for x, y in part.exterior.coords[:-1]],
        "cls": e.cls,
        "reveal_m": look.reveal_m.depth(pen.kinds.get(material or ""), variant),
        "frame_m": look.frame_m,
        "cols": e.variant.cols if e.variant is not None else 1,
        "rows": e.variant.rows if e.variant is not None else 1,
        "muntin": _muntin(e, pen, part),
        "door_style": pen.trim.door if e.cls is ElementClass.DOOR else None,
        "door": _door_leaf(e, pen),
        "frame_color": _frame_color(e, pen),
        "door_color": element_fill(e, pen) if e.cls is not ElementClass.WINDOW else None,
        "has_glass": e.cls is ElementClass.WINDOW or bool(glass),
        "glass": glass,
        "has_sill": any(x.cls is ElementClass.SILL and x.parent == e.id for x in f.elements),
    }


def _muntin(e: Element, pen: Pen, part: shapely.Polygon) -> dict | None:
    if e.variant is None:
        return None
    if e.cls is ElementClass.DOOR:
        boxes = [pane for pane, divided in door_panes(e, pen) if divided]
    else:
        boxes = [(e.x_m, e.y_m, e.w_m, e.h_m)]
    lines = (line for rect in boxes for line in mullion_segments(e, pen.cfg, rect, part))
    return {"scheme": e.variant.muntin, "segments": [(*a, *b) for a, b in lines]}


def _door_leaf(e: Element, pen: Pen) -> dict | None:
    """Рисунок полотна двери (derive.toml): форма, филёнки и области стекла."""
    if e.cls is not ElementClass.DOOR:
        return None
    leaf = pen.cfg.derive.look("door", pen.trim.door)
    return {"shape": leaf.shape, "cols": leaf.cols, "rows": leaf.rows, "inset": leaf.inset,
            "side_share": leaf.side_share, "box": trim.leaf_box(e, leaf),
            "segments": trim.relief(e, leaf).segments()}


def _frame_color(e: Element, pen: Pen) -> str:
    """Цвет 3D-рамы: цвет материала окна, без материала — цвет отделки дома."""
    if e.material is not None:
        return pen.colors.get(e.material, element_fill(e, pen))
    return pen.colors.get(PaletteRole.TRIM, element_fill(e, pen))


def _shutter_side(e: Element, by_id: dict[str, Element]) -> str | None:
    """С какой стороны от своего окна стоит ставня (gf#563): вокруг этого края (петли у окна)
    створка поворачивается наружу в 3D-презентации."""
    if e.cls is not ElementClass.BLIND or e.parent is None:
        return None
    parent = by_id.get(e.parent)
    if parent is None:
        return None
    return "left" if e.x_m + e.w_m / 2 < parent.x_m + parent.w_m / 2 else "right"


def _largest_ring(geom: shapely.Geometry) -> Polygon | None:
    """Внешнее кольцо наибольшего полигона геометрии или None."""
    parts = [p for p in getattr(geom, "geoms", [geom])
             if isinstance(p, shapely.Polygon) and p.area > EPS]
    best = max(parts, key=lambda p: p.area, default=None)
    return [(x, y) for x, y in best.exterior.coords[:-1]] if best is not None else None


def _casing_ring(parent: Element | None, e: Element, gable: window_shape.Gable | None,
                 wall_poly: shapely.Polygon) -> dict:
    """Фигурный контур 3D-наличника (`outer`/`hole`, gf#587): для скошенных, арочных и овальных
    окон, а также наличников, подрезанных силуэтом фронтона — чтобы не торчали за скат крыши."""
    if parent is None:
        return {}
    raw = shapely.Polygon(window_shape.casing(parent, e, gable)).intersection(wall_poly)
    box = shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
    if raw.is_empty or raw.equals_exact(box, EPS):
        return {}
    outer = _largest_ring(raw)
    win = shapely.Polygon(window_shape.outline(parent, gable)).intersection(wall_poly)
    hole = _largest_ring(win)
    return {"outer": outer, "hole": hole} if outer and hole else {}


def _shutter_ring(parent: Element | None, e: Element, wall_poly: shapely.Polygon) -> dict:
    """Фигурный контур 3D-ставни (`outer`, gf#660): у арочного окна верх створки повторяет
    половину дуги арки (как в 2D `svg.py`), обрезанную по силуэту стены."""
    if (
        parent is None
        or parent.cls is not ElementClass.WINDOW
        or parent.variant is None
        or parent.variant.kind is not VariantKind.ARCH
    ):
        return {}
    raw = shapely.Polygon(arch_shutter_contour(e, parent)).intersection(wall_poly)
    outer = _largest_ring(raw)
    return {"outer": outer} if outer else {}


def _trims(f: SideFacade, whole: Whole | None, pen: Pen, look: House3d,
           eaves: float) -> list[dict]:
    """Наличники и ставни стены (gf#534): рамка элемента, вид из derive.toml, цвет листа и вынос
    наружу — форму по ним строит просмотр; непрямоугольный или обрезанный фронтоном наличник
    несёт контур `outer`/`hole` (gf#587), а арочная ставня — контур `outer` (gf#660)."""
    by_id = {e.id: e for e in f.elements}
    face = whole.facade if whole is not None else f
    wall_poly = shapely.Polygon(face.silhouette or [
        (0.0, 0.0), (f.side.length_m, 0.0), (f.side.length_m, eaves), (0.0, eaves),
    ])
    _, gable = _wall_limit(f, whole, eaves, pen.cfg.checks.slope_offset_m)
    out = []
    for e in f.elements:
        if e.cls not in BUILT_TRIMS:
            continue
        name = "casing" if e.cls is ElementClass.MOLDING else "shutters"
        kind = pen.trim.casing if e.cls is ElementClass.MOLDING else pen.trim.shutters
        form = pen.cfg.derive.find(name, kind)
        item = {
            "cls": e.cls, "x0": e.x_m, "y0": e.y_m, "x1": e.x_m + e.w_m, "y1": e.y_m + e.h_m,
            "color": element_fill(e, pen), "material": element_material(e, pen),
            "shape": form.shape if form is not None else None,
            "width_m": getattr(form, "width_m", 0.0), "rise_m": getattr(form, "rise_m", 0.0),
            "project_m": look.casing_out_m if e.cls is ElementClass.MOLDING else look.shutter_out_m,
            "face_m": look.shutter_face_m,
            "side": _shutter_side(e, by_id),
        }
        parent = by_id.get(e.parent) if e.parent is not None else None
        if e.cls is ElementClass.MOLDING:
            item |= _casing_ring(parent, e, gable, wall_poly)
        else:
            item |= _shutter_ring(parent, e, wall_poly)
        out.append(item)
    return out


def _wall_zones(f: SideFacade, whole: Whole | None, pen: Pen, look: House3d,
                eaves: float) -> list[dict]:
    """Зоны отделки стены, кроме основной и выступов (акцент, пояс): полигоны с вырезанными
    проёмами для 3D-презентации (gf#563) — каждая зона получает свой PBR-материал и цвет."""
    face = whole.facade if whole is not None else f
    wall_ring = face.silhouette or [
        (0.0, 0.0), (f.side.length_m, 0.0), (f.side.length_m, eaves), (0.0, eaves),
    ]
    wall_poly = shapely.Polygon(wall_ring)
    limit, gable = _wall_limit(f, whole, eaves, pen.cfg.checks.slope_offset_m)
    holes = [shapely.Polygon(_opening_shape(e, gable)).intersection(limit)
             for e in f.elements if e.cls in OPENINGS]
    cut_area = wall_poly.difference(shapely.unary_union(holes)) if holes else wall_poly
    out: list[dict] = []
    for z in f.zones:
        if z.role is ZoneRole.MAIN or z.role in look.relief_role:
            continue
        clipped = shapely.Polygon(z.shape).intersection(cut_area)
        for part in getattr(clipped, "geoms", [clipped]):
            if isinstance(part, shapely.Polygon) and part.area > EPS:
                out.append({
                    "role": z.role,
                    "material": z.material,
                    "color": pen.colors.get(z.material, pen.cfg.library.fill.wall),
                    "kind": pen.kinds.get(z.material),
                    "outer": [(x, y) for x, y in part.exterior.coords[:-1]],
                    "holes": [[(x, y) for x, y in ring.coords[:-1]] for ring in part.interiors],
                })
    return out


def _decor(f: SideFacade, pen: Pen) -> dict:
    """Стилевой декор стены (gf#542): куски в метрах фасада, выступ и цвет. Форму строит просмотр
    выдавливанием полигона — той же геометрии, что лист (`render/decor.py`)."""
    found = wall_decor(f, pen.spec, pen.cfg)
    return {"decor_kind": found.kind,
            "decor": [{"part": piece.part, "points": piece.shape, "depth": found.out_m,
                       "color": decor_fill(pen)} for piece in found.pieces]}


def _items(sheet: FacadeSheet, cfg: Config) -> dict:
    """Трубы и водосток в объёме (gf#454): метры плана и высота; труба — призма по четырём углам,
    желоб — брусок по оси, водосточная труба — цилиндр и отвод к желобу."""
    look = cfg.sheet.roof_items
    found = roof_items.roof_items(sheet, look)
    return {
        "chimneys": [{"footprint": c.footprint, "z0": c.z0, "z1": c.z1, "color": look.chimney_fill}
                     for c in found.chimneys],
        "gutters": [{"a": g.a, "b": g.b, "z": g.z, "za": g.z_ends()[0], "zb": g.z_ends()[1],
                     "size": g.size, "color": look.gutter_fill}
                    for g in found.gutters],
        "pipes": [{"center": p.center, "elbow": p.elbow, "z_top": p.z_top,
                   "diameter": p.diameter, "color": look.gutter_fill, "radius": p.radius,
                   "path": p.path(), "funnel": p.funnel()} for p in found.pipes]}


def _awnings(sheet: FacadeSheet, pen: Pen, roof_part: dict) -> dict:
    """Навесы на столбах в объёме (gf#472): кровля — призма по профилю (расстояние от стены,
    высота), выдавленная вдоль стены от левого края `left` по `u`, `n` — наружная нормаль;
    столбы — призмы по центру в плане до высоты `z1`; фронтон двускатного навеса — многоугольник
    стены дома (`awning_gables`), как стена над карнизом; настил — призма по четырём углам плана
    от `z0` до `z1`, цветом цоколя. Кровля того же материала, что кровля дома;
    плита с постоянной толщиной — плоскими гранями `awning_faces` (как скаты дома: тот же рисунок
    кровли идёт по скату без шва), остальное (плоская кровля) — призмой.

    Стиль террасы (gf#539): `columns` и `rails` — куски колонн и ограждения (квадратное сечение
    от точки до точки), `decks` несут вид настила `kind` для текстуры доски/камня. `posts` —
    прежняя запись столбов (IFC и проверки), 3D рисует `columns`, когда они есть."""
    look = pen.cfg.sheet.porch_roof
    found = porch_roofs.find(sheet, pen.cfg)
    wall_fill = pen.colors.get(PaletteRole.MAIN, pen.cfg.library.fill.wall)
    decks: list[dict] = [
        {"footprint": d.ring, "z0": d.z0, "z1": d.z1, "color": deck_fill(pen), "kind": a.deck,
         "tint": look.post_fill if a.deck is DeckMaterial.WOOD else deck_fill(pen)}
        for a in found for d in (*a.decks, *a.stairs)]
    decks += [{"footprint": d.ring, "z0": d.z0, "z1": d.z1, "color": wall_fill, "kind": None,
               "tint": None} for a in found for d in a.wing_walls]
    posts = [{"center": q.at, "size": a.post_m, "z1": q.top, "color": look.post_fill, "u": a.u}
             for a in found for q in a.posts]
    corner = porch_roofs.corner_posts(sheet, pen.cfg)
    posts += [{"center": q.at, "size": look.wing_wall_m, "z1": q.top, "color": wall_fill,
               "u": (1.0, 0.0)} for q in corner]
    corner_members = [porch_roofs.Member(porch_roofs.Part.POST, q.at, q.at, 0.0, q.top,
                                        look.wing_wall_m, look.wing_wall_m) for q in corner]
    return {"awnings": [{"origin": a.origin, "x_axis": a.x_axis, "sweep": a.sweep[0],
                         "length": a.sweep[1], "profile": a.profile,
                         "material": roof_part["material"], "color": roof_part.get("color")}
                        for a in found if a.profile and not a.slab],
            "awning_faces": [f for a in found for f in a.planes],
            "awning_gables": [a.gable for a in found if a.gable],
            "decks": decks,
            "posts": posts,
            "columns": [_member(m, "column", pen)
                        for m in (*[m for a in found for m in a.columns], *corner_members)],
            "rails": [_member(m, "rail", pen) for a in found for m in a.rails]}


def _member(m: porch_roofs.Member, group: str, pen: Pen) -> dict:
    """Кусок колонны или ограждения для 3D: точки плана и высоты, стороны сечения, заливка."""
    return {"group": group, "part": m.part, "a": m.a, "b": m.b, "za": m.za, "zb": m.zb,
            "ta": m.ta, "tb": m.tb, "color": porch_fill(m.part, pen)}


def _look(sheet: FacadeSheet, look: House3d) -> House3d:
    """Выступы дома: под скатной кровлей карниз — полоса на стене под свесом, а не коробка: у
    кровли от края стены уклон вниз, и выступ на отметке карниза прошёл бы сквозь свес (хозяин
    07.11: «карниз выпирает за крышу», gf#320)."""
    if not roof.builds(sheet):
        return look
    return look.model_copy(update={"relief_cls": {
        cls: depth for cls, depth in look.relief_cls.items() if cls != ElementClass.CORNICE}})


def _roof(sheet: FacadeSheet, pen: Pen, corners: list[Point], look: House3d) -> dict:
    """Скаты и стены над карнизом в объёме: многоугольники (x, y плана, высота) и цвета; скаты
    не строятся — пусто, просмотр кладёт плоскую крышу по контуру `flat`: он шире плана на вынос
    карниза, если карниз на доме есть, — плита закрывает его сверху, а не он торчит из-под неё.
    Цвет кровли — материала крыши, если он в палитре (нет — цвет крыши просмотра). `material` и
    `wall_material` — id материалов кровли и стены над карнизом: рисунком их выкладывает 3D
    (gf#353, `swatches` дома); материала нет в палитре — None. У дома из частей (gf#322) плиты
    частей — того же материала кровли. `thickness_m` — толщина кровли: низ плиты — грань ската или
    уровень карниза, верх — выше на неё по вертикали (gf#447)."""
    data = _roof_shape(sheet, pen, corners, look)
    data["thickness_m"] = pen.cfg.sheet.roof.thickness_m  # одна на лист, 3D и IFC (gf#447)
    # Объём кровли (gf#534): лобовые/торцевые доски, коньковая планка и их цвет — цвет отделки
    # дома, без неё — цвет рёбер листа; размеры сюда, в 3D своих чисел нет.
    data |= {"board_color": pen.colors.get(PaletteRole.TRIM, look.edges),
             "fascia_m": look.fascia_m, "fascia_depth_m": look.fascia_depth_m,
             "ridge_w_m": look.ridge_w_m, "ridge_h_m": look.ridge_h_m}
    return data | _skylights(sheet, pen.cfg)


def _skylights(sheet: FacadeSheet, cfg: Config) -> dict:
    """Мансардные окна (gf#456) в плоскости ската, на верху кровли: рамки и стёкла —
    четырёхугольники (x, y плана, высота), как грани ската; высоты уже подняты на толщину кровли,
    стекло — ещё на `lift_m` выше рамы, иначе они сливаются."""
    look, thick = cfg.sheet.skylight, cfg.sheet.roof.thickness_m
    found = skylights.find(sheet, look)
    return {"skylight_frames": [skylights.raised(s, thick + look.lift_m).outer for s in found],
            "skylights": [skylights.raised(s, thick + 2 * look.lift_m).inner for s in found]}


def _shared_segments(geom: shapely.Geometry) -> list[tuple[Point, Point]]:
    """Отрезки общей границы между частями дома (без вырожденных)."""
    if geom.is_empty:
        return []
    if isinstance(geom, shapely.LineString):
        coords = list(geom.coords)
        return [((a[0], a[1]), (b[0], b[1])) for a, b in zip(coords, coords[1:], strict=False)
                if math.hypot(b[0] - a[0], b[1] - a[1]) > EPS]
    if hasattr(geom, "geoms"):
        return [seg for part in geom.geoms for seg in _shared_segments(part)]
    return []


def _clip_shared_edges(poly: shapely.Polygon, expanded: shapely.Geometry,
                       hi_union: shapely.Geometry) -> shapely.Geometry:
    """Обрезать расширенную плиту по полуплоскостям общих рёбер с более высокими частями,
    чтобы свес низкого крыла не заезжал «языком» за угол на боковую стену высокого объёма."""
    span = 1e4
    for (ax, ay), (bx, by) in _shared_segments(poly.boundary.intersection(hi_union.boundary)):
        length = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / length, (by - ay) / length
        mx, my = (ax + bx) / 2, (ay + by) / 2
        probe = min(0.05, length / 4)
        nx, ny = (-uy, ux) if poly.contains(shapely.Point(mx - uy * probe, my + ux * probe)) else (
            uy, -ux)
        half = shapely.Polygon([
            (ax - ux * span, ay - uy * span),
            (bx + ux * span, by + uy * span),
            (bx + ux * span + nx * span, by + uy * span + ny * span),
            (ax - ux * span + nx * span, ay - uy * span + ny * span),
        ])
        expanded = expanded.intersection(half)
    return expanded


def _stepped_slabs(part_slabs: list[tuple[Polygon, float]],
                   out: float) -> list[tuple[Polygon, float]]:
    """Плиты ступенчатой плоской кровли: при наличии карниза расширяются на `out`, не залезая
    внутрь стен более высоких частей дома и не выходя за линию их примыкания."""
    if out <= EPS:
        return part_slabs
    polys = [(shapely.Polygon(shape), h) for shape, h in part_slabs]
    grown: list[tuple[Polygon, float]] = []
    for poly, h in polys:
        expanded: shapely.Geometry = poly.buffer(out, join_style="mitre")
        higher = [p for p, hh in polys if hh > h + EPS]
        if higher:
            hi_union = shapely.unary_union(higher)
            expanded = _clip_shared_edges(poly, expanded, hi_union).difference(hi_union)
        ring = _largest_ring(expanded.simplify(EPS, preserve_topology=True))
        grown.append((ring or list(poly.exterior.coords)[:-1], h))
    return grown


def _step_cornices(part_slabs: list[tuple[Polygon, float]], cornices: list[Element],
                   pen: Pen, out: float, look: House3d) -> list[dict]:
    """3D-карнизы стен перепада высот (`step_walls`): повторяют ступенчатый профиль
    `look.cornice_steps` (как `house3d_relief.js`), чтобы карниз опоясывал весь верхний объём
    без гладких брусов и переломов на углах."""
    if not cornices or out <= EPS:
        return []
    h = sorted(e.h_m for e in cornices)[len(cornices) // 2]
    color = element_fill(cornices[0], pen)
    steps = look.cornice_steps or [(1.0, 0.0)]
    union = shapely.unary_union([shapely.Polygon(shape) for shape, _ in part_slabs])
    res: list[dict] = []
    for w in parts.step_wall_segments(part_slabs):
        dx, dy = w.b[0] - w.a[0], w.b[1] - w.a[1]
        length = math.hypot(dx, dy)
        if length <= EPS:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = w.normal
        # Если конец отрезка выходит на внешний угол дома — выдвигаем на вынос ступени `d`.
        a_out = not union.covers(shapely.Point(w.a[0] - ux * 0.05, w.a[1] - uy * 0.05))
        b_out = not union.covers(shapely.Point(w.b[0] + ux * 0.05, w.b[1] + uy * 0.05))
        for i, (reach, from_f) in enumerate(steps):
            to_f = steps[i + 1][1] if i + 1 < len(steps) else 1.0
            d = reach * out
            ax, ay = (w.a[0] - ux * d, w.a[1] - uy * d) if a_out else w.a
            bx, by = (w.b[0] + ux * d, w.b[1] + uy * d) if b_out else w.b
            footprint = [(ax, ay), (bx, by), (bx + nx * d, by + ny * d),
                         (ax + nx * d, ay + ny * d)]
            res.append({
                "footprint": footprint,
                "z0": w.z_high - h + from_f * h,
                "z1": w.z_high - h + to_f * h,
                "color": color,
            })
    return res


def _roof_shape(sheet: FacadeSheet, pen: Pen, corners: list[Point], look: House3d) -> dict:
    house = roof.roofs(sheet)
    material = pen.roof if pen.roof in pen.colors else None
    wall_material = PaletteRole.MAIN if PaletteRole.MAIN in pen.colors else None
    if house is None and parts.stepped(sheet):
        part_slabs = parts.slabs(sheet, corners)
        cornices = [e for f in sheet.facades for e in f.elements if e.cls is ElementClass.CORNICE]
        out = look.relief_cls.get(ElementClass.CORNICE, 0.0) if cornices else 0.0
        slabs = [{"shape": shape, "height_m": h}
                 for shape, h in _stepped_slabs(part_slabs, out)]
        return {"faces": [], "above": parts.step_walls(part_slabs),
                "step_cornices": _step_cornices(part_slabs, cornices, pen, out, look),
                "color": pen.colors.get(pen.roof or ""),
                "wall": pen.colors.get(PaletteRole.MAIN), "flat": None, "slabs": slabs,
                "material": material, "wall_material": wall_material}
    if house is None:
        cornice = any(e.cls is ElementClass.CORNICE for f in sheet.facades for e in f.elements)
        out = look.relief_cls.get(ElementClass.CORNICE, 0.0) if cornice else 0.0
        flat = shapely.Polygon(corners).buffer(out, join_style="mitre") if out else None
        return {"faces": [], "above": [], "color": pen.colors.get(pen.roof or ""),
                "wall": pen.colors.get(PaletteRole.MAIN), "windows": [],
                "material": material, "wall_material": wall_material,
                "flat": list(flat.exterior.coords)[:-1] if flat else corners}
    above, windows = _gable_parts(sheet, house, pen, look)
    above += [wall for joint in roof.joints(house) for wall in joint.walls]
    built = dormers.build(sheet, pen.cfg)  # слуховые окна (gf#457): вырез в кровле, куски дормера
    found = dormers.solids(built, look.window_out_m)
    above += found[dormers.Part.WALL]
    windows += found[dormers.Part.GLASS]
    raw_faces = roof.house_faces(house)
    above += roof.seam_walls(raw_faces, corners, above)
    return {"faces": dormers.cut(raw_faces, built) + found[dormers.Part.ROOF],
            "above": above, "flat": None,
            "color": pen.colors.get(pen.roof or ""), "wall": pen.colors.get(PaletteRole.MAIN),
            "material": material, "wall_material": wall_material,
            "windows": windows, "glass": pen.cfg.library.fill.glass}


def _gable_parts(sheet: FacadeSheet, house: roof.HouseRoof, pen: Pen,
                 look: House3d) -> tuple[list[list[roof.Point3]], list[list]]:
    """Стена над карнизом гранями и окна во фронтоне (gf#321, gf#453, в зоне листа) стен без
    слитого фронтона: у слитого (`_gable_walls`) они уже в текстуре стены."""
    zones, whole = roof.sheet_gables(sheet), _gable_walls(sheet)
    above, windows = [], []
    for k, f in enumerate(sheet.facades):
        if k in whole:
            continue
        left, u, _ = roof.axis(house.corners, k)
        for shape in roof.house_above(house, k):
            above.append([(left[0] + u[0] * x, left[1] + u[1] * x, y) for x, y in shape])
        zone = zones[k]
        if zone is not None:
            windows += _gable_windows(f, (left, u), zone, sheet.spec.eaves_m, look,
                                      pen.cfg.checks.slope_offset_m)
    return above, windows


def _gable_windows(f: SideFacade, axis: tuple[Point, Point], zone: Polygon, eaves: float,
                   look: House3d, offset: float) -> list[list]:
    """Окна во фронтоне (gf#321) в объёме: часть рамки выше карниза — текстура стены кончается на
    карнизе, а фронтон — гладкий многоугольник; чуть наружу от стены, чтобы не тонуть в ней."""
    left, u = axis
    out = (u[1] * look.window_out_m, -u[0] * look.window_out_m)  # наружная нормаль стены
    quads = []
    room = window_shape.gable_room(f.side.length_m, eaves, zone, offset)
    above = shapely.box(-roof.FAR, eaves, roof.FAR, roof.FAR)
    for e in f.elements:
        if roof.over_eaves(e, eaves):
            # контур по виду окна (gf#319), выше карниза — ниже он в текстуре стены
            part = shapely.Polygon(window_shape.outline(e, room)).intersection(above)
            if part.is_empty or part.geom_type != "Polygon":
                continue
            quads.append([(left[0] + u[0] * x + out[0], left[1] + u[1] * x + out[1], y)
                          for x, y in list(part.exterior.coords)[:-1]])
    return quads


def _convex(corners: list[Point], k: int) -> bool:
    """Выпуклый ли угол k контура: контур идёт по часовой (площадь отрицательна), и на выпуклом
    угле он поворачивает вправо. От этого зависит стык выступов соседних стен."""
    (px, py), (cx, cy), (nx, ny) = corners[k - 1], corners[k], corners[(k + 1) % len(corners)]
    return ((cx - px) * (ny - cy) - (cy - py) * (nx - cx)) * signed_area(corners) > 0


def _is_relief(item: MaterialZone | Element, look: House3d) -> bool:
    """Идёт ли зона (роль) или элемент (класс) выступом: один список на текстуру и на коробки."""
    if isinstance(item, MaterialZone):
        return item.role in look.relief_role
    return item.cls in look.relief_cls


def _flat(f: SideFacade, look: House3d) -> SideFacade:
    """Стена для текстуры — без того, что 3D ставит выступом: иначе оно рисуется дважды, плоско
    на стене и коробкой перед ней, и под углом видны оба со сдвигом (gf#277). На листе
    фасадов (render/svg.sheet_svg) выступающее остаётся."""
    return f.model_copy(update={
        "zones": [z for z in f.zones if not _is_relief(z, look)],
        "elements": [e for e in f.elements
                     if not _is_relief(e, look) and e.cls not in BUILT_TRIMS]})


def _concave_adj_eaves(sheet: FacadeSheet, corners: list[Point], k: int) -> float | None:
    """Отметка карниза соседней стены у вогнутого левого угла стены `k` (или None на выпуклом)."""
    if _convex(corners, (k + 1) % len(corners)):
        return None
    adj = sheet.facades[(k + 1) % len(sheet.facades)]
    return adj.runs[-1].eaves_m if adj.runs else sheet.spec.eaves_m


def _relief(f: SideFacade, pen: Pen, look: House3d,
            concave_adj_eaves: float | None = None) -> list[dict]:
    """Выступы стены — зоны ролей `relief_role` (цоколь) и элементы классов `relief_cls`
    (карниз, подоконник, козырёк, крыльцо): рамка в метрах фасада, глубина, цвет листа, класс
    и вид — форму по ним строит просмотр."""
    return ([_zone_relief(z, pen, look) for z in f.zones if _is_relief(z, look)]
            + [_element_relief(e, pen, look, foot_of(e, f.elements), concave_adj_eaves)
               for e in f.elements if _is_relief(e, look)])


def _frame(shape: list[Point], depth: float, color: str, material: str | None) -> dict:
    """material — материал палитры, залитый рисунком на листе, или None (красим цветом)."""
    xs, ys = [x for x, _ in shape], [y for _, y in shape]
    return {"x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys), "depth": depth,
            "color": color, "material": material}


def _zone_relief(z: MaterialZone, pen: Pen, look: House3d) -> dict:
    return _frame(z.shape, look.relief_role[z.role], pen.colors[z.material], z.material) | {
        "role": z.role, "cls": None, "shape": None, "steps": None, "foot": None}


def _element_relief(e: Element, pen: Pen, look: House3d, foot: float,
                    concave_adj_eaves: float | None = None) -> dict:
    """Форма — козырька и подоконника по виду дома (`HouseSpec.trim`, запись derive.toml: форму
    строит просмотр по её имени), число ступеней — у крыльца."""
    shape = [(e.x_m, e.y_m), (e.x_m + e.w_m, e.y_m + e.h_m)]
    trim = TRIM_OF.get(e.cls)
    form = pen.cfg.derive.find(trim, pen.trim.kind(trim)) if trim is not None else None
    flush_left = (
        e.cls is ElementClass.CORNICE
        and concave_adj_eaves is not None
        and e.x_m <= 0.01
        and abs((e.y_m + e.h_m) - concave_adj_eaves) > EPS
    )
    record = _frame(shape, look.relief_cls[e.cls], element_fill(e, pen),
                    element_material(e, pen)) | {
        "role": None, "cls": e.cls, "id": e.id, "shape": form.shape if form else None,
        "steps": _steps(e, look), "foot": foot, "flush_left": flush_left}
    return record | {"profile": shapes.profile(record, look)}


def porch_steps(height_m: float, look: House3d) -> int:
    """Ступеней у крыльца: высота / высота ступени вверх, не меньше одной. Допуск EPS: 0,51 м при
    ступени 0,17 м — ровно три, а не четыре из-за двоичной дроби."""
    return max(1, math.ceil(height_m / look.riser_m - EPS))


def _steps(e: Element, look: House3d) -> int | None:
    return porch_steps(e.h_m, look) if e.cls is ElementClass.PORCH else None
