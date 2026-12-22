"""Перечитать ответы и чертежи. Статус команды, видимое состояние и стек раздельно."""
import json
from pathlib import Path

from genfacade import config
from genfacade.render.svg import sheet_svg
from genfacade.validate import errors, svg_sheet, validate_svg
from tools.hybrid.gf40 import envelope, pipeline
from tools.hybrid.gf41 import dialogue_stats, render, replay, scope, script, session

SOURCE = Path("outputs/scope/series")


def band(sheet):
    return [(f.side.index, z.shape) for f in sheet.facades for z in f.zones if z.role == "accent"]


def inspect(task, state):
    anchor = pipeline.resolve(task.anchors, state["anchor"])
    if anchor is None:
        return dict(valid=False, preserved=False, band=None, reason="нет проёма")
    sheet = envelope.draw(task, dict(state, anchor=anchor))
    svg = sheet_svg(sheet, task.cfg)
    drawn = svg_sheet(svg, sheet)
    problems = errors(validate_svg(svg, sheet, task.cfg.checks))
    return dict(valid=not problems, preserved=envelope.preserved(task.base, drawn),
                band=band(drawn), reason=[p.message for p in problems])


def trace(scene, rows, draw):
    expected = session.initial()
    actual = session.initial()
    previous = draw(actual[-1])
    for (_, code), r in zip(scene, rows, strict=True):
        target = script.action(code)
        before = expected[-1]
        expected, status = session.step(expected, target)
        actual, observed = session.step(actual, r["proposal"])
        if (actual[-1], expected[-1], observed, status) != (
                r["state"], r["goal"], r["status"], r["expected"]):
            raise ValueError(code)
        current = draw(actual[-1])
        goal = draw(expected[-1])
        r.update(op=target["op"], stack_ok=actual == expected, svg=current,
                 goal_band=goal["band"], changed=current["band"] != previous["band"],
                 collateral=[k for k in before if before[k] == expected[-1][k] == r["before"][k]
                             and actual[-1][k] != before[k]])
        previous = current


def summarize(dialogs):
    rows = sum(dialogs, [])
    undo = [r for r in rows if r["op"] == "undo"]
    stops = [r for r in rows if r["expected"] != "ok"]
    return dict(exact=sum(r["exact"] for r in rows), local=sum(r["local"] for r in rows),
                drift=sum(r["local"] and not r["exact"] for r in rows),
                perfect=sum(all(r["exact"] for r in d) for d in dialogs),
                turns=[sum(r["exact"] for r in t) for t in zip(*dialogs, strict=True)],
                hidden=sum(r["exact"] and not r["stack_ok"] for r in rows),
                collateral=sum(bool(r["collateral"]) for r in rows),
                undo=[sum(r["proposal"] == {"op": "undo"} for r in undo),
                      sum(r["exact"] for r in undo)],
                stops={k: [sum(r["status"] == s for r in stops if r["op"] == k)
                           for s in (k, "ok")] for k in ("ask", "refuse")},
                valid=sum(r["svg"]["valid"] for r in rows),
                preserved=sum(r["svg"]["preserved"] for r in rows),
                target_band=sum(bool(r["goal_band"]) and r["svg"]["band"] == r["goal_band"]
                                for r in rows),
                stopped_band_changes=sum(r["changed"] for r in stops))


def score():
    scenes = scope.freeze()
    ids = json.loads((replay.OUT/"manifest.json").read_text())["ids"]
    cfg = config.load()
    data = {}
    for arm in ("plain", "bare", "rich", "current"):
        records = json.loads((SOURCE/f"{arm}.json").read_text())
        data[arm] = replay.evaluate(arm, records, scenes)
    count = 0
    for i, (uid, scene) in enumerate(zip(ids, scenes, strict=True)):
        task = render.task(uid, cfg)
        cache = {}

        def draw(state, task=task, cache=cache):
            key = tuple(sorted(state.items()))
            if key not in cache:
                cache[key] = inspect(task, state)
            return cache[key]

        for dialogs in data.values():
            trace(scene, dialogs[i], draw)
        count += len(cache)
    report = {arm: summarize(ds) for arm, ds in data.items()}
    for a, b in (("plain", "bare"), ("rich", "current"), ("rich", "plain")):
        report[f"{a}-{b}"] = dialogue_stats.paired(data[a], data[b])
    print(count, json.dumps(report))
    out = dict(ids=ids, distinct=count, report=report, rows=data)
    (replay.OUT/"scope.json").write_text(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    score()
