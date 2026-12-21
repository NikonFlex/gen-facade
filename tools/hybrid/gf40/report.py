"""Повтор разметки записанных действий и сборка данных галереи."""
import json
import shutil
from collections import Counter
from pathlib import Path

from genfacade.schema import OPENINGS, ZoneRole
from tools.hybrid.gf40 import agent, envelope, visual

OUT = Path("outputs")


def select(history):
    safe = [a for a in history if a.get("safe")]
    return next((a for a in safe if a["criteria"]["area"]), safe[-1] if safe else None)


def template(task):
    """Контроль только для этих двух формулировок. Никаких полей ключа."""
    if "главный вход" in task.request:
        role, main, accent, grid = "entry", "plaster", "wood", "casement"
    elif "окно гостиной" in task.request:
        role, main, accent, grid = "living", "brick", "metal", "colonial"
    else:
        raise ValueError(task.request)
    candidates = [(round(e.w_m, 2), -int(k[1:]), k) for k, (_, e, r) in task.anchors.items()
                  if r == role]
    action = dict(main=main, accent=accent, grid=grid, anchor=max(candidates)[2], margin=80)
    return agent.search(task, agent.record(task, action))


def by_rectangles(sheet):
    """Независимая арифметика для прямоугольников без пересечений."""
    f, zone = next((f, z) for f in sheet.facades for z in f.zones if z.role == ZoneRole.ACCENT)
    x, y = zip(*zone.shape, strict=True)
    total = (max(x)-min(x)) * (max(y)-min(y))
    for e in f.elements:
        if e.cls in OPENINGS:
            w = max(0, min(max(x), e.x_m+e.w_m)-max(min(x), e.x_m))
            h = max(0, min(max(y), e.y_m+e.h_m)-max(min(y), e.y_m))
            total -= w*h
    return total


def replay(task, row, saved):
    key = json.dumps(row["action"], sort_keys=True)
    if key not in saved:
        check = envelope.assess(task, row["action"])
        image = None
        if check.get("safe"):
            sheet = envelope.draw(task, row["action"])
            if abs(by_rectangles(sheet)-check["area"]) > .001:
                raise ValueError(task.name)
            image = f"{task.name}-step{len(saved)}"
            visual.save(image, sheet, task.cfg)
        saved[key] = check, image
    check, row["image"] = saved[key]
    if any(row[k] != v for k, v in check.items()):
        raise ValueError(f"{task.name} повтор не совпал")


def build():
    ctx = envelope.prepare(Path("tmp/report"))
    records = {}
    for name in sorted(k for k, v in ctx[1].items() if v == "val"):
        for path in (Path("tmp/ready/site/houses")/name).glob("floor*.svg"):
            shutil.copyfile(path, visual.ART/f"{name}-{path.name}")
        for task in envelope.briefs(ctx, name):
            doc = json.loads((OUT/f"agent/series/{task.name}.json").read_text())
            arms = doc["arms"]
            arms["template"] = template(task)
            arms["first"] = arms["plain"][:1]
            saved = {}
            for history in arms.values():
                for row in history:
                    replay(task, row, saved)
            records[task.name] = dict(doc, request=task.request, goal=task.witness)
            print(task.name, len(saved), arms["search"][-1]["criteria"], flush=True)
    if len(records) != 24:
        raise ValueError("неполная серия")
    (visual.SITE/"agent.json").write_text(json.dumps(records, ensure_ascii=False))
    for arm in records["h01-entry"]["arms"]:
        hs = [r["arms"][arm] for r in records.values()]
        first = [r["arms"]["plain"][0]["success"] for r in records.values()]
        print(arm, sum(map(len, hs)), sum(h[-1]["success"] for h in hs),
              sum(bool(select(h) and select(h)["success"]) for h in hs),
              sum(any(a["success"] for a in h) for h in hs),
              Counter((f, h[-1]["success"]) for f, h in zip(first, hs, strict=True)),
              Counter(k for h in hs for k, v in h[-1].get("criteria", {}).items() if not v))


if __name__ == "__main__":
    build()
