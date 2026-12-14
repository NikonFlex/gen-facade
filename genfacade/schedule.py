"""Ведомости фасадов (gf#528): проёмы по ГОСТ 21.501 форма 9, отделка и коэффициент остекления.

Всё считается по векторному листу (`FacadeSheet`) и его же координатам: проёмы — метрами
элементов, зоны отделки — полигонами `SideFacade.zones` плюс фронтон (`roof.sheet_gables`),
кровля — площадью 3D-граней (`roof.house_faces`), стороны света — по наружной нормали стены.
Модуль ничего не пишет: `FacadeSchedule` отдают смотрелка (JSON) и CSV.
"""

import csv
import math
from collections import defaultdict
from io import StringIO
from typing import NamedTuple

import shapely
from pydantic import Field

from genfacade import roof
from genfacade.config import Config
from genfacade.schema import (
    DEFAULT_DOOR,
    DOOR_CLASSES,
    EPS,
    OPENINGS,
    Element,
    ElementClass,
    FacadeSheet,
    FinishRole,
    Material,
    Model,
    PaletteRole,
    Polygon,
    SideFacade,
    VariantKind,
    WorldSide,
    ZoneRole,
)
from genfacade.unfold import plan_corners

# Марка проёма — по классу, номер внутри класса (ОК1, ОК2, Д1, В1): порядок задаёт ведомость.
OPENING_MARKS = ((ElementClass.WINDOW, "ОК"), (ElementClass.DOOR, "Д"),
                 (ElementClass.GARAGE_DOOR, "В"))
# Роль ведомости отделки у зоны стены: пояс — вторая отделка, своей роли у него нет.
FINISH_ROLE = {ZoneRole.MAIN: FinishRole.MAIN, ZoneRole.ACCENT: FinishRole.ACCENT,
               ZoneRole.BAND: FinishRole.ACCENT, ZoneRole.PLINTH: FinishRole.PLINTH}
ROLE_ORDER = {role: i for i, role in enumerate(FinishRole)}  # порядок строк — как в перечислении
ROOF_LABEL = "Кровля"  # у ролей зон подпись в конфиге, у кровли своей зоны нет
CSV_DELIMITER = ";"  # Excel с русской локалью: запятая занята десятичным разделителем
BOM = "\ufeff"  # Excel без BOM читает UTF-8 как cp1251


class OpeningRow(Model):
    """Строка ведомости проёмов: типоразмер, его марка и площадь."""

    mark: str
    cls: ElementClass
    width_mm: int = Field(gt=0)
    height_mm: int = Field(gt=0)
    variant: str
    area_m2: float = Field(ge=0)
    count: int = Field(ge=1)
    total_area_m2: float = Field(ge=0)


class FinishRow(Model):
    """Строка ведомости отделки: роль, материал и цвет с площадью."""

    role: FinishRole
    label: str
    kind: str
    color: str = Field(pattern=r"^#[0-9a-f]{6}$")
    area_m2: float = Field(ge=0)


class SideWwr(Model):
    """Остекление стороны света: стены, стекло и их отношение."""

    direction: WorldSide
    wall_area_m2: float = Field(ge=0)
    glass_area_m2: float = Field(ge=0)
    wwr: float = Field(ge=0, le=1)


class FacadeSchedule(Model):
    """Ведомости прогона: проёмы, отделка, WWR по сторонам света и итог по дому."""

    openings: list[OpeningRow]
    finishes: list[FinishRow]
    wwr_by_side: list[SideWwr]
    total_wall_area_m2: float = Field(ge=0)
    total_glass_area_m2: float = Field(ge=0)
    total_wwr: float = Field(ge=0, le=1)


class _Palette(NamedTuple):
    """Чем подписать строку отделки: виды и цвета материалов палитры, подписи ролей зон."""

    colors: dict[str, str]
    kinds: dict[str, str]
    roles: dict[ZoneRole, str]


