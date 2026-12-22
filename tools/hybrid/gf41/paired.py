"""Две версии одной просьбы, независимые истории. Разметка остаётся на CPU."""
import hashlib
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, session

GOLD = Path("tmp/neon-pairs.json")
SOURCE = Path(__file__).with_name("paired-input.json")
HASHES = {
    "short": "81f9a13da3ba9ee39559ebaa76401a39870a12fdd4cdb440a5fe1254f872f31e",
    "rich": "b3a3e117f077dc416bf3a200be2797a2ab82cbbd43ef144f7ad286ecd732cb93",
}
VERSIONS = ("brief", "spoken")


def joint(left, right):
    return [[a["exact"] and b["exact"] for a, b in zip(x, y, strict=True)]
            for x, y in zip(left, right, strict=True)]


def freeze():  # noqa: C901
    from tools.hybrid.gf41 import adapt, rich, script
    data = json.loads(GOLD.read_text())
    if len(data) != 12 or any(len(d) != 6 for d in data):
        raise ValueError("Размер набора")
    old = set()
    for name in ("turns", "challenge"):
        for d in json.loads(SOURCE.with_name(name+".json").read_text()):
            old.update(d)
    old.update(t for m in (adapt, rich) for _, t, _ in m.examples(860, 240))
    seen = {t.casefold().strip(" .!?") for t in old}
    statuses = []
    for i, d in enumerate(data):
        state = session.initial()
        for j, (a, b, code) in enumerate(d):
            for text in (a, b):
                key = text.casefold().strip(" .!?")
                if not key or key in seen:
                    raise ValueError(("повтор", i, j))
                seen.add(key)
            state, status = session.step(state, script.action(code))
            if status not in session.VALID:
                raise ValueError((i, j, status))
            statuses.append(status)
    print(hashlib.sha256(GOLD.read_bytes()).hexdigest(),
          {k: statuses.count(k) for k in session.VALID})
    inputs = {v: [[r[k] for r in d] for d in data] for k, v in enumerate(VERSIONS)}
    payload = json.dumps(inputs, ensure_ascii=False, indent=2)
    if SOURCE.exists() and SOURCE.read_text() != payload:
        raise ValueError("Набор изменён")
    if not SOURCE.exists():
        SOURCE.write_text(payload)
    return data


def infer(out):
    from peft import PeftModel

    from tools.hybrid.gf40.agent import Actor
    inputs = json.loads(SOURCE.read_text())
    actor = Actor()
    for tag in ("base", "plain", "short", "rich"):
        if tag in HASHES:
            path = Path(tag)/"series/adapter"
            if hashlib.sha256((path/"adapter_model.safetensors").read_bytes()).hexdigest() != (
                    HASHES[tag]):
                raise ValueError(tag)
            if tag == "short":
                actor.model = PeftModel.from_pretrained(actor.model, str(path), adapter_name=tag)
            else:
                actor.model.load_adapter(str(path), adapter_name=tag)
            actor.model.set_adapter(tag)
            actor.model.eval()
            print("active", actor.model.active_adapter, HASHES[tag], flush=True)
        for version in VERSIONS:
            dialogue.run(actor, inputs[version], out/tag/version,
                         "plain" if tag == "plain" else "greedy")


def score():
    from tools.hybrid.gf41 import dialogue_stats, replay
    gold = freeze()
    result, pairs = {}, {}
    for tag in ("rule", "base", "plain", "short", "rich"):
        by_style = []
        stats = {}
        for k, version in enumerate(VERSIONS):
            scenes = [[(r[k], r[2]) for r in d] for d in gold]
            name = "plain" if tag == "plain" else "greedy"
            file = Path("outputs/paired/series")/tag/version/f"{name}.json"
            records = None if tag == "rule" else json.loads(file.read_text())
            rows = replay.evaluate(name, records, scenes)
            by_style.append(rows)
            stats[version] = replay.summarize(rows)
        matches = joint(*by_style)
        pairs[tag] = [[dict(exact=x) for x in d] for d in matches]
        stats["both"] = sum(map(sum, matches))
        stats["perfect"] = sum(map(all, matches))
        result[tag] = stats
        print(tag, stats["both"], stats["perfect"], [stats[k]["correct"] for k in VERSIONS])
    result["comparisons"] = {k: dialogue_stats.paired(pairs["rich"], v)
                             for k, v in pairs.items() if k != "rich"}
    (replay.OUT/"paired.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze()
    elif sys.argv[1] == "score":
        score()
    else:
        infer(Path(sys.argv[1]))
