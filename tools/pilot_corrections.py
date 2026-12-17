"""Поправки к конкретным разметкам gf#679, только для отдельных копий."""

import hashlib
import tomllib
from pathlib import Path

import shapely

from genfacade.config import Config
from genfacade.datasets import manual
from genfacade.schema import ElementClass, Sample, Split, VariantKind

RECIPES = tomllib.loads(Path(__file__).with_suffix(".toml").read_text())


def _aside(marks, recipe):
    removed = []
    for k, i in recipe.get("uncertain", []):
        side = marks.sides[k]
        obj = side.elements.pop(i)
        if not obj.variant or obj.variant.kind is not VariantKind.OVAL:
            raise ValueError(f"{marks.id}: ожидалась овальная деталь")
        removed.append(dict(page=side.page, side=k, index=i, box=obj.box,
                            reason="Круглая деталь, возможна вентиляционная решётка"))
    for k, i in recipe.get("terrace", []):
        side = marks.sides[k]
        zone = side.zones.pop(i)
        if zone.box[2] > side.wall[0] and zone.box[0] < side.wall[1]:
            raise ValueError(f"{marks.id}: зона заходит на стену")
        removed.append(dict(page=side.page, side=k, index=i, box=zone.box,
                            material=zone.material, reason="Обшивка террасы вне стены"))
    for k, i in recipe.get("gable_trim", []):
        side = marks.sides[k]
        zone = side.zones.pop(i)
        if zone.box[3] > side.floor - sum(marks.floor_heights) * marks.scale(side):
            raise ValueError(f"{marks.id}: отделка затрагивает стену")
        removed.append(dict(page=side.page, side=k, index=i, box=zone.box,
                            material=zone.material, reason="Полоса над карнизом"))
    return removed


def _vertical(marks, recipe):
    """Пересчитать высоты вокруг линии чистого пола. X и масштаб плана прежние."""
    marks.plinth = recipe["plinth_m"]
    marks.floor_heights = [recipe["floor_height_m"]]
    for k, side in enumerate(marks.sides):
        factor = marks.scale(side) / recipe["vertical_px_per_m"]
        for obj in side.elements:
            x, t, right, b = obj.box
            obj.box = (x, side.floor + (t - side.floor) * factor,
                       right, side.floor + (b - side.floor) * factor)
        for porch in marks.porch_roofs:
            if porch.side == k:
                porch.y = tuple(side.floor + (y - side.floor) * factor for y in porch.y)


def _trim(marks, recipe):
    for k, i in recipe.get("floor_edges", []):
        side = marks.sides[k]
        zone = side.zones[i]
        zone.box = (*zone.box[:3], side.floor)
    for k, i in recipe.get("eaves_edges", []):
        side = marks.sides[k]
        x, _, right, b = side.zones[i].box
        side.zones[i].box = (x, side.floor - sum(marks.floor_heights) * marks.scale(side), right, b)
    for k, i, index in recipe.get("door_edges", []):
        side = marks.sides[k]
        door = side.elements[index]
        if door.cls is not ElementClass.DOOR:
            raise ValueError(f"{marks.id}: ожидалась дверь")
        x, _, right, b = side.zones[i].box
        side.zones[i].box = (x, door.box[1], right, b)


def _lower(marks, recipe):
    for adjustment in recipe.get("lower", []):
        side = marks.sides[adjustment["side"]]
        dy = adjustment["mm"] * marks.scale(side) / 1000
        for index in adjustment["windows"]:
            obj = side.elements[index]
            if obj.cls is not ElementClass.WINDOW:
                raise ValueError(f"{marks.id}: ожидалось окно")
            x, t, right, b = obj.box
            obj.box = (x, t + dy, right, b + dy)


def _edges(marks, recipe):
    if "heights" in recipe:
        marks.floor_heights = recipe["heights"]
    for k, i in recipe.get("ceil", []):
        side = marks.sides[k]
        x, _, right, b = side.elements[i].box
        top = side.floor - sum(marks.floor_heights) * marks.scale(side)
        side.elements[i].box = (x, top, right, b)
    for k, i in recipe.get("transom", []):
        side = marks.sides[k]
        x, t, right, _ = side.elements[i].box
        side.elements[i].box = (x, t, right, t + 0.30 * marks.scale(side))
    for k, i, window in recipe.get("canopy", []):
        side = marks.sides[k]
        side.elements[i].box = (*side.elements[i].box[:3], side.elements[window].box[1])


def _sheet_edges(marks, sheet, recipe):
    for k, i in recipe.get("corner", []):
        side = marks.sides[k]
        x, t, right, b = side.elements[i].box
        limit = side.wall[0] + sheet.facades[k].side.length_m * marks.scale(side)
        side.elements[i].box = (max(x, side.wall[0]), t, min(right, limit), min(b, side.floor))
    # Боковые вставки уже на листе. Границу у косяка исправляем без новых разрывов плана.
    for k, i, door in recipe.get("sidelights", []):
        side = marks.sides[k]
        x, t, _, b = side.elements[i].box
        side.elements[i].box = (x, t, side.elements[door].box[0], b)
        elements = {e.id: e for e in sheet.facades[k].elements}
        glass = elements[f"e{i}"]
        glass.w_m = elements[f"e{door}"].x_m - glass.x_m
    for k in recipe.get("join", []):
        zones = sheet.facades[k].zones
        a, b = zones[-2:]
        shape = shapely.union(shapely.Polygon(a.shape), shapely.Polygon(b.shape))
        if a.role != b.role or a.material != b.material or not isinstance(shape, shapely.Polygon):
            raise ValueError(f"{marks.id}: ожидались смежные зоны одного материала")
        a.shape = list(shape.simplify(1e-8).exterior.coords)[:-1]
        zones.pop()


def build(sample: Sample, path: Path, cfg: Config):
    """Не переносить адресные правки на другую редакцию разметки или в тест."""
    recipe = RECIPES[sample.id]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if sample.split is Split.TEST or digest != recipe["sha256"]:
        raise ValueError(f"{sample.id}: тест или другая редакция разметки")
    marks = manual.read(path)
    removed = _aside(marks, recipe)
    if "roof_down" in recipe:
        marks.roof_down = recipe["roof_down"]
    if "vertical_px_per_m" in recipe:
        _vertical(marks, recipe)
    _edges(marks, recipe)
    _trim(marks, recipe)
    _lower(marks, recipe)
    rebuilt, _ = manual.house(marks, cfg.data.manual)
    _sheet_edges(marks, rebuilt.sheet, recipe)
    if rebuilt.id != sample.id or rebuilt.plan != sample.plan or (rebuilt.sheet == sample.sheet
            and not (removed or recipe.get("ceil") or recipe.get("corner"))):
        raise ValueError(f"{sample.id}: изменился план или нет правки листа")
    return marks, sample.model_copy(update={"sheet": rebuilt.sheet}), removed