def build_schedule(sheet: FacadeSheet, cfg: Config) -> FacadeSchedule:
    """Ведомости листа: проёмы, отделка, WWR по сторонам света и итог по дому."""
    gables = roof.sheet_gables(sheet)
    wall, glass = _side_areas(sheet, gables)
    total_wall, total_glass = sum(wall.values()), sum(glass.values())
    return FacadeSchedule(
        openings=_opening_rows(sheet),
        finishes=_finish_rows(sheet, gables, cfg),
        wwr_by_side=[SideWwr(direction=side, wall_area_m2=_round(wall[side]),
                             glass_area_m2=_round(glass[side]), wwr=_ratio(glass[side], wall[side]))
                     for side in WorldSide],
        total_wall_area_m2=_round(total_wall),
        total_glass_area_m2=_round(total_glass),
        total_wwr=_ratio(total_glass, total_wall),
    )


def schedule_csv(schedule: FacadeSchedule) -> str:
    """Ведомости строкой CSV для Excel: три раздела, UTF-8 с BOM, числа — с запятой."""
    out = StringIO()
    out.write(BOM)
    writer = csv.writer(out, delimiter=CSV_DELIMITER)
    _csv_openings(writer, schedule.openings)
    writer.writerow([])
    _csv_finishes(writer, schedule.finishes)
    writer.writerow([])
    _csv_wwr(writer, schedule)
    return out.getvalue()


# ——— проёмы ———

def _opening_rows(sheet: FacadeSheet) -> list[OpeningRow]:
    """Марки типоразмеров: окна — ОК, двери — Д, ворота — В; крупные — первыми, как в ГОСТ."""
    groups = _opening_groups(sheet)
    rows: list[OpeningRow] = []
    for cls, prefix in OPENING_MARKS:
        found = sorted(((key, n) for key, n in groups.items() if key[0] is cls), key=_by_size)
        rows += [_opening_row(prefix, i, key, n) for i, (key, n) in enumerate(found, 1)]
    return rows


def _opening_groups(sheet: FacadeSheet) -> dict[tuple[ElementClass, int, int, str], int]:
    """Сколько проёмов каждого типоразмера: класс, размеры в мм и вид с переплётом."""
    groups: dict[tuple[ElementClass, int, int, str], int] = defaultdict(int)
    for f in sheet.facades:
        for e in f.elements:
            if e.cls in OPENINGS:
                groups[e.cls, round(e.w_m * 1000), round(e.h_m * 1000), _variant_key(e)] += 1
    return groups


def _by_size(item: tuple[tuple[ElementClass, int, int, str], int]) -> tuple:
    """Порядок марок: по убыванию площади и числа, дальше — размер и вид."""
    (_, width, height, variant), count = item
    return (-width * height * count, -count, width, height, variant)


def _opening_row(prefix: str, number: int, key: tuple[ElementClass, int, int, str],
                 count: int) -> OpeningRow:
    cls, width, height, variant = key
    area = width * height / 1e6
    return OpeningRow(mark=f"{prefix}{number}", cls=cls, width_mm=width, height_mm=height,
                      variant=variant, area_m2=_round(area), count=count,
                      total_area_m2=_round(area * count))


def _variant_key(e: Element) -> str:
    """Вид и переплёт проёма строкой: `regular 2×2`, `glazed`, `plain`."""
    if e.variant is None:
        return DEFAULT_DOOR if e.cls in DOOR_CLASSES else VariantKind.REGULAR.value
    parts = [e.variant.kind.value]
    if e.variant.muntin is not None:
        parts.append(e.variant.muntin.value)
    if e.variant.cols > 1 or e.variant.rows > 1:
        parts.append(f"{e.variant.cols}×{e.variant.rows}")
    return " ".join(parts)


# ——— отделка ———

def _finish_rows(sheet: FacadeSheet, gables: list[Polygon | None],
                 cfg: Config) -> list[FinishRow]:
    """Строки отделки по (роль, материал) и кровля: одной строкой на материал зоны."""
    areas: dict[tuple[FinishRole, str], float] = defaultdict(float)
    for f, above in zip(sheet.facades, gables, strict=True):
        _add_wall_finishes(f, above, areas)
    palette = _Palette(
        colors={m.id: _material_color(m, cfg) for m in sheet.spec.materials},
        kinds={m.id: m.kind for m in sheet.spec.materials},
        roles=cfg.drawing.labels.role)
    keys = sorted((key for key in areas if areas[key] > EPS),
                  key=lambda key: (ROLE_ORDER[key[0]], -areas[key], key[1]))
    return [_finish_row(key, areas[key], palette) for key in keys] + [_roof_row(sheet, cfg)]


