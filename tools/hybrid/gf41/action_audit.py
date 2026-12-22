"""Аудит исходных ответов. Не читает replay.json или табличные итоги."""
import json
from collections import Counter
from pathlib import Path

from tools.hybrid.gf41 import script, session


def load(file):
    return json.loads(Path(file).read_text())


def trial(arm, prediction, gold):
    totals = Counter()
    mistakes = Counter()
    detail = []
    for i, (dialog, scene) in enumerate(zip(prediction, gold, strict=True)):
        curr, goal = session.initial(), session.initial()
        complete = True
        for j, (row, (_, code)) in enumerate(zip(dialog, scene, strict=True)):
            h = row["history"]
            before = goal
            expected = script.action(code)
            goal, status = session.step(goal, expected)
            actions = [session.read(r["raw"]) for r in h]
            first, final = actions[0], actions[-1]
            first_state, first_status = session.step(curr, first)
            first_hit = first_state[-1] == goal[-1] and first_status == status
            local_state, local_status = session.step(before, final)
            local = local_state[-1] == goal[-1] and local_status == status
            next_stack, outcome = session.step(curr, final)
            if (next_stack[-1], outcome) != (row["state"], row["status"]):
                raise ValueError((arm, i, j))
            exact = next_stack[-1] == goal[-1] and outcome == status
            totals["turns"] += 1
            totals["valid"] += outcome in session.VALID
            totals["strict"] += exact
            totals["local"] += local
            totals["drift"] += local and not exact
            totals["lost"] += first_hit and not exact
            totals["gained"] += exact and not first_hit
            totals["false_stop"] += status == "ok" and outcome in ("ask", "refuse")
            totals["unsafe"] += status == "refuse" and outcome == "ok"
            totals["calls"] += len(h)
            totals["tokens"] += sum(r["completion"] for r in h)
            if not local:
                label = expected["op"]
                if label == "set":
                    label = "multi" if len(expected) > 2 else "single"
                mistakes[label] += 1
                detail.append([i+1, j+1, label, final, code])
            if not exact and complete:
                totals["first_"+str(j+1)] += 1
            complete &= exact
            curr = next_stack
        totals["clean"] += complete
    return dict(counts=dict(totals), local_failures=dict(mistakes), examples=detail)


def main():
    report = {}
    for arm in ("one", "retry", "guided", "critic", "adapter", "rich", "rich_neon"):
        file = f"outputs/dialogue/series/{arm}.json"
        scenes = script.SCENES
        if arm == "adapter":
            file = "outputs/adapt/series/adapter.json"
        if arm.startswith("rich"):
            key = "turns" if arm == "rich" else "challenge"
            file = f"outputs/rich/series/{key}/adapter.json"
            if key == "challenge":
                scenes = load("tmp/neon-holdout.json")
        report[arm] = trial(arm, load(file), scenes)
        print(arm, report[arm]["counts"], report[arm]["local_failures"])
    for arm in ("retry", "guided", "critic"):
        for i in range(12):
            def first(tag, index):
                return load(f"outputs/dialogue/series/{tag}.json")[index][0]["history"][0]["raw"]
            if first(arm, i) != first("one", i):
                raise ValueError((arm, i))
    Path("outputs/night/action-audit.json").write_text(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
