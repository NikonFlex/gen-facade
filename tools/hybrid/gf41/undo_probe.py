"""Доступность следующей отмены по исходным ответам без повторного вызова LLM."""
import json
from pathlib import Path

from tools.hybrid.gf41 import paired, replay, scope, script, session

UNDO = dict(op="undo")


def next_view(stack):
    state, status = session.step(stack, UNDO)
    return state[-1], status


def probe(scenes, records):
    result = []
    for i, (scene, dialog) in enumerate(zip(scenes, records, strict=True)):
        gold = actual = session.initial()
        for j, (turn, r) in enumerate(zip(scene, dialog, strict=True)):
            action = session.read(r["history"][-1]["raw"])
            actual, observed = session.step(actual, action)
            if (actual[-1], observed) != (r["state"], r["status"]):
                raise ValueError((i, j))
            gold, expected = session.step(gold, script.action(turn[-1]))
            exact = actual[-1] == gold[-1] and observed == expected
            if turn[-1] == "undo" or (exact and actual != gold):
                result.append(dict(scene=i, turn=j, action=action, undo=turn[-1] == "undo",
                                   exact=exact, hidden=exact and actual != gold,
                                   diverges=next_view(actual) != next_view(gold)))
    return result


def report():
    data = {}
    for arm in ("rich", "plain"):
        for v in paired.VERSIONS:
            file = "greedy" if arm == "rich" else arm
            path = Path("outputs/paired/series")/arm/v/f"{file}.json"
            data[f"{arm}-{v}"] = probe(json.loads(paired.GOLD.read_text()),
                                       json.loads(path.read_text()))
        path = Path("outputs/scope/series")/f"{arm}.json"
        data[arm] = probe(json.loads(scope.GOLD.read_text()), json.loads(path.read_text()))
    for name, rows in data.items():
        print(name, sum(r["hidden"] for r in rows),
              sum(r["hidden"] and r["diverges"] for r in rows))
    (replay.OUT/"undo-probe.json").write_text(json.dumps(data))


if __name__ == "__main__":
    report()