def _add_wall_finishes(f: SideFacade, above: Polygon | None,
                       areas: dict[tuple[FinishRole, str], float]) -> None:
    """Площади стены: проёмы — вырез, акцент лежит поверх основной, фронтон — основная."""
    openings = _opening_geometry(f)
    groups = _wall_groups(f)
    accents = shapely.union_all([shape for (role, _), shape in groups.items()
                                 if role is FinishRole.ACCENT])
    for (role, material), shape in groups.items():
        cut = shape.difference(accents) if role is FinishRole.MAIN else shape
        areas[role, material] += cut.difference(openings).area
    if above is not None:
        areas[FinishRole.MAIN, _main_material(groups)] += (
            shapely.Polygon(above).difference(openings).area)


def _wall_groups(f: SideFacade) -> dict[tuple[FinishRole, str], shapely.Geometry]:
    """Зоны стены союзом по (роль, материал): две зоны одного материала — один кусок."""
    groups: dict[tuple[FinishRole, str], shapely.Geometry] = {}
    for zone in f.zones:
        key = (FINISH_ROLE[zone.role], zone.material)
        shape = shapely.Polygon(zone.shape)
        groups[key] = shape if key not in groups else groups[key].union(shape)
    return groups


def _main_material(groups: dict[tuple[FinishRole, str], shapely.Geometry]) -> str:
    """Материал фронтона — основной отделки стены: у самого большого её куска."""
    main = [(shape.area, material) for (role, material), shape in groups.items()
            if role is FinishRole.MAIN]
    return max(main, default=(0.0, PaletteRole.MAIN.value))[1]


def _finish_row(key: tuple[FinishRole, str], area: float, palette: _Palette) -> FinishRow:
    role, material = key
    return FinishRow(role=role, label=_role_label(role, palette), kind=palette.kinds[material],
                     color=palette.colors[material], area_m2=_round(area))


def _role_label(role: FinishRole, palette: _Palette) -> str:
    """Подпись роли: у зон — из конфига смотрелки, у кровли своей зоны нет."""
    return ROOF_LABEL if role is FinishRole.ROOF else palette.roles[ZoneRole(role.value)]


def _roof_row(sheet: FacadeSheet, cfg: Config) -> FinishRow:
    """Кровля дома: материал палитры крыши, площадь — грани крыши; материала нет — заливка."""
    material = next((m for m in sheet.spec.materials if m.id == sheet.spec.roof.material), None)
    if material is None:
        return FinishRow(role=FinishRole.ROOF, label=ROOF_LABEL, kind="",
                         color=cfg.library.fill.other, area_m2=_round(_roof_area(sheet)))
    return FinishRow(role=FinishRole.ROOF, label=ROOF_LABEL, kind=material.kind,
                     color=_material_color(material, cfg), area_m2=_round(_roof_area(sheet)))


def _material_color(material: Material, cfg: Config) -> str:
    """Цвет материала: свой или вида из библиотеки (как render.svg.palette_colors)."""
    return material.color if material.color is not None else cfg.library.kinds[material.kind]


def _opening_geometry(f: SideFacade) -> shapely.Geometry:
    """Проёмы стены прямоугольниками в метрах вида — то, что вычитается из отделки."""
    boxes = [shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
             for e in f.elements if e.cls in OPENINGS]
    return shapely.union_all(boxes)


def _roof_area(sheet: FacadeSheet) -> float:
    """Площадь кровли: настоящие 3D-грани крыши; у плоской — пятно застройки в плане."""
    house = roof.roofs(sheet)
    if house is None:
        return shapely.Polygon(plan_corners([f.side for f in sheet.facades])).area
    return sum(_face_area(face) for face in roof.house_faces(house))


