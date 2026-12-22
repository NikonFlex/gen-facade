"""Парная проверка критика на неизменных историях старого эксперимента."""
import hashlib
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, session
from tools.hybrid.gf41.instructions import SYSTEM

DIGEST = "871411da9f709d45d0189d47b2f0beee64d043037b8976a96ccaece1c45ae66c"
ADVISER = (dialogue.REVIEW+"Ниже справочник команд исполнителя. "
           "Опиши ошибку словами, не пиши команду.\n"+SYSTEM.split("\n", 2)[2])


def read(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("изменились истории")
    return json.loads(path.read_text())


def context(stack, row, text):
    first = row["history"][0]["raw"]
    observed = session.prompt(stack, text)+"\n"+session.feedback(stack, first)
    current, status = session.step(stack, session.read(row["history"][-1]["raw"]))
    if status != row["status"] or current[-1] != row["state"]:
        raise ValueError("состояние расходится с журналом")
    return observed, current


def run(actor, folder):
    prior = read(Path("prior/series/critic.json"))
    texts = json.loads(dialogue.SOURCE.read_text())
    folder.mkdir(parents=True, exist_ok=True)
    results = [[] for _ in texts]
    states = [session.initial() for _ in texts]
    for turn, batch in enumerate(zip(*texts, strict=True)):
        for start in range(0, len(batch), 4):
            seed = 411000+turn*100+start*3
            observations = []
            for i, t in enumerate(batch[start:start+4], start):
                obs, states[i] = context(states[i], prior[i][turn], t)
                observations.append(obs)
            notes = dialogue.generate(actor, observations, seed+1, ADVISER, 144)
            questions = [p+"\nСовет критика: "+r["raw"]+"\n"+dialogue.CHECK
                         for p, r in zip(observations, notes, strict=True)]
            answers = dialogue.generate(actor, questions, seed+2)
            for i, (note, action) in enumerate(zip(notes, answers, strict=True), start):
                results[i].append(dict(note=note, action=action))
        (folder/"advice.json").write_text(json.dumps(results, ensure_ascii=False))


def judge(stack, goal, status, response):
    result, state = session.step(stack, session.read(response["raw"]))
    return state == status and result[-1] == goal[-1]


def score():
    from tools.hybrid.gf41 import script
    prior = read(Path("outputs/dialogue/series/critic.json"))
    new = json.loads(Path("outputs/advice/series/advice.json").read_text())
    results = []
    for i, (scene, past, replies) in enumerate(zip(script.SCENES, prior, new, strict=True)):
        stack, goal = session.initial(), session.initial()
        for j, ((text, code), row, reply) in enumerate(zip(scene, past, replies, strict=True)):
            _, following = context(stack, row, text)
            goal, status = session.step(goal, script.action(code))
            first, _, old = row["history"]
            hits = [judge(stack, goal, status, r) for r in (first, old, reply["action"])]
            results.append(dict(scene=i, turn=j, first=hits[0], old=hits[1], new=hits[2],
                                json_note=session.read(reply["note"]["raw"]) is not None,
                                truncated=reply["note"]["truncated"]))
            stack = following
    for key in ("first", "old", "new", "json_note", "truncated"):
        print(key, sum(r[key] for r in results))
    for k in ("first", "old"):
        print(k, "gain", sum(r["new"] and not r[k] for r in results),
              "loss", sum(r[k] and not r["new"] for r in results))
    Path("outputs/night/advice.json").write_text(json.dumps(results))


if __name__ == "__main__":
    if sys.argv[1] == "score":
        score()
    else:
        from tools.hybrid.gf40.agent import Actor
        run(Actor(), Path(sys.argv[1]))
