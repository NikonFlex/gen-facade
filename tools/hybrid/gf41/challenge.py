"""Новые реплики независимого ревьюера, без эталонов в данных запуска."""
import hashlib
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, replay, script, session

SOURCE = Path(__file__).with_name("challenge.json")
GOLD = Path("tmp/neon-holdout.json")
RESULTS = Path("outputs/challenge/series")
ARMS = ("greedy", "plain", "bare", "router")


def freeze():
    scenes = json.loads(GOLD.read_text())
    old = set(sum(json.loads(dialogue.SOURCE.read_text()), []))
    if len(scenes) != 12 or any(len(d) != 6 for d in scenes):
        raise ValueError("Размер")
    for i, d in enumerate(scenes):
        state = session.initial()
        for j, (text, code) in enumerate(d):
            state, status = session.step(state, script.action(code))
            if status not in session.VALID or text in old:
                raise ValueError((i, j, status, text in old))
    print(hashlib.sha256(GOLD.read_bytes()).hexdigest())
    source = json.dumps([[t for t, _ in d] for d in scenes], ensure_ascii=False, indent=2)
    if SOURCE.exists() and SOURCE.read_text() != source:
        raise ValueError("Тексты изменились")
    SOURCE.write_text(source)


def hybrid(stack, text, fallback):
    rule = replay.rule(text)
    _, status = session.step(stack, rule)
    if status == "ask" or status not in session.VALID:
        return fallback
    return rule


def merge(scenes, blind):
    data = []
    for scene, proposals in zip(scenes, blind, strict=True):
        steps = []
        stack = session.initial()
        for (text, _), proposal in zip(scene, proposals, strict=True):
            action = hybrid(stack, text, proposal["proposal"])
            stack, status = session.step(stack, action)
            steps.append(dict(state=stack[-1], status=status, history=[
                dict(raw=json.dumps(action), truncated=False, completion=0)]))
        data.append(steps)
    return data


def score():
    freeze()
    scenes = json.loads(GOLD.read_text())
    results = {"rule": replay.evaluate("rule", None, scenes)}
    for arm in ARMS:
        outputs = json.loads((RESULTS/f"{arm}.json").read_text())
        results[arm] = replay.evaluate(arm, outputs, scenes)
    results["hybrid"] = replay.evaluate("hybrid", merge(scenes, results["bare"]), scenes)
    for k, runs in results.items():
        print(k, replay.summarize(runs))
    (replay.OUT/"challenge.json").write_text(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze()
    elif sys.argv[1] == "score":
        score()
    else:
        from tools.hybrid.gf40.agent import Actor
        actor = Actor()
        for arm in ARMS:
            dialogue.run(actor, json.loads(SOURCE.read_text()), Path(sys.argv[1]), arm)
