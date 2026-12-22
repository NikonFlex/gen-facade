"""Два текста в одинаковом состоянии. Генерируем только изменённые запросы."""
import hashlib
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import contrast, paired, session


def visible(tag, stack):
    return stack[-1:] if tag == "plain" else stack[-2:]


def contexts(root, tag):
    texts = json.loads(paired.SOURCE.read_text())
    rows = {}
    for k, version in enumerate(paired.VERSIONS):
        path = root/tag/version/("plain.json" if tag == "plain" else "greedy.json")
        for i, d in enumerate(json.loads(path.read_text())):
            stack = session.initial()
            for j, r in enumerate(d):
                action = session.read(r["history"][-1]["raw"])
                rows[i, j, k] = (stack, texts[version][i][j], action)
                stack, status = session.step(stack, action)
                if (stack[-1], status) != (r["state"], r["status"]):
                    raise ValueError((tag, i, j))
    if len(rows) != 144:
        raise ValueError(tag)
    return rows


def needed(rows, tag):
    return [(i, j, k) for (i, j, k), (stack, _, _) in rows.items()
            if visible(tag, stack) != visible(tag, rows[i, j, 1-k][0])]


def infer(folder):
    from peft import PeftModel

    from tools.hybrid.gf40.agent import Actor
    folder.mkdir(parents=True, exist_ok=True)
    actor = Actor()
    for tag in ("plain", "rich"):
        if tag == "rich":
            path = Path("rich/series/adapter")
            digest = hashlib.sha256((path/"adapter_model.safetensors").read_bytes()).hexdigest()
            if digest != paired.HASHES[tag]:
                raise ValueError(digest)
            actor.model = PeftModel.from_pretrained(actor.model, str(path), adapter_name=tag)
            actor.model.set_adapter(tag)
            actor.model.eval()
        rows = contexts(Path("previous/series"), tag)
        keys = needed(rows, tag)
        answers = []
        for start in range(0, len(keys), 4):
            chunk = keys[start:start+4]
            texts = [rows[i, j, 1-k][1] for i, j, k in chunk]
            stacks = [rows[key][0] for key in chunk]
            batch = contrast.batch(actor, texts, stacks, 421000+start,
                                   "plain" if tag == "plain" else "greedy")
            answers.extend(dict(key=key, history=h) for key, h in zip(chunk, batch, strict=True))
        (folder/f"{tag}.json").write_text(json.dumps(answers, ensure_ascii=False))


def score():
    from tools.hybrid.gf41 import script
    gold = paired.freeze()
    report = {}
    for tag in ("plain", "rich"):
        rows = contexts(Path("outputs/paired/series"), tag)
        new = json.loads(Path(f"outputs/crossed/series/{tag}.json").read_text())
        extra = {tuple(r["key"]): session.read(r["history"][-1]["raw"]) for r in new}
        if list(extra) != needed(rows, tag):
            raise ValueError(tag)
        result = []
        for i, scene in enumerate(gold):
            state = session.initial()
            for j, (_, _, code) in enumerate(scene):
                state, expected = session.step(state, script.action(code))
                for k in (0, 1):
                    stack, _, old = rows[i, j, k]
                    other = extra.get((i, j, k), rows[i, j, 1-k][2])
                    a, b = [session.step(stack, x) for x in (old, other)]
                    first, second = (a[0][-1], a[1]), (b[0][-1], b[1])
                    result.append(dict(scene=i, turn=j, source=k, equal=first == second,
                                       both=first == second == (state[-1], expected),
                                       changed=(i, j, k) in extra))
        report[tag] = result
        for k in (0, 1):
            subset = [r for r in result if r["source"] == k]
            print(tag, k, {m: sum(r[m] for r in subset) for m in ("changed", "equal", "both")})
    Path("outputs/night/crossed.json").write_text(json.dumps(report))


if __name__ == "__main__":
    if sys.argv[1] == "score":
        score()
    else:
        infer(Path(sys.argv[1]))
