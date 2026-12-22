"""Два сравнения видимого контекста при полноценном стеке редактора."""
import hashlib
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import contrast, dialogue, paired, script, session

SOURCE = Path(__file__).with_name("scope-input.json")
GOLD = Path("tmp/neon-scope.json")


def require(condition):
    if not condition:
        raise ValueError("Нарушена структура контроля")


def freeze():
    scenes = json.loads(GOLD.read_text())
    require(len(scenes) == 12 and all(len(d) == 6 for d in scenes))
    texts = []
    for scene in scenes:
        stack = session.initial()
        ops = []
        for _, code in scene:
            action = script.action(code)
            stack, status = session.step(stack, action)
            require(status in session.VALID)
            ops.append(action["op"])
        require({"ask", "refuse", "undo"} <= set(ops))
        texts.append([t for t, _ in scene])
    require(len({t.casefold().strip(" .!?") for d in texts for t in d}) == 72)
    if SOURCE.exists():
        require(json.loads(SOURCE.read_text()) == texts)
    else:
        SOURCE.write_text(json.dumps(texts, ensure_ascii=False, indent=2))
    print(hashlib.sha256(GOLD.read_bytes()).hexdigest())
    return scenes


def roll(actor, texts, current, cache):
    stacks = [session.initial() for _ in texts]
    result = [[] for _ in texts]
    for j, phrases in enumerate(zip(*texts, strict=True)):
        visible = [s[-1:] if current else s for s in stacks]
        keys = [session.prompt(s, t) for s, t in zip(visible, phrases, strict=True)]
        missing = [i for i, key in enumerate(keys) if key not in cache]
        for start in range(0, len(missing), 4):
            chunk = missing[start:start+4]
            batch = contrast.batch(actor, [phrases[i] for i in chunk],
                                   [visible[i] for i in chunk], 411000+j*100+start*3, "greedy")
            for i, h in zip(chunk, batch, strict=True):
                cache[keys[i]] = h
        for i, key in enumerate(keys):
            h = cache[key]
            stacks[i], status = session.step(stacks[i], session.read(h[-1]["raw"]))
            result[i].append(dict(history=h, status=status, state=stacks[i][-1],
                                  reused=i not in missing))
    return result


def infer(out):
    from peft import PeftModel

    from tools.hybrid.gf40.agent import Actor
    texts = json.loads(SOURCE.read_text())
    actor = Actor()
    for arm in ("plain", "bare"):
        dialogue.run(actor, texts, out, arm)
    path = Path("rich/series/adapter")
    digest = hashlib.sha256((path/"adapter_model.safetensors").read_bytes()).hexdigest()
    if digest != paired.HASHES["rich"]:
        raise ValueError(digest)
    actor.model = PeftModel.from_pretrained(actor.model, str(path), adapter_name="rich")
    actor.model.set_adapter("rich")
    actor.model.eval()
    cache = {}
    for arm in ("rich", "current"):
        rows = roll(actor, texts, arm == "current", cache)
        (out/f"{arm}.json").write_text(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze()
    else:
        infer(Path(sys.argv[1]))