def _face_area(face: list[tuple[float, float, float]]) -> float:
    """Площадь плоской грани в объёме — модуль вектора площади (метод Ньюэлла): не зависит от
    формы многоугольника, в отличие от веера треугольников."""
    pairs = list(zip(face, face[1:] + face[:1], strict=True))
    vx = sum(y0 * z1 - z0 * y1 for (_, y0, z0), (_, y1, z1) in pairs)
    vy = sum(z0 * x1 - x0 * z1 for (x0, _, z0), (x1, _, z1) in pairs)
    vz = sum(x0 * y1 - y0 * x1 for (x0, y0, _), (x1, y1, _) in pairs)
    return math.sqrt(vx * vx + vy * vy + vz * vz) / 2


# ——— WWR ———

def _side_areas(sheet: FacadeSheet, gables: list[Polygon | None]
                ) -> tuple[dict[WorldSide, float], dict[WorldSide, float]]:
    """Площадь стен и стекла по сторонам света: у стены — её наружная нормаль."""
    wall = dict.fromkeys(WorldSide, 0.0)
    glass = dict.fromkeys(WorldSide, 0.0)
    for f, above in zip(sheet.facades, gables, strict=True):
        side = WorldSide.of(f.side.orientation)
        wall[side] += _wall_geometry(f, sheet.spec.eaves_m, above).area
        glass[side] += sum(e.w_m * e.h_m for e in f.elements if e.cls is ElementClass.WINDOW)
    return wall, glass


def _wall_geometry(f: SideFacade, eaves: float, above: Polygon | None) -> shapely.Geometry:
    """Стена целиком: силуэт листа (нет — прямоугольник до карниза) и фронтон над ним."""
    base = (shapely.Polygon(f.silhouette) if f.silhouette
            else shapely.box(0.0, 0.0, f.side.length_m, eaves))
    return base if above is None else base.union(shapely.Polygon(above))


def _ratio(glass: float, wall: float) -> float:
    """Доля остекления: стекло к площади стен; стены нет — нуль, а не деление на нуль."""
    return 0.0 if wall <= EPS else round(min(1.0, glass / wall), 4)


def _round(value: float) -> float:
    """Площадь до мм²: метры из полигонов приходят с шумом последних знаков."""
    return round(value, 3)


# ——— CSV ———

def _csv_openings(writer, rows: list[OpeningRow]) -> None:
    writer.writerow(["Ведомость проёмов"])
    writer.writerow(["Марка", "Ширина, мм", "Высота, мм", "Вид и переплёт",
                     "Площадь 1 шт., м²", "Количество, шт.", "Площадь, м²"])
    for row in rows:
        writer.writerow([row.mark, row.width_mm, row.height_mm, row.variant,
                         _num(row.area_m2), row.count, _num(row.total_area_m2)])


def _csv_finishes(writer, rows: list[FinishRow]) -> None:
    writer.writerow(["Ведомость отделки фасадов"])
    writer.writerow(["Роль", "Наименование", "Вид материала", "Цвет", "Площадь, м²"])
    for row in rows:
        writer.writerow([row.role.value, row.label, row.kind, row.color, _num(row.area_m2)])


def _csv_wwr(writer, schedule: FacadeSchedule) -> None:
    writer.writerow(["Коэффициент остекления (WWR)"])
    writer.writerow(["Сторона", "Площадь стен, м²", "Площадь остекления, м²", "WWR, %"])
    for row in schedule.wwr_by_side:
        writer.writerow([row.direction.value, _num(row.wall_area_m2), _num(row.glass_area_m2),
                         _percent(row.wwr)])
    writer.writerow(["Итого", _num(schedule.total_wall_area_m2),
                     _num(schedule.total_glass_area_m2), _percent(schedule.total_wwr)])


def _num(value: float) -> str:
    """Число м² для Excel с русской локалью: десятичная запятая."""
    return f"{value:.2f}".replace(".", ",")


def _percent(value: float) -> str:
    """Доля в процентах с одной десятой — так WWR читают в ведомости."""
    return f"{value * 100:.1f}".replace(".", ",")
