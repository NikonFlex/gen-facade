"""Данные для смотрелки и контролируемые пары для проверки VLM."""
import json
from pathlib import Path

from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from tools.hybrid.gf40 import envelope
from tools.hybrid.gf40.transfer import DEV

SITE = Path("outputs/site")
ART = SITE / "art"


def save(key, sheet, cfg):
    (ART/f"{key}.svg").write_text(sheet_svg(sheet, cfg))
    (ART/f"{key}.json").write_text(sheet.model_dump_json())
    (ART/f"{key}.3d.json").write_text(json.dumps(house_3d(sheet, cfg), ensure_ascii=False))


def panels(task):
    positive = dict(task.witness, margin=45)
    side, door, _ = task.anchors[positive["anchor"]]
    options = [(abs(e.x_m-door.x_m), k) for k, (s, e, use) in task.anchors.items()
               if s == side and use != "entry"]
    if not options:
        raise ValueError(f"{task.name} нет второго проёма на стене")
    negative = dict(positive, anchor=max(options)[1])
    if envelope.assess(task, negative)["covered"]:
        raise ValueError(f"{task.name} перекрывает дверь")
    return positive, negative


def generate():
    ctx = envelope.prepare(Path("tmp/visual"))
    cfg = ctx[3]
    settings = cfg.drawing.house3d.model_dump(mode="json")
    settings["three_url"] = "/static/three.module.js"
    (SITE/"look.json").write_text(json.dumps(settings))
    keys = [*DEV, *(k for k, v in ctx[1].items() if v == "val")]
    pairs = []
    for name in keys:
        task = next(envelope.briefs(ctx, name))
        save(name, task.base, cfg)
        for tag, action in zip(("entry", "shift"), panels(task), strict=True):
            key = f"{name}-{tag}"
            save(key, envelope.draw(task, action), cfg)
            pairs.append(key)
        print(name, flush=True)
    (SITE/"pairs.json").write_text(json.dumps(pairs))


if __name__ == "__main__":
    generate()
