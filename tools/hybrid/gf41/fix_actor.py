"""Модель выбирает атомарный инструмент. Исполнитель возвращает лишь диагностику."""
import json
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, session

SOURCE = Path(__file__).with_name("repairs.json")
SYSTEM = """Ты исправляешь векторный фасад. Выбери один инструмент для всей исходной
сцены по сообщению проверки. Только JSON {"id":номер}. Сохраняй все проёмы и размеры,
не трогай исправные участки. При равной пригодности предпочитай меньший сдвиг.
Если проверка уже пройдена, повтори успешный номер. Каждая проба выполняется с нуля."""


def choose(raw, n):
    action = session.read(raw)
    if isinstance(action, dict) and set(action) == {"id"}:
        k = action["id"]
        if type(k) is int and 1 <= k <= n:
            return k
    return None


def question(case, history, arm):
    options = [f"{i}. {label}" for i, label in enumerate(case["options"], 1)]
    parts = [case["prompt"], *options]
    if arm != "retry":
        for element in history if arm == "history" else history[-1:]:
            parts.append(f'Проба {element["id"]} → {element["feedback"]}')
    return "\n".join(parts)


def run(actor, cases, folder):
    records = {}
    for arm in ("history", "last", "retry"):
        histories = [[] for _ in cases]
        for j in range(3):
            for start in range(0, len(cases), 4):
                group = cases[start:start+4]
                queries = [question(c, histories[i], arm) for i, c in enumerate(group, start)]
                answers = dialogue.generate(actor, queries, 86000+start+j*100, SYSTEM, 32)
                for i, answer in enumerate(answers, start):
                    case = cases[i]
                    key = choose(answer["raw"], len(case["options"]))
                    feedback = case["feedback"][key-1] if key else "Недопустимый номер."
                    histories[i].append(dict(**answer, id=key, feedback=feedback))
        records[arm] = histories
        (folder/"choices.json").write_text(json.dumps(records, ensure_ascii=False))
    return records


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    run(Actor(), json.loads(SOURCE.read_text()), folder)
