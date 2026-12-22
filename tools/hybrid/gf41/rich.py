"""Контрастные синтетические команды. Не читает размеченные диалоги."""
import json
import random
import sys
from pathlib import Path

from tools.hybrid.gf41 import adapt, dialogue, session

MATERIAL = {"wood": "деревом", "metal": "металлом", "brick": "кирпичом",
            "plaster": "штукатуркой"}
ROOM = {"entry": "входа", "living": "гостиной", "kitchen": "кухни"}
GRID = {"casement": ["лишь вертикальные стойки", "деления по вертикали"],
        "colonial": ["клетчатый рисунок", "переплёт сеточкой"],
        "none": ["стекло целиком без линий", "никаких делений"]}
VERBS = {
    "wider": ["Пусть вставка станет шире", "Прибавь шаг к отступу", "Расширь эту отделку",
              "Полоску сделай чуть побольше", "Отступ нужно увеличить"],
    "narrower": ["Убавь отступ", "Сделай узкую полосу, на шаг меньше",
                 "Хочу немного сузить выделение", "Ширину акцента уменьши", "Отступ сократи"],
    "swap": ["Облицовки фона и акцента надо поменять местами", "Материалы обменяй",
             "Фон станет акцентом и наоборот", "Пусть отделка стен и вставки поменяются ролями"],
    "undo": ["Верни как было раньше", "Хочу отменить последнюю операцию",
             "Передумал, вернись назад", "Последнее изменение откати", "Давай прошлый вариант"],
    "refuse": ["Расширь окно", "Мне нужна другая крыша", "Нарасти этаж",
               "Входную дверь сдвинь", "Высоту цоколя поменяй", "Сделай ещё одно окно"],
    "ask": ["Не могу решить, что выбрать", "Подчеркни другой проём, не знаю какой",
            "Дай два разных отступа одновременно", "Одновременно сетку и цельное стекло"],
}


def clause(k, v, pick):
    if k == "main":
        return pick(["стены отделай ", "дом полностью покрой ", "фон облицуй "])+MATERIAL[v]
    if k == "accent":
        return pick(["вставку выполни ", "акцент покрой ", "выдели полосу "])+MATERIAL[v]
    if k == "anchor":
        return pick(["акцент у ", "полосу перемести в зону ", "выделение возле "])+ROOM[v]
    if k == "grid":
        return pick(["в окнах ", "для рам нужны "])+pick(GRID[v])
    return pick([f"отступ по {v} см", f"с краёв по {v} сантиметров"])


def examples(seed, count):
    rng = random.Random(seed)  # noqa: S311
    pick = rng.choice
    rows = []
    while len(rows) < count:
        a, b = rng.sample(session.MATERIALS, 2)
        state = dict(main=a, accent=b, **{k: pick(session.FIELDS[k])
                                         for k in ("anchor", "margin", "grid")})
        stack = session.initial()+[state]
        op = pick([*VERBS, "refuse", "ask"]+["set"]*12)
        action = dict(op=op)
        if op == "set":
            parts = []
            for key in rng.sample(list(session.FIELDS), pick([1, 1, 2, 2, 3])):
                value = pick([v for v in session.FIELDS[key] if v != state[key]])
                action[key] = value
                parts.append(clause(key, value, pick))
            phrase = pick([", ", " и ", ". "]).join(parts)
            phrase += pick(["", "", ", сами окна не двигай", ". Остальное оставь"])
        else:
            phrase = pick(VERBS[op])
            x, y = rng.sample(session.MATERIALS, 2)
            if op == "ask" and rng.random() < .5:
                phrase = f"Покрыть стену {MATERIAL[x]} или {MATERIAL[y]}? Ещё думаю"
            if op == "refuse" and rng.random() < .6:
                phrase += " и "+clause("main", x, pick)
            if op == "undo" and state == session.START:
                continue
        phrase = pick(["Хочу вот что. ", "", "Пожалуйста, ", "Ладно, ", "А теперь "])+phrase+"."
        if session.step(stack, action)[1] in session.VALID:
            rows.append((stack, phrase, action))
    return rows


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    actor = Actor()
    adapt.train(actor, folder, generator=examples)
    dialogue.run(actor, dialogue.DEV, folder/"demo", "adapter")
    for name in ("turns", "challenge"):
        prompts = json.loads(dialogue.SOURCE.with_name(f"{name}.json").read_text())
        dialogue.run(actor, prompts, folder/name, "adapter")
