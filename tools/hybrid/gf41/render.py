"""Материализация каждого шага на зафиксированном каркасе GPT."""
import json
import sys

from genfacade import config
from genfacade.render.svg import sheet_svg
from genfacade.schema import FacadeSheet
from genfacade.validate import errors, validate_svg
from tools.hybrid.gf40 import envelope, pipeline, visual
from tools.hybrid.gf41 import ledger, replay, session


def task(uid, cfg):
    base = FacadeSheet.model_validate_json(
        (ledger.OUT/f"{uid}-with_openings-adapted-0.sheet").read_text())
    obs = json.loads((ledger.ROOT/"houses"/uid[3:]/"observed.json").read_text())
    points = envelope.anchors(base, obs["geometry"]["c"]["rooms"])
    return envelope.Task(uid, base, cfg, points, "", {}, ())


def materialize(t, state, key):
    anchor = pipeline.resolve(t.anchors, state["anchor"])
    if anchor is None:
        return dict(key=None, errors=["нет проёма "+state["anchor"]], preserved=False)
    sheet = envelope.draw(t, dict(state, anchor=anchor))
    svg = sheet_svg(sheet, t.cfg)
    problems = [e.message for e in errors(validate_svg(svg, sheet, t.cfg.checks))]
    snapshot = visual.ART/f"{key}.json"
    if not snapshot.exists() or snapshot.read_text() != sheet.model_dump_json():
        visual.save(key, sheet, t.cfg)
    return dict(key=key, errors=problems, preserved=envelope.preserved(t.base, sheet))


def render(challenge=False):  # noqa: C901
    cfg = config.load()
    ids = json.loads((ledger.OUT/"manifest.json").read_text())["ids"]
    source = "challenge.json" if challenge else "replay.json"
    dest = "challenge.json" if challenge else "night.json"
    prefix = "challenge" if challenge else "night"
    runs = json.loads((ledger.OUT/source).read_text())
    if challenge:
        for scripts in runs.values():
            for uid, turns in zip(ids, scripts, strict=True):
                for turn in turns:
                    turn["uid"] = uid
    if any(len(d) != len(ids) for d in runs.values()):
        raise ValueError("Число диалогов отличается от числа домов")
    scenes = []
    for i, uid in enumerate(ids):
        t = task(uid, cfg)
        cache = {}

        def draw(state, cache=cache, t=t):
            token = tuple(sorted(state.items()))
            if token not in cache:
                cache[token] = materialize(t, state, f"{prefix}-{t.name}-{len(cache)}")
            return cache[token]

        scene = dict(id=uid, start=draw(session.START), arms={})
        for arm, dialogs in runs.items():
            steps = dialogs[i]
            for step in steps:
                if step["uid"] != uid:
                    raise ValueError(uid)
                step["render"] = draw(step["state"])
                step["reference"] = draw(step["goal"])
                step["from"] = draw(step["before"])
            scene["arms"][arm] = steps
        print(uid, len(cache), [r["errors"] for r in cache.values() if r["errors"]], flush=True)
        scenes.append(scene)
    report = {arm: replay.summarize(runs[arm]) for arm in runs}
    data = dict(scenes=scenes, report=report)
    (visual.SITE/dest).write_text(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    render("--challenge" in sys.argv)
