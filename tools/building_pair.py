"""Перенос внешнего дома Blender в GenFacade и парная проверка фасадов gf#724."""
import json
import sys
from pathlib import Path

from facadebench.cli import compare
from genfacade import config, unfold
from genfacade.metrics import realtest
from genfacade.models import stub
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    MaterialZone,
    Mode,
    Opening,
    OpeningKind,
    PaletteRole,
    Roof,
    RoofKind,
    Side,
    SideFacade,
    ZoneRole,
)
from genfacade.train import tokens
from tools.dev_measure import task

NORMALS = ((0, -1), (-1, 0), (0, 1), (1, 0))
MODE = Mode.WITH_OPENINGS


def horizontal(points, normal):
    nx, ny = normal
    return [x * -ny + y * nx for x, y, _ in points]


def project(panel, normal, origin, height):
    xs = horizontal(panel["points"], normal)
    zs = [z for _, _, z in panel["points"]]
    return Element(id=panel["kind"], cls=ElementClass(panel["kind"]),
                   x_m=round(min(xs) - origin, 3), y_m=round(min(zs), 3),
                   w_m=round(max(xs) - min(xs), 3), h_m=round(max(zs) - min(zs), 3),
                   floor=1 + int((min(zs) + max(zs)) / (2 * height)))


def wall(data, index, spec):
    normal = NORMALS[index]
    xs = horizontal(data["walls"], normal)
    length = max(xs) - min(xs)
    elements, openings = [], []
    for panel in data["panels"]:
        if tuple(round(t) for t in panel["normal"][:2]) == normal:
            box = project(panel, normal, min(xs), spec.floor_heights_m[0])
            elements.append(box)
            if box.floor == 1:
                kind = {ElementClass.DOOR: OpeningKind.ENTRANCE,
                        ElementClass.WINDOW: OpeningKind.WINDOW}[box.cls]
                openings.append(Opening(kind=kind, x_m=box.x_m, width_m=box.w_m))
    elements.sort(key=lambda e: (e.floor, e.x_m))
    for k, element in enumerate(elements):
        element.id = f"mesh-{k}"
    side = Side(index=index, orientation=normal, length_m=length,
                has_entrance=any(o.kind is OpeningKind.ENTRANCE for o in openings),
                openings=sorted(openings, key=lambda o: o.x_m))
    zone = MaterialZone.rect(ZoneRole.MAIN, PaletteRole.MAIN, (0, 0, length, spec.eaves_m))
    return SideFacade(side=side, elements=elements, zones=[zone])


def extract(data, cfg):
    top = max(z for _, _, z in data["walls"])
    floors = data["levels"]
    roof = Roof(kind=RoofKind(data["roof"]), pitch_deg=round(data["pitch"], 1),
                material=PaletteRole.ROOF)
    base = stub.spec_model("", cfg.models.spec)
    spec = HouseSpec.model_validate(base.model_dump() | dict(
        floors=floors, floor_heights_m=[top / floors] * floors, plinth_m=0,
        eaves_m=top, roof=roof))
    walls = [wall(data, i, spec) for i in range(len(NORMALS))]
    if sum(len(w.elements) for w in walls) != len(data["panels"]):
        raise ValueError("потерян проём при проекции")
    return unfold.unfold(FacadeSheet(spec=spec, facades=walls))


def main(mesh, checkpoint, out):
    cfg = config.load()
    settings = next(iter(realtest._layouts(cfg, {"paired": checkpoint}).values()))
    for folder in ("tasks", "blender", "plan"):
        (out / folder).mkdir(parents=True, exist_ok=False)
    given = {}
    for path in sorted(mesh.glob("*.json")):
        house = extract(json.loads(path.read_bytes()), cfg)
        plan = tokens.bare(tokens.given_sides(house, MODE))
        given[path.stem] = plan
        for folder, obj in (("tasks", task(plan, MODE)), ("blender", house), ("plan", plan)):
            (out / folder / path.name).write_text(obj.model_dump_json())
    realtest.answers(given, MODE, settings, out / "gpt")
    report = compare([out / "blender", out / "gpt"], out / "tasks", profile="0.2.1")
    (out / "comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    for name, result in report["methods"].items():
        print(name, result["counts"])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
