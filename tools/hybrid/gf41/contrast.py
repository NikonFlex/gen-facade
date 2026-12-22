"""Абляция языка ответа, декодирования и накопленных ошибок."""
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, session

PLAIN = """Переведи последнее пожелание заказчика в одну строку команд редактора.
Смотри на смысл, учитывай отрицания. Выбери один из вариантов:
1. Если заказчик просит поменять сам проём, его размер, число проёмов, этажи или кровлю,
напиши ЗАПРЕТ. Отделка у проёма и рисунок рам разрешены. Запрет важнее отделки.
2. Если заказчик сомневается, не назвал точный вариант или противоречит себе — ВОПРОС.
3. Для отмены — НАЗАД. Для обмена двух материалов — ОБМЕН. Изменить ширину
вставки на ступень — ШИРЕ или УЖЕ.
4. Иначе напиши только новые свойства через пробел. Справочник:
фон=штукатурка/дерево/металл/кирпич
полоса=штукатурка/дерево/металл/кирпич
место=вход/гостиная/кухня
рамки=сетка/вертикали/стекло
отступ=20/45/80/120/180/260
Примеры разных ответов:
«Укрась кухонное окно деревом» → место=кухня полоса=дерево
«Основной материал кирпич, рамки без линий» → фон=кирпич рамки=стекло
«Материалы не трогай, передвинь выделение к гостиной» → место=гостиная
«Верни как было» → НАЗАД
«Покрась рамы и увеличь дверь» → ЗАПРЕТ
«Мне выбрать дерево или металл?» → ВОПРОС
Без кавычек, объяснений и знаков препинания."""
OPS = dict(запрет="refuse", вопрос="ask", назад="undo", обмен="swap", шире="wider", уже="narrower")
KEYS = dict(фон="main", полоса="accent", место="anchor", рамки="grid", отступ="margin")
VALUES = dict(штукатурка="plaster", дерево="wood", металл="metal", кирпич="brick",
              вход="entry", гостиная="living", кухня="kitchen", сетка="colonial",
              вертикали="casement", стекло="none")
WORDS = {v: k for table in (KEYS, VALUES) for k, v in table.items()}


def parse(raw):
    text = raw.strip().lower()
    if text in OPS:
        return dict(op=OPS[text])
    result = dict(op="set")
    for item in text.split():
        name, _, value = item.partition("=")
        key = KEYS.get(name)
        if not key or key in result:
            return None
        result[key] = int(value) if value in ("20", "45", "80", "120", "180", "260") else (
            VALUES.get(value))
    return result


def describe(state):
    return " ".join(f"{WORDS[k]}={WORDS.get(v,v)}" for k, v in state.items())


def batch(actor, texts, stacks, seed, arm):
    if arm == "greedy":
        questions = [session.prompt(s, t) for s, t in zip(stacks, texts, strict=True)]
        return [[r] for r in dialogue.generate(actor, questions, seed, sample=False)]
    q = []
    for s, t in zip(stacks, texts, strict=True):
        prefix = "" if arm == "bare" else f"Текущая отделка: {describe(s[-1])}\n"
        q.append(f"{prefix}Пожелание: «{t}» →")
    raw = dialogue.generate(actor, q, seed, PLAIN, 64, sample=False)
    return [[r, dict(raw=json.dumps(parse(r["raw"])), completion=0,
                     truncated=False, compiled=True)] for r in raw]


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor
    folder = Path(sys.argv[1])
    actor = Actor()
    for arm in ("greedy", "plain", "bare"):
        dialogue.run(actor, dialogue.DEV, folder/"demo", arm)
        dialogue.run(actor, json.loads(dialogue.SOURCE.read_text()), folder, arm)
