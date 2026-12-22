"""Два коротких запроса. Решение и заполнение полей разделены."""
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, session

ROUTE = """Классифицируй новую просьбу. Верни одно слово из списка.
refuse — меняет окно или дверь как проём, размеры проёмов, число этажей, крышу или другой
недоступный параметр. Даже когда есть и разрешённая часть. Отделка и переплёт разрешены.
ask — взаимоисключающие условия или надо уточнить выбор.
undo — отменить последнее действие, вернуть предыдущее состояние.
swap — только обменять фон и вставку местами.
wider — на шаг шире полоса. narrower — на шаг уже полоса.
set — указаны новые свойства отделки, место акцента, отступ или переплёт.
Упоминание окна само по себе разрешено. Учитывай отрицания. Одно слово без JSON."""
FIELDS = """Переведи запрос в JSON. Допустимые ключи и значения
main — материал фона, accent — материал вставки. Каждый из plaster штукатурка,
brick кирпич, metal металл, wood дерево.
anchor — entry вход, living гостиная, kitchen кухня. Речь об отделке у проёма.
grid — none цельное стекло, casement только вертикали, colonial сетка.
margin — отступ с каждой стороны в сантиметрах из 20,45,80,120,180,260.
Верни только явно заказанные свойства. Остальные ключи пропусти.
Пример для фразы «Основа из металла, проём гостиной выделить»:
{"main":"metal","anchor":"living"}"""


def batch(actor, questions, stacks, seed):
    prompts = [session.prompt(s, t) for s, t in zip(stacks, questions, strict=True)]
    routes = dialogue.generate(actor, prompts, seed, ROUTE, 12, sample=False)
    subset = [i for i, r in enumerate(routes) if r["raw"].strip() == "set"]
    slots = {}
    if subset:
        fields = dialogue.generate(actor, [prompts[i] for i in subset], seed+1, FIELDS,
                                   sample=False)
        slots = dict(zip(subset, fields, strict=True))
    result = []
    for i, r in enumerate(routes):
        op = r["raw"].strip()
        history = [r]
        action = {"op": op}
        if i in slots:
            history.append(slots[i])
            payload = session.read(slots[i]["raw"])
            if isinstance(payload, dict) and "op" not in payload:
                action.update(payload)
        history.append(dict(raw=json.dumps(action), completion=0, truncated=False, compiled=True))
        result.append(history)
    return result


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor
    folder = Path(sys.argv[1])
    actor = Actor()
    for path, scripts in [(folder/"demo", dialogue.DEV),
                          (folder, json.loads(dialogue.SOURCE.read_text()))]:
        dialogue.run(actor, scripts, path, "router")
