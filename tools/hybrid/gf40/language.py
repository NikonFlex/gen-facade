"""Контроль смены формулировки C, без повторного обучения."""
import json
import re
import sys
from pathlib import Path

from tools.hybrid.gf40 import agent, envelope, pipeline, visual

MATERIALS = dict(plaster="штукатур", wood="дерев|доск", brick="кирпич", metal="металл")
ROOMS = dict(entry="вход|двер", living="гостин", kitchen="кух")
GRIDS = dict(none="без делен|без лини|без перепл|без перемыч|цельн|не дел|никаких|убери",
             colonial="сетк|клетк|ячей", casement="вертикал|сверху вниз")


def first(text, mapping):
    return next((k for k, pattern in mapping.items() if re.search(pattern, text)), None)


def lexicon(text):
    text = text.split("\nВысота стен")[0].lower()
    positions = sorted((m.start(), k) for k, p in MATERIALS.items() if (m := re.search(p, text)))
    if len(positions) != 2:
        return None
    (start, main), (_, accent) = positions
    if re.search("вход|двер|кух|гостин|акцент|выдел|подчерк|полос|вставк", text[:start]):
        main, accent = accent, main
    return dict(main=main, accent=accent, grid=first(text, GRIDS), anchor=first(text, ROOMS))


def inputs():
    originals = json.loads(pipeline.INPUT.read_text())
    lines = Path(__file__).with_name("phrases.txt").read_text().splitlines()
    result = {}
    for (name, original), text in zip(originals.items(), lines, strict=True):
        suffix = original.split("На всех окнах")[1].split(". ", 1)[1].split("\nКод")[0]
        result[name] = (text+" Если это окно, возьми самое широкое на первом этаже, "
                        "при равенстве с меньшим номером. "+suffix)
    return result


def infer(out):
    out.mkdir(parents=True)
    prompts = inputs()
    actor = agent.Actor()
    rows = {}
    for i in range(0, len(prompts), 4):
        keys = list(prompts)[i:i+4]
        answers = actor.call([prompts[k] for k in keys], 401000+i, pipeline.PARSE)
        if not any(isinstance(agent.parse(a), dict) for a in answers):
            raise ValueError(answers)
        rows.update(zip(keys, answers, strict=True))
        (out/"paraphrase.json").write_text(json.dumps(rows, ensure_ascii=False))


def conflict(a, b):
    fields = ("main", "accent", "grid", "anchor")
    return not a or not b or any(not a.get(k) or a.get(k) != b.get(k) for k in fields)


def alternatives():
    path = visual.SITE/"text.json"
    records = json.loads(path.read_text())
    for task in pipeline.tasks():
        row = records[task.name]
        parsed = row["arms"]["qwen"]
        lex = row["arms"]["lexicon"]
        row["conflict"] = conflict(parsed[0]["action"], lex[0]["action"])
        if row["conflict"] and lex[-1].get("safe"):
            image = task.name+"-lex"
            visual.save(image, envelope.draw(task, lex[-1]["action"]), task.cfg)
            lex[-1]["image"] = image
    path.write_text(json.dumps(records, ensure_ascii=False))


def score():
    data = json.loads(Path("outputs/phrases/series/paraphrase.json").read_text())
    prompts = inputs()
    result = {}
    for t in pipeline.tasks():
        name = t.name
        prompt = prompts[name]
        reply = data[name]
        cases = dict(control=lexicon(t.request), lexicon=lexicon(prompt), qwen=agent.parse(reply))
        rec = dict(prompt=prompt, raw=reply, goal=t.witness, arms={})
        for method, fields in cases.items():
            action = pipeline.decode(t, "parse", json.dumps(fields))
            history = agent.search(t, agent.record(t, action))
            rec["arms"][method] = history
            if method == "qwen" and history[-1].get("safe"):
                image = name+"-text"
                visual.save(image, envelope.draw(t, history[-1]["action"]), t.cfg)
                history[-1]["image"] = image
        result[name] = rec
        print(name, [h[-1]["success"] for h in rec["arms"].values()], flush=True)
    (visual.SITE/"text.json").write_text(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "infer":
        infer(Path(sys.argv[2]))
    elif sys.argv[1] == "compare":
        alternatives()
    else:
        score()
        alternatives()
