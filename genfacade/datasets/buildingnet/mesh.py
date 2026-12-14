"""OBJ модели BuildingNet v1 и метки её компонентов.

В OBJ каждый объект `o <номер>` — компонент (окно целиком, кусок стены), его метка — в
`component_labels/<модель>_label.json` архива меток: номер компонента → номер метки. Y — вверх.
"""

import json
import zipfile
from pathlib import Path
from typing import NamedTuple

import numpy

from genfacade.obj import Label, parse

LABELS = list(Label)


class Component(NamedTuple):
    """Часть модели: метка, вершины (n × 3) и грани — тройки номеров этих вершин."""

    label: Label
    vertices: numpy.ndarray
    faces: numpy.ndarray


def labels(archive: Path, model: str) -> dict[str, Label]:
    """Номер компонента → метка."""
    with zipfile.ZipFile(archive) as z:
        raw = json.loads(z.read(f"component_labels/{model}_label.json"))
    return {k: LABELS[int(v)] for k, v in raw.items()}


def read(path: Path, marks: dict[str, Label]) -> list[Component]:
    """Компоненты OBJ; многоугольные грани режутся веером на треугольники."""
    vertices, groups = parse(path)
    return [_component(vertices, name, tris, marks) for name, tris in groups.items() if len(tris)]


def _component(points: numpy.ndarray, name: str | None, tris: numpy.ndarray,
               marks: dict[str, Label]) -> Component:
    used, faces = numpy.unique(tris, return_inverse=True)
    label = marks.get(name) if name is not None else None
    return Component(label or Label.UNDETERMINED, points[used], faces.reshape(-1, 3))
