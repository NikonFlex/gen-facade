"""Пересчёт по runs.json парного опыта. Проверяются заявки, без оценки сходства."""

import hashlib
import json
import sys
from pathlib import Path

import audit_lit


def digest(value):
    content = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()


def verify_runs(raw):
    pairs = raw["data"]
    expected = {(h, p, d) for h in "ABC" for p in range(1, 25) for d in range(5)}
    actual = [(r["house"], r["id"], r["density"]) for r in pairs]
    if set(actual) != expected or len(actual) != len(expected):
        raise ValueError("Повтор или пропуск пары")
    profiles = {p["id"]: p["items"] for p in raw["profiles"]}
    candidates = {
        int(r["id"]): list(map(int, r["items"].split(",")))
        for r in audit_lit.table(audit_lit.GF / "style-literature.tsv")
    }
    if profiles != candidates:
        raise ValueError("Изменились номера заявки")
    for pair in pairs:
        fixed = raw["houses"][pair["house"]]["fixed"]
        for run in (pair["g"], pair["f"]):
            if run["windows"] != digest(fixed):
                raise ValueError("Смещение проёмов")
            actual_ids = {item["id"] for item in run["log"] if item["status"] == "applied"}
            if actual_ids != set(run["ids"]) or not actual_ids <= set(profiles[pair["id"]]):
                raise ValueError("Недостоверный журнал")
    return profiles


def measure(raw):
    profiles = verify_runs(raw)
    support = {
        int(r["id"]): {int(n) for n in r["direct"].split(",")} for r in audit_lit.directions()
    }
    totals = []
    for h in "ABC":
        cases = [r for r in raw["data"] if r["house"] == h and r["density"] == 4]
        edges = [r for r in cases if 110 in profiles[r["id"]]]
        changed = sum(set(r["g"]["ids"]) != set(r["f"]["ids"]) for r in cases)
        print(
            h,
            "замен набора",
            changed,
            len(cases),
            "свес №110",
            [sum(110 in r[k]["ids"] for r in edges) for k in ("g", "f")],
            len(edges),
        )
        totals.extend(matches(cases, support))
    return totals


def matches(cases, support):
    for r in cases:
        if r["id"] not in support:
            continue
        for key, roof in [("g", "gable"), ("f", "flat")]:
            applied = sorted(support[r["id"]].intersection(r[key]["ids"]))
            yield dict(
                house=r["house"],
                roof=roof,
                profile=r["id"],
                applied_direct=",".join(map(str, applied)) or "-",
            )


def main():
    raw = json.loads(Path(sys.argv[1]).read_text())
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else audit_lit.HERE
    totals = measure(raw)
    audit_lit.write(output, "paired-support", totals)
    print(
        "Есть прямо описанная деталь", sum(r["applied_direct"] != "-" for r in totals), len(totals)
    )
    raw["houses"]["A"]["fixed"][0][0]["u"] += 0.001
    try:
        verify_runs(raw)
    except ValueError as exc:
        if str(exc) != "Смещение проёмов":
            raise
        print("Контроль 1 мм пойман")
    else:
        raise ValueError("Принята подмена")


if __name__ == "__main__":
    main()
