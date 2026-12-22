"""Локальный вывод по закрытому меню. Эталон хранится отдельно от текстов."""

import json
import math
import os
import random
import sys
from enum import Enum
from pathlib import Path

OUT = Path("outputs/gf85")
ROLES = ("Главный архитектор", "Геометрист", "Дизайнер", "Эксперт")
FAMILIES = ("скатная крыша и дерево", "Falu Red и дерево", "свет и японский сад")
REQUESTS = (
    (
        (
            "Смените тип крыши на другой со скатами",
            "Хочу новую форму скатной кровли",
            "Нужна крыша со скатами другого типа",
            "Силуэт сверху хочу изменить, нужны скаты другой формы",
            "Подберите иной вид скатной крыши",
            "Сад меня устраивает, смените форму крыши на другую скатную",
        ),
        (
            "а вход обшейте деревом",
            "у двери добавьте дерево",
            "оформите вход древесиной",
            "вокруг входа нужна деревянная вставка",
            "и деревянную полосу вокруг двери",
        ),
    ),
    (
        (
            "Хочу палитру Falu Red",
            "Перекрасьте дом в шведский красный",
            "Мне близок фалунский красный для фасада",
            "Сделайте стены как у красного шведского домика",
            "Нравится оттенок фалу, красный",
            "Крыша хороша, подберите цвета Falu Red",
        ),
        (
            "а вокруг двери хочу дерево",
            "с деревянной полосой у входа",
            "и выделите вход древесиной",
            "оформите дверь по периметру деревом",
            "у входа сделайте деревянную вставку",
        ),
    ),
    (
        (
            "Разбейте японский сад",
            "Нужен сад в японском стиле",
            "Участок оформите в духе Японии",
            "Во дворе хочу уголок в японском стиле",
            "Сделайте сад как в Киото",
            "Цвет дома устраивает, сад хочу японский",
        ),
        (
            "добавьте 5% света самой тёмной гостиной",
            "и на 5% больше света в самой тёмной гостиной",
            "худшую по свету гостиную сделайте светлее на 5%",
            "освещённость самой тёмной гостиной поднимите на 5%",
            "и поднимите минимум света в гостиных на пять процентов",
        ),
    ),
)


def jobs():
    rng = random.Random(782)  # noqa: S311
    pairs = []
    for family, (left, right) in enumerate(REQUESTS, 1):
        texts = [f"{a}, {b}." for a in left for b in right]
        rng.shuffle(texts)
        pairs.extend((f"h{i:02}", t, family) for i, t in enumerate(texts, 1))
    rng.shuffle(pairs)
    rows, gold = [], {}
    for i, (house, text, target) in enumerate(pairs, 1):
        key = f"j{i:02}"
        rows.append(dict(id=key, house=house, text=text))
        gold[key] = target
    return rows, gold


def choose(logits, allowed):
    if not allowed or not all(math.isfinite(x) for x in logits):
        raise ValueError("Invalid decision")
    return max(allowed, key=logits.__getitem__)


def question(job, team, *, family=None, options=None, history="", description=""):
    role = 0 if family is None else 3 if history else 2 if family == 2 else 1
    actor = ROLES[role] if team else "Архитектор"
    if family is None:
        menu = dict(enumerate(FAMILIES, 1))
        task = "Выбери смысл просьбы"
    else:
        menu = options
        task = "Выбери доработку с учётом проверки" if history else "Выбери вариант для обеих целей"
    labels = "\n".join(f"{n} {name}" for n, name in menu.items())
    return f"{actor}. {task}. {job['text']} {description} {history}\n{labels}\nОтветь одной цифрой."


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n")
    tmp.replace(path)


def inference(requests, path):
    from tools.hybrid.gf6 import qwen

    class Model(qwen.QwenPolicy):
        def _format_prompts(self, prompts):
            return [
                self.tokenizer.apply_chat_template(
                    [dict(role="user", content=p)],
                    tokenize=False,
                    add_generation_prompt=True,
                    enable_thinking=False,
                )
                for p in prompts
            ]

    tok, model = qwen._load_local_components(str(Path(os.environ["GF85_MEM"]) / "qwen"))
    policy = Model(threads=int(os.getenv("GF85_THREADS", "3")), tokenizer=tok, model=model.float())
    rows = json.loads(path.read_text()) if path.exists() else {}
    for key, row in rows.items():
        if requests[key] != row["input"] or row["pick"] != choose(
            row["logits"], row["input"]["allowed"]
        ):
            raise ValueError(f"Stale decision {key}")
    keys = [k for k in requests if k not in rows]
    keys.sort(key=lambda k: len(requests[k]["prompt"]))
    for offset in range(0, len(keys), 10):
        batch = keys[offset : offset + 10]
        prompts = [requests[key]["prompt"] for key in batch]
        sizes = [len(t) for t in tok(policy._format_prompts(prompts))["input_ids"]]
        if max(sizes) > 256:
            raise ValueError("Token limit")
        for key, logits, tokens in zip(batch, policy.logits(prompts), sizes, strict=True):
            inp = requests[key]
            rows[key] = dict(
                input=inp, tokens=tokens, logits=logits, pick=choose(logits, inp["allowed"])
            )
        save(path, rows)
        print(path.name, len(rows), flush=True)


def routes():
    texts, gold = jobs()
    save(OUT / "jobs.json", texts)
    save(OUT / "gold.json", gold)
    return {
        f"{j['id']}-{mode}": dict(prompt=question(j, bool(i)), allowed=[1, 2, 3])
        for j in texts
        for i, mode in enumerate(("solo", "team"))
    }


MENU = json.loads(Path(__file__).with_name("menu.json").read_text())


class Finish(Enum):
    BELT = "base"
    ENTRY = "entry"
    PLAIN = "plain"
    WINGS = "wings"


ROOFS = dict(flat="плоская", gable="двускатная", hip="вальмовая", shed="односкатная")


def follow(job, team, project, family, previous=None, feedback=""):
    spec = project["input"]
    description = f"Крыша {ROOFS[spec['roof']]}."
    if spec["finish"] == Finish.BELT.value:
        description += " Сохранить пояс."
    options = dict(enumerate(MENU[family - 1], 1))
    history = f"Проба {options.pop(previous)}. {feedback}" if previous else ""
    prompt = question(
        job, team, family=family, options=options, description=description, history=history
    )
    return dict(prompt=prompt, allowed=list(options))


def load(name):
    return json.loads((OUT / name).read_text())


def prepare(stage):
    if stage == 1:
        return routes()
    first = load("round1.json")
    second = load("round2.json") if stage == 3 else {}
    requests = {}
    for j in load("jobs.json"):
        house = j["house"]
        project = load(f"houses/{house}/project.json")
        for idx, mode in enumerate(("solo", "team")):
            key = f"{j['id']}-{mode}"
            family = first[key]["pick"]
            previous, feedback = None, ""
            if stage == 3:
                previous = second[key]["pick"]
                t = load(f"rows/{house}.json")["groups"][family - 1][previous]
                feedback = t["feedback"]
            requests[key] = follow(j, bool(idx), project, family, previous, feedback)
    return requests


if __name__ == "__main__":
    stage = int(sys.argv[1])
    inference(prepare(stage), OUT / f"round{stage}.json")
