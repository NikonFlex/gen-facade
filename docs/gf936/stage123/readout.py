"""Декодирование выгрузок, проверка повтора и сводка по плану gf935."""

import json
import sys
from pathlib import Path
from statistics import mean


def check(answer, key):
    person = answer["id"]
    version, order = key[person]["version"], key[person]["order"]
    if answer["version"] != version or answer["index"] != 18 or len(answer["answers"]) != 18:
        raise ValueError(f"{person}: номер, версия или число ответов")
    same = None
    votes = {}
    repeat = []
    for (house, kind, net), item in zip(order, answer["answers"], strict=True):
        if len(item) != 3 or any(
            type(v) is not int or v not in range(n) for v, n in zip(item, [2, 2, 4], strict=True)
        ):
            raise ValueError("Ответ за пределами шкалы")
        if kind == "same":
            same = item[0] == item[1] and item[2] == 2
            continue
        choice = item[2]
        point = float(net == choice) if choice < 2 else 0.5 if choice == 2 else None
        if kind == "reverse":
            prior = votes[house][0]
            repeat.append(None if prior is None or point is None else point == prior)
        elif kind == "main":
            votes[house] = (point, item[net] == 0, item[1 - net] == 0)
        else:
            raise ValueError("Неизвестный тип показа")
    if same is None or len(votes) != 15 or len(repeat) != 2:
        raise ValueError("Нарушена схема показов")
    return votes, dict(same=same, repeat=repeat, minutes=round(answer["ms"] / 60000, 2))


def group(votes):
    by_house = {h: [p[h] for p in votes] for h in votes[0]}
    all_votes = [row for house in by_house.values() for row in house]
    valid = [[r[0] for r in house if r[0] is not None] for house in by_house.values()]
    return dict(
        people=len(votes),
        houses=len(by_house),
        score=mean(mean(v) for v in valid if v) if any(valid) else None,
        missing_houses=sum(not v for v in valid),
        lower=mean(0 if x is None else x for x, _, _ in all_votes),
        upper=mean(1 if x is None else x for x, _, _ in all_votes),
        ties=sum(x == 0.5 for x, _, _ in all_votes),
        skip=sum(x is None for x, _, _ in all_votes),
        net_ok=mean(a for _, a, _ in all_votes),
        control_ok=mean(b for _, _, b in all_votes),
        reject_both=mean(not a and not b for _, a, b in all_votes),
    )


def collect(key, folder):
    people = {}
    diagnostics = {}
    for path in sorted(folder.glob("*.json")):
        answer = json.loads(path.read_text())
        person = answer["id"]
        if person in people:
            raise ValueError("Повторная выгрузка " + person)
        people[person], diagnostics[person] = check(answer, key)
    if set(people) != set(key):
        raise ValueError("Основной разбор требует все 10 анкет")
    report = {}
    for role in ["architect", "viewer"]:
        members = [v for p, v in people.items() if key[p]["group"] == role]
        if len(members) != 5:
            raise ValueError("Состав группы")
        report[role] = group(members)
    if len(people) != 10:
        raise ValueError("Размер панели")
    report["all"] = group(list(people.values()))
    report["diagnostics"] = diagnostics
    return report


if __name__ == "__main__":
    print(
        json.dumps(collect(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])), indent=2)
    )
