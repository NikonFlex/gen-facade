"""Достроить недостающие листы второго адаптера без повторного запуска модели."""
import json

from genfacade import config
from tools.hybrid.gf40 import visual
from tools.hybrid.gf41 import ledger, render, replay


def key(state):
    return tuple(sorted(state.items()))


def extend(scene, rows, cfg):
    cache = {}
    for turns in scene["arms"].values():
        for r in turns:
            for field, asset in (("before", "from"), ("goal", "reference"), ("state", "render")):
                cache[key(r[field])] = r[asset]
    task = render.task(scene["id"], cfg)
    for r, ref in zip(rows, scene["arms"]["plain"], strict=True):
        if (r["text"], r["goal"], r["expected"]) != (ref["text"], ref["goal"], ref["expected"]):
            raise ValueError(scene["id"])
        r.update(uid=scene["id"], reference=ref["reference"], **{"from": cache[key(r["before"])]})
        token = key(r["state"])
        if token not in cache:
            name = f"rich-{ref['render']['key']}-{len(cache)}"
            cache[token] = render.materialize(task, r["state"], name)
        r["render"] = cache[token]
        if r["render"]["errors"] or not r["render"]["preserved"]:
            raise ValueError(r["render"])
    scene["arms"]["rich"] = rows


def main():
    cfg = config.load()
    data = json.loads((ledger.OUT/"rich.json").read_text())
    for name, tag in (("night", "turns"), ("challenge", "challenge")):
        path = visual.SITE/f"{name}.json"
        site = json.loads(path.read_text())
        ds = data[tag]["rows"]
        for scene, rows in zip(site["scenes"], ds, strict=True):
            extend(scene, rows, cfg)
        site["report"]["rich"] = replay.summarize(ds)
        print(name, site["report"]["rich"], flush=True)
        path.with_suffix(".part").write_text(json.dumps(site, ensure_ascii=False))
        path.with_suffix(".part").replace(path)


if __name__ == "__main__":
    main()
