"""Семь инструментов без дообучения. Сравнение на новых входах."""
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, selection, session

SOURCE = Path(__file__).with_name("rescue-input.json")


def question(case, history):
    options = case["options"]
    if history:
        key = history[-1]["op"]
        feedback = case["feedback"].get(key, "Неизвестный код")
        options = {k: v for k, v in options.items() if k != key}
        note = f"Проба {key} не принята: {feedback}. Выбери другой инструмент с исходного листа."
    else:
        note = ""
    return "\n".join([case["prompt"], note, *(f"{k} — {v}" for k, v in options.items())])


def run(actor, cases, out):
    out.mkdir(parents=True, exist_ok=True)
    records = [[] for _ in cases]
    cache = {}
    for turn in range(2):
        pending = {i: question(c, h) for i, (c, h) in enumerate(zip(cases, records, strict=True))
                   if not h or not h[-1]["ok"]}
        queries = list(dict.fromkeys(q for q in pending.values() if q not in cache))
        for start in range(0, len(queries), 4):
            chunk = queries[start:start+4]
            replies = dialogue.generate(actor, chunk, 421860+start, selection.PROMPT,
                                        32, sample=False)
            cache.update(zip(chunk, replies, strict=True))
        for i, q in pending.items():
            reply = cache[q]
            obj = session.read(reply["raw"])
            op = obj.get("tool") if isinstance(obj, dict) and list(obj) == ["tool"] else None
            if not isinstance(op, str):
                op = None
            ok = cases[i]["feedback"].get(op) == "OK"
            records[i].append(dict(op=op, ok=ok, **reply))
        print(turn, len(queries), flush=True)
        (out/"rescue.json").write_text(json.dumps(records, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        from tools.hybrid.gf41.rescue_check import freeze
        freeze()
    else:
        from tools.hybrid.gf40.agent import Actor
        run(Actor(), json.loads(SOURCE.read_text()), Path(sys.argv[1]))
