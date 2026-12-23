"""Show distinct pairs, and the closest measured failures on plans with no pair."""

from enum import StrEnum
from itertools import combinations

from genfacade.schema import OpeningKind
from tools.hybrid.gf11 import report

BRIEF = (
    "Синтетика. В гостиной от 150 лк, в кухне и спальнях от 100 лк. "
    "Для каждой спальни не более 5 прямых лучей из 21. "
    "Ритм и выравнивание от 75% при наличии проверок, нарушений пропорций и отступов до 10%. "
    "Разные схемы отличаются числом окон или положением центра от 30 см в этих комнатах."
)
ACTIONS = {
    "seed": "Начальный шаблон", "shift": "Сдвиг окон стены",
    "remove": "Убрано окно", "split": "Два окна вместо одного",
}


class Outcome(StrEnum):
    PAIR = "pair"
    SINGLE = "single"
    NONE = "none"


def rank(s):
    return (sum(report.criteria(s).values()), min(s.living / 150, s.other / 100),
            -s.rays, -s.index)


def pick(rows):
    valid = [s for s in rows if report.passes(s)]
    pairs = report.trade_pairs(valid) or [
        (a, b) for a, b in combinations(valid, 2) if report.different(a, b)
    ]
    if pairs:
        a, b = max(pairs, key=lambda p: (p[0].windows != p[1].windows, report.distance(*p)))
        return a, b, Outcome.PAIR
    if not rows:
        return None, None, Outcome.NONE
    a = max(valid or rows, key=rank)
    others = [s for s in rows if s.index != a.index and report.different(s, a)]
    return a, max(others, key=rank, default=None), Outcome.SINGLE if valid else Outcome.NONE


def explanation(q, s):
    reasons = []
    if s.living < 150:
        reasons.append("гостиная темнее цели")
    if s.other < 100:
        reasons.append("кухня или спальня темнее цели")
    if s.rays > 5:
        reasons.append("избыточный обзор спальни")
    details = {
        "failRate": "больше 10% нарушений пропорций и отступов",
        "rhythm": "ритм выдержан менее чем в 75% проверок",
        "aligned": "выровнено менее 75% рядов",
    }
    reasons.extend(details[k] for k in report.geometry_errors(q))
    return ", ".join(reasons).capitalize()


def card(doc, s, wall):
    if s is None:
        return None
    o = doc["options"][s.index]
    q = o["result"]["quality"]
    label = ACTIONS[o["tag"]] + f" · шаблон {o['index'] + 1}"
    if o["tag"] == "shift":
        label += f" · {o['dx'] * 100:+.0f} см"
    if q["aligned"][1]:
        label += " · рядов выровнено " + "/".join(map(str, q["aligned"]))
    return dict(
        index=s.index, wall=wall, ok=report.passes(s), reason=explanation(q, s),
        action=label, windows=s.windows, living=s.living, other=s.other, rays=s.rays,
    )


def note(a, b, wall):
    if not a:
        return "Технические проверки отклонили все предложенные схемы."
    if not b:
        return "Другой измеримой схемы не нашлось."
    why = "Показана стена №" + str(wall + 1) + ". "
    if report.passes(a) and report.passes(b):
        return why + "Обе схемы выполнили задание."
    return why + "Отклонённые варианты показаны для разбора."


def changed_wall(before, after):
    changes = []
    for wall, (row, next_row) in enumerate(zip(before, after, strict=True)):
        for a, b in zip(row, next_row, strict=True):
            if a == b:
                continue
            window = a["kind"] == OpeningKind.WINDOW.value
            if not window or dict(a, t=b["t"]) != b or b["t"] < a["t"] - report.EPS:
                raise ValueError("Unmatched window or door")
            if b["t"] > a["t"] + report.EPS:
                changes.append((b["t"] - a["t"], wall))
    return max(changes)[1] if changes else None


def comparison(doc):
    options = doc["options"]
    changes = []
    pairs = zip(doc["groups"]["control"], doc["groups"]["design"], strict=True)
    for i, j in pairs:
        wall = changed_wall(options[i]["fixed"], options[j]["fixed"])
        if wall is None or not all(options[k]["result"]["ok"] for k in (i, j)):
            continue
        a, b = report.slot(doc, i), report.slot(doc, j)
        key = (report.passes(a) != report.passes(b), a.shape != b.shape, report.passes(b))
        changes.append((key, a, b, wall))
    if not changes:
        return None
    _, a, b, wall = max(changes, key=lambda x: x[0])
    note = (f"Одна схема на стене №{wall + 1}. Изменена только отметка верха окон. "
            "Сводка показывает результаты после выравнивания.")
    return dict(left=card(doc, a, wall), right=card(doc, b, wall), note=note)


def entry(doc, split):
    rows = report.entries(doc, "design")
    a, b, kind = pick(rows)
    wall = report.distance(a, b)[1] if b else 0
    return dict(
        id=doc["id"], split=split.removeprefix("level_"),
        series="level" if split.startswith("level_") else "primary",
        count=len(doc["groups"]["design"]), valid=sum(map(report.passes, rows)),
        trade=bool(report.trade_pairs([s for s in rows if report.passes(s)])),
        compare=comparison(doc) if split.startswith("level_") else None,
        kind=kind, note=note(a, b, wall), left=card(doc, a, wall), right=card(doc, b, wall),
    )


def add_visibility(house, dense):
    if dense["id"] != house["id"]:
        raise ValueError("Wrong house")
    cards = [house["left"], house["right"]]
    if house["compare"]:
        cards.append(house["compare"]["right"])
    for displayed in cards:
        if displayed:
            displayed["denseRays"] = max(dense["rays"][str(displayed["index"])].values(), default=0)


def main():
    data = report.read("results")
    houses = []
    for split in report.SPLITS:
        for doc in report.load(split):
            row = entry(doc, split)
            expected = data[split]["ids"][row["id"]]["design"]
            is_pair = row["kind"] is Outcome.PAIR
            if expected["pair"] != is_pair or row["valid"] != expected["valid"]:
                raise ValueError(row["id"])
            if row["series"] == "level":
                add_visibility(row, report.read("visibility/" + doc["id"]))
            houses.append(row)
    houses.sort(key=lambda r: (
        not r["trade"], r["kind"] is not Outcome.PAIR, r["kind"] is Outcome.NONE,
        not r["compare"], -r["valid"],
    ))
    report.store("selected", dict(brief=BRIEF, houses=houses))


if __name__ == "__main__":
    main()
