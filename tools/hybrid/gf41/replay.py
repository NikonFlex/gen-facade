"""Проверка последовательностей с накоплением ошибок и отдельно локального действия."""
import json
import re
from pathlib import Path

from tools.hybrid.gf41 import script, session

ROOT = Path("outputs")
OUT = ROOT/"night"


def rule(text):  # noqa: C901
    text = text.lower().replace("ё", "е")
    for op, pattern in [
        ("refuse", r"передвин|снес|проруб|добавь.*этаж|удали.*окно|"
                   r"расширь.*окно|еще одно окно|поставь дверь"),
        ("ask", r"или |одновременно|другой комнат|других проем|не знаю|в то же время"),
        ("undo", r"отмен|откат|отбой|предыдущ|верни.*назад"),
        ("swap", r"наоборот|местами|ролями"),
        ("wider", r"шире|увелич|расшир"),
        ("narrower", r"суз|зауз|ступень уже")]:
        if re.search(pattern, text):
            return dict(op=op)
    action = dict(op="set")
    for k, pattern in [("entry", "вход|двер"), ("kitchen", "кух"), ("living", "гостин")]:
        if re.search(pattern, text):
            action["anchor"] = k
    for k, pattern in [("none", "цельн|без переплет|никаких линий|без решет|убери.*делени"),
                       ("colonial", "сетк|клетк"), ("casement", "вертикал")]:
        if re.search(pattern, text):
            action["grid"] = k
    values = re.findall(r"\b(20|45|80|120|180|260)\b", text)
    if len(values) > 1:
        return dict(op="ask")
    if values:
        action["margin"] = int(values[0])
    for part in re.split(r"[,.;—]", text):
        field = "main" if re.search("дом|стен|фон|фасад", part) else "accent"
        for k, pattern in [("plaster", "штукатур"), ("metal", "металл"),
                           ("wood", "дерев|доск"), ("brick", "кирпич")]:
            if re.search(pattern, part):
                action[field] = k
    return action if len(action) > 1 else dict(op="ask")


def evaluate(arm, records, scenes=script.SCENES):
    result = []
    if records is not None and [len(d) for d in records] != [len(d) for d in scenes]:
        raise ValueError(f"{arm} неполная выгрузка")
    for i, scene in enumerate(scenes):
        current, goal = session.initial(), session.initial()
        turns = []
        for j, (text, code) in enumerate(scene):
            r = records[i][j] if records else None
            proposal = session.read(r["history"][-1]["raw"]) if r else rule(text)
            before = current[-1]
            first = (session.read(r["history"][0]["raw"])
                     if r and arm not in ("router", "plain", "bare")
                     else proposal)
            first_state, first_status = session.step(current, first)
            current, status = session.step(current, proposal)
            if r and (current[-1] != r["state"] or status != r["status"]):
                raise ValueError((arm, i, j))
            hypothetical, local_status = session.step(goal, proposal)
            goal, expected = session.step(goal, script.action(code))
            exact = status == expected and current[-1] == goal[-1]
            first_ok = first_status == expected and first_state[-1] == goal[-1]
            local = local_status == expected and hypothetical[-1] == goal[-1]
            turns.append(dict(text=text, proposal=proposal, status=status, expected=expected,
                              before=before, state=current[-1], goal=goal[-1], exact=exact,
                              local=local, first_ok=first_ok, history=r["history"] if r else []))
        result.append(turns)
    return result


def summarize(dialogues):
    rows = sum(dialogues, [])
    return dict(total_turns=len(rows), total_dialogues=len(dialogues),
                targets={k: sum(r["expected"] == k for r in rows) for k in session.VALID},
                parse_errors=sum(r["status"] == "ожидался JSON" for r in rows),
                extras=sum(r["status"] == "лишние поля" for r in rows),
                confused=sum({r["status"], r["expected"]} == {"ask", "refuse"} for r in rows),
                lost=sum(r["first_ok"] and not r["exact"] for r in rows),
                gained=sum(not r["first_ok"] and r["exact"] for r in rows),
                correct=sum(r["exact"] for r in rows),
                local=sum(r["local"] for r in rows),
                dialogues=sum(all(r["exact"] for r in d) for d in dialogues),
                final=sum(d[-1]["exact"] for d in dialogues),
                ask=sum(r["status"] == r["expected"] == "ask" for r in rows),
                refuse=sum(r["status"] == r["expected"] == "refuse" for r in rows),
                false_stop=sum(r["status"] in ("ask", "refuse") and r["expected"] == "ok"
                               for r in rows),
                truncated=sum(h["truncated"] for r in rows for h in r["history"]))


if __name__ == "__main__":
    results = {"rule": evaluate("rule", None)}
    variants = ("greedy", "plain", "bare")
    for arm in ("one", "retry", "guided", "critic", "adapter", "router", *variants):
        folder = {"adapter": "adapt", "router": "router"}.get(arm, "dialogue")
        if arm in variants:
            folder = "contrast"
        path = ROOT/folder/"series"/f"{arm}.json"
        if path.exists():
            results[arm] = evaluate(arm, json.loads(path.read_text()))
    ids = json.loads((OUT/"manifest.json").read_text())["ids"]
    for arm, runs in results.items():
        for uid, turns in zip(ids, runs, strict=True):
            for turn in turns:
                turn["uid"] = uid
        print(arm, summarize(runs))
    (OUT/"replay.json").write_text(json.dumps(results, ensure_ascii=False))
