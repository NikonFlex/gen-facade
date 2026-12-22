"""Диагностика выбора инструмента при изменении порядка, ключей и доступных фактов."""
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, fix_actor, session

SOURCE = Path(__file__).with_name("selection.json")
PROMPT = """Выбери единственный подходящий инструмент ремонта по описанию ошибки.
Ответь только JSON с ключом tool. Значение — точный строковый код инструмента из списка."""


def render(row, mode, reverse):
    keys = list(row["keys"])
    options = list(row["options"])
    if reverse:
        keys.reverse()
        options.reverse()
    if mode == "id":
        return fix_actor.question(dict(row, options=options), [], "retry")
    parts = [f"{k} — {v}" for k, v in zip(keys, options, strict=True)]
    prefix = row["facts"] if mode == "facts" else ""
    return "\n".join([row["prompt"], prefix, *parts])


def main(actor, cases, folder):
    records = []
    for mode in ("id", "code", "facts"):
        for reverse in (False, True):
            for start in range(0, len(cases), 4):
                group = cases[start:start+4]
                queries = [render(r, mode, reverse) for r in group]
                system = fix_actor.SYSTEM if mode == "id" else PROMPT
                answers = dialogue.generate(actor, queries, 86000+start, system, 32, sample=False)
                for i, a in enumerate(answers, start):
                    keys = list(cases[i]["keys"])
                    if reverse:
                        keys.reverse()
                    decoded = session.read(a["raw"])
                    selected = None
                    if mode == "id":
                        j = fix_actor.choose(a["raw"], len(keys))
                        selected = keys[j-1] if j else None
                    elif isinstance(decoded, dict) and list(decoded) == ["tool"]:
                        selected = decoded["tool"]
                    pos = keys.index(selected)+1 if selected in keys else None
                    records.append(dict(index=i, mode=mode, reverse=reverse, position=pos,
                                        selected=selected, **a))
            (folder/"selection.json").write_text(json.dumps(records, ensure_ascii=False))


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    main(Actor(), json.loads(SOURCE.read_text()), folder)
