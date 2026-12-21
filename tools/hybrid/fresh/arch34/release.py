"""Свод на номинальных прямоугольниках студии и выпуск архива 3.4."""

import json
from functools import cache
from pathlib import Path
from sys import argv
from types import SimpleNamespace

from defusedxml import ElementTree

from genfacade import config, guidelines
from genfacade.schema import ElementClass, GuidelineCheck, HouseSpec, Region
from tools.hybrid.fresh.corpus33 import release, shoot


@cache
def rules():
    skip = {GuidelineCheck.NONE, GuidelineCheck.CANOPY_OVER_ENTRANCE, GuidelineCheck.LIGHT_RATIO,
            GuidelineCheck.SILL_UNDER_WINDOW, GuidelineCheck.HEAD_TO_EAVES}
    return [g for g in config.load().guidelines.guideline
            if {Region.ALL, Region.RU_IZHS}.intersection(g.applies) and g.check not in skip]


def nominal(o, c):
    kind = ElementClass.WINDOW if o["kind"] == "window" else ElementClass.DOOR
    return SimpleNamespace(cls=kind, x_m=o["u"] - o["width"] / 2, w_m=o["width"],
                           y_m=o["b"] + c["base"], h_m=o["t"] - o["b"],
                           floor=int(o["b"] / c["level"]) + 1)


def diagnose(h):
    """Только поля, читаемые 14 функциями, как в ревизии D. Случаи с cut исключены."""
    c = h["c"]
    spec = HouseSpec.model_construct(floors=c["floors"], plinth_m=c["base"],
                                    floor_heights_m=[c["level"]] * c["floors"])
    walls = [SimpleNamespace(elements=[nominal(o, c) for o in w["openings"]],
                             side=SimpleNamespace(length_m=w["length"])) for w in h["walls"]]
    sheet = SimpleNamespace(spec=spec, facades=walls)
    result = {}
    for g in rules():
        cases = guidelines.CHECKS[g.check](g.params, sheet, None)
        result[g.id] = [sum(cases), len(cases)]
    return result


def inspect(site, card):
    release.descriptions(site, card)
    base = site / "houses" / card["id"]
    scene = release.read(base / "observed.json")
    plan = release.read(base / "plan.json")
    if plan["zones"] != scene["geometry"]["c"]["rooms"]:
        raise ValueError("Разошлись зоны комнат")
    for name in ["sheet", "roof", *[f"floor{i+1}" for i in range(card["floors"])]]:
        path = base / f"{name}.svg"
        if not ElementTree.parse(path).getroot().tag.endswith("svg"):
            raise ValueError(path)
    return diagnose(scene["geometry"])


def export(site):
    cards = release.read(site / "projects.json")
    shoot.check_rows(cards)
    images = {release.sha((site / r["image"]).read_bytes()) for r in cards}
    if len(cards) != 24 or len(images) != 24:
        raise ValueError("Неполная серия или повтор снимка")
    checks = {r["id"]: inspect(site, r) for r in cards}
    (site / "guidelines.json").write_text(json.dumps(checks, indent=2))
    files = [p for p in site.rglob("*") if p.is_file()]
    temp = site.parent / "review.zip"
    final = site / "corpus.zip"
    if final.exists():
        raise FileExistsError(final)
    release.pack(site, files, temp)
    release.verify(temp)
    temp.rename(final)
    print(len(cards), len(files), release.sha(final.read_bytes()))


if __name__ == "__main__":
    export(Path(argv[1]))
