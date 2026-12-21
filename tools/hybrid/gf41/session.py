"""Детерминированное состояние и транзакция. Здесь нет эталонных ответов."""
import json

START = dict(main="plaster", accent="wood", anchor="entry", grid="casement", margin=80)
MARGINS = (20, 45, 80, 120, 180, 260)
MATERIALS = ("wood", "metal", "brick", "plaster")
FIELDS = dict(main=MATERIALS, accent=MATERIALS, anchor=("entry", "living", "kitchen"),
              grid=("none", "casement", "colonial"), margin=MARGINS)
VALID = ("ok", "ask", "refuse")


def initial():
    return [dict(START)]


def read(raw):
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def apply(state, action):
    op = action["op"]
    if op == "set":
        if len(action) < 2:
            return "нет изменений"
        for k, v in action.items():
            if k == "op":
                continue
            if k not in FIELDS or v not in FIELDS[k] or (k == "margin" and type(v) is not int):
                return f"неизвестное поле или значение {k}"
            state[k] = v
    elif op == "swap":
        state["main"], state["accent"] = state["accent"], state["main"]
    elif op in ("wider", "narrower"):
        index = MARGINS.index(state["margin"]) + (1 if op == "wider" else -1)
        if not 0 <= index < len(MARGINS):
            return "граница каталога"
        state["margin"] = MARGINS[index]
    else:
        return "неизвестное действие"
    return None


def step(stack, action):
    if not isinstance(action, dict):
        return stack, "ожидался JSON"
    op = action.get("op")
    if op != "set" and set(action) != {"op"}:
        return stack, "лишние поля"
    if op in ("ask", "refuse"):
        return stack, op
    if op == "undo":
        return (stack[:-1], "ok") if len(stack) > 1 else (stack, "нечего отменить")
    state = stack[-1].copy()
    failure = apply(state, action)
    if failure:
        return stack, failure
    if state["main"] == state["accent"]:
        return stack, "одинаковые материалы"
    if state == stack[-1]:
        return stack, "без изменения состояния"
    return [*stack, state], "ok"


def prompt(stack, utterance):
    previous = stack[-2] if len(stack) > 1 else None
    return (f"Сейчас {json.dumps(stack[-1])}\nДо последней правки {json.dumps(previous)}"
            f"\nЗапрос: {utterance}")


def feedback(stack, raw):
    next_stack, status = step(stack, read(raw))
    return f"Предложено {raw}. Проверка: {status}. Итог {json.dumps(next_stack[-1])}"
