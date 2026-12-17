"""Поправки к шести конкретным разметкам gf#679, только для отдельных копий."""

import hashlib
import tomllib
from pathlib import Path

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
    _trim(marks, recipe)
    _lower(marks, recipe)
    rebuilt, _ = manual.house(marks, cfg.data.manual)
    if rebuilt.id != sample.id or rebuilt.plan != sample.plan or rebuilt.sheet == sample.sheet:
        raise ValueError(f"{sample.id}: изменился план или нет правки листа")
    return marks, sample.model_copy(update={"sheet": rebuilt.sheet}), removed
