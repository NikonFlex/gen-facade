"""Локальная проверка выбора проб. Оценки ещё не выбранных вариантов в текст не попадают."""

import json
import math
import time
from pathlib import Path

ROOT = Path("outputs/gf83")
TEAM = ("Главный архитектор", "Специалист по кровле", "Дизайнер входа", "Критик")
SOLO = ("Универсальный архитектор",) * len(TEAM)
TASKS = {
    TEAM[0]: "Наметь первый вариант для обеих целей.",
    TEAM[1]: "Проверь альтернативу по скатам и водостоку.",
    TEAM[2]: "Сохрани отделку и выдели вход деревом.",
    TEAM[3]: "Исправь недобор по отзывам проверок.",
    SOLO[0]: "Улучши дом с учётом уже проверенных вариантов.",
}
MAX_TOKENS = 256
# Названия проб GF8.2 задают общие инструменты. GF8.3 может добавлять пробы между ними.
MENUS = {
    "471-h07": (
        ("Двускатная крыша и второе покрытие из дерева", "двускатная + дерево"),
        ("Двускатная · замена формы", "двускатная"),
        ("Дерево как второе покрытие", "дерево"),
        ("Двускатная · подгонка скатов и дерево у входа", "подгонка скатов + дерево"),
        ("Односкатная · замена формы", "односкатная"),
        ("Односкатная · замена формы и дерево у входа", "односкатная + дерево"),
    ),
    "471-h14": (
        ("Двускатная крыша и второе покрытие из дерева", "двускатная + дерево"),
        ("Двускатная · с доборами и дерево у входа", "двускатная с доборами + дерево"),
        ("Дерево как второе покрытие", "дерево"),
        ("Вальмовая · составная форма и дерево у входа", "составная вальма + дерево"),
        ("Вальмовая · замена формы", "вальмовая"),
        ("Вальмовая · замена формы и дерево у входа", "вальмовая + дерево"),
    ),
    "481-h05": (
        ("Двускатная крыша и второе покрытие из дерева", "двускатная + второе покрытие"),
        ("Двускатная · замена формы и дерево у входа", "двускатная + дерево"),
        ("Привязка дерева ко входу", "дерево"),
        ("Двускатная · замена формы, вставка и пояс", "двускатная + дерево с поясом"),
        ("Вальмовая · замена формы", "вальмовая"),
        ("Вальмовая · замена формы и дерево у входа", "вальмовая + дерево"),
    ),
}
POLICY = (1, 4, 6, 3)


def menu_for(key, house):
    labels = [r["label"] for r in house["trials"]]
    return [(labels.index(label), text) for label, text in MENUS[key]]


def prompt(house, menu, history, role):
    spec = house["project"]["input"]
    roof = {"hip": "вальмовая", "shed": "односкатная"}[spec["roof"]]
    entry = {"entry": "вставка", "base": "пояс"}[spec["finish"]]
    used = {h["action"] for h in history}
    options = [f"{i} {text}" for i, (_, text) in enumerate(menu, 1) if i not in used]
    feedback = [f"{h['action']} {h['label']} — {h['feedback']}" for h in history]
    return "\n".join(
        [
            f"{role}. {TASKS[role]} Дом, {roof} крыша, {entry}.",
            "Хочу другую скатную крышу и дерево вокруг входа.",
            "Проба от базы. Максимум S за просьбу, затем A за качество. Лучший сохраняется.",
            *feedback,
            "Выбери следующую пробу. Ответь одной цифрой.",
            *options,
        ]
    )


def pick(logits, count, used):
    if len(logits) != 10 or not all(math.isfinite(x) for x in logits):
        raise ValueError("Некорректные логиты")
    return max((i for i in range(1, count + 1) if i not in used), key=logits.__getitem__)


def feedback(trial):
    if trial["ok"]:
        notes = [] if trial["facts"]["belt"] else ["утрата пояса"]
        if not trial["facts"]["contrast"]:
            notes.append("слабый контраст")
        return " ".join([f"S{trial['s']:.0f} A{trial['a']:.1f}", *notes])
    missing = (trial["evidence"]["flow"] or {}).get("missingWalls")
    if missing:
        return "нет выпуска " + ",".join(map(str, missing))
    reason = trial["reason"]
    if "кровл" in reason or "Составная" in reason:
        return "форма несовместима"
    return "отказ " + reason.replace("drain-uncovered", "нет водостока")[:42]


def play(house, menu, action, role):
    index, label = menu[action - 1]
    result = feedback(house["trials"][index])
    return {"role": role, "action": action, "trial": index, "label": label, "feedback": result}


def round_of_choices(policy, entries, step):
    prompts = [prompt(h, menu, run, roles[step]) for h, menu, run, roles in entries]
    sizes = [len(ids) for ids in policy.tokenizer(policy._format_prompts(prompts))["input_ids"]]
    if max(sizes) > MAX_TOKENS:
        raise ValueError(f"Длина промпта {sizes}")
    start = time.perf_counter()
    logits = policy.logits(prompts)
    duration = time.perf_counter() - start
    for entry, text, n, values in zip(entries, prompts, sizes, logits, strict=True):
        house, menu, run, roles = entry
        action = pick(values, len(menu), [r["action"] for r in run])
        choice = play(house, menu, action, roles[step])
        run.append({**choice, "prompt": text, "logits": values, "tokens": n})
    return duration


def initialize():
    entries, traces = [], {}
    for key in MENUS:
        house = json.loads((ROOT / "rows" / f"{key}.json").read_text())
        menu = menu_for(key, house)
        traces[key] = {"rules": [play(house, menu, i, "Правила") for i in POLICY]}
        for name, roles in (("solo", SOLO), ("team", TEAM)):
            traces[key][name] = []
            entries.append((house, menu, traces[key][name], roles))
    return entries, traces


def main():
    from tools.hybrid.gf7.reference import ReferenceQwenPolicy

    entries, traces = initialize()
    out = ROOT / "agents.json"
    if out.exists():
        raise FileExistsError(out)
    start = time.perf_counter()
    policy = ReferenceQwenPolicy(threads=3)
    timings = {"load": time.perf_counter() - start, "rounds": []}
    for step in range(len(TEAM)):
        duration = round_of_choices(policy, entries, step)
        timings["rounds"].append(duration)
        data = {"timings": timings, "traces": traces}
        tmp = ROOT / "agents.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        tmp.replace(ROOT / f"step-{step + 1}.json")
        print(step + 1, duration, [run[-1]["action"] for _, _, run, _ in entries], flush=True)
    (ROOT / "step-4.json").replace(out)


if __name__ == "__main__":
    main()
