"""Audit decision sequences and export an interactive replay of the actual engine."""

from statistics import mean

import numpy

from . import experiment
from .pilot import EPS, OUT, STEPS, Run, atomic, choose, decision, read

LABELS = {
    "agent": "Qwen с обратной связью",
    "blind": "Qwen без результатов",
    "rules": "Адаптивные правила",
    "net": "Малая нейросеть",
    "greedy": "Жадный порядок",
}
WHY = {
    "light": "Расширение может дать больше света в гостиной.",
    "privacy": "Сдвиг меняет прямую видимость спальни с улицы.",
    "move": "Сдвиг может вывести окно гостиной из тени.",
}


def paired(left, right):
    delta = numpy.asarray(left) - numpy.asarray(right)
    samples = numpy.random.default_rng(782).choice(delta, size=(10000, len(delta))).mean(axis=1)
    return dict(
        diff=float(delta.mean()),
        interval=numpy.quantile(samples, [0.025, 0.975]).tolist(),
        wins=int(sum(delta > EPS)),
        ties=int(sum(abs(delta) <= EPS)),
        losses=int(sum(delta < -EPS)),
    )


def audit(base, history, method, order):
    run = Run(base)
    if len(history) != STEPS:
        raise ValueError("Wrong number of checks")
    for idx, step in enumerate(history):
        if method in ("agent", "blind"):
            if run.prompt(method == "blind") != step["prompt"]:
                raise ValueError("Observation mismatch")
            expected = choose(step["logits"], run.used)
        else:
            expected = decision(run) if order is None else order[idx]
        if step["action"] != expected:
            raise ValueError("Decision mismatch")
        keep = {k: v for k, v in step.items() if k in {"ok", "result", "project", "reason", "menu"}}
        run.observe(expected, keep)
        if any(run.history[-1][k] != step[k] for k in ("value", "accepted", "score")):
            raise ValueError("Replay mismatch")
    return run


def frame(step, best, menu):
    a = step["action"]
    m = menu[a]
    if step["ok"]:
        result = step["result"]
        feedback = f"Свет — {result['living']:.1f} лк. Лучей обзора — {result['privateRays']}."
        feedback += (
            " Вариант сохранён." if step["accepted"] else " Выигрыша нет, оставлен предыдущий."
        )
    else:
        feedback = f"Отклонено — {step['reason']}. Состояние сохранено."
    why = "privacy" if 3 <= a <= 6 else "move" if a in (7, 8) else "light"
    return dict(
        action=a,
        label=m["label"],
        reason=WHY[why] + f" Комнаты {m['room'] or '—'}.",
        accepted=step["accepted"],
        ok=step["ok"],
        feedback=feedback,
        lux=best["living"],
        rays=best["privateRays"],
        score=step["score"],
        project=step.get("project"),
    )


def frames(base, steps):
    current = base
    rows = []
    for s in steps:
        if s["accepted"]:
            current = s
        rows.append(frame(s, current["result"], base["menu"]))
    return rows


def summary(rows):
    final = [r.current["result"] for r in rows]
    base = [r.base["result"] for r in rows]
    lux = [n["living"] - b["living"] for n, b in zip(final, base, strict=True)]
    rays = [b["privateRays"] - n["privateRays"] for n, b in zip(final, base, strict=True)]
    return dict(
        mean=mean(r.score for r in rows),
        improved=sum(r.score > EPS for r in rows),
        both=sum(x > 1e-8 and y > 0 for x, y in zip(lux, rays, strict=True)),
        lux=mean(lux),
        rays=mean(rays),
        accepted=sum(len(r.path) for r in rows),
        composed=sum(len(r.path) > 1 for r in rows),
        rejected=sum(not s["ok"] for r in rows for s in r.history),
        controls=len({tuple(r.used) for r in rows}),
        curve=[mean(r.history[i]["score"] for r in rows) for i in range(STEPS)],
    )


def validate(home):
    name = home["id"] + ".json"
    planned = read(OUT / "planned" / name)
    data = read(OUT / "traces" / name)
    if data["base"] != planned["base"] or data["id"] != home["id"]:
        raise ValueError("Base mismatch")
    runs = {n: audit(data["base"], data["runs"][n], n, planned["orders"].get(n)) for n in LABELS}
    if runs["agent"].used[0] != runs["blind"].used[0]:
        raise ValueError("Not a common first decision")
    return runs, data


def house(home, runs):
    from pathlib import Path

    b = runs["agent"].base
    meta = read(Path(home["dir"]) / "card.json")
    return dict(
        id=home["id"],
        title=meta["label"] + " · " + meta["scheme"],
        base=dict(
            lux=b["result"]["living"],
            rays=b["result"]["privateRays"],
            score=0,
            project=b["project"],
        ),
        runs={n: frames(b, r.history) for n, r in runs.items()},
    )


def analyze(homes):
    checked = [validate(h) for h in homes]
    rows = {n: [r[n] for r, _ in checked] for n in LABELS}
    scores = {n: [r.score for r in series] for n, series in rows.items()}
    changes = [
        sum(r["agent"].used[i] != r["blind"].used[i] for r, _ in checked) for i in range(STEPS)
    ]
    out = dict(
        count=len(homes),
        near=sum(h["distance"] <= 0.05 + 1e-12 for h in homes),
        methods={n: summary(series) for n, series in rows.items()},
        comparisons={n: paired(scores["agent"], s) for n, s in scores.items() if n != "agent"},
        changes=changes,
        inference=sum(sum(d["inference"]) for _, d in checked),
        engine_calls=sum(d["calls"] for _, d in checked),
        seconds=sum(d["seconds"] for _, d in checked),
    )
    cases = [house(h, r) for h, (r, _) in zip(homes, checked, strict=True)]
    return out, cases


def main():
    experiment.verify()
    test = read(OUT / "index.json")["test"]
    count = sum((OUT / "traces" / (h["id"] + ".json")).is_file() for h in test)
    if count not in (experiment.PRIMARY, 48):
        raise ValueError("Incomplete panel")
    for size in sorted({experiment.PRIMARY, count}):
        report, cases = analyze(test[:size])
        atomic(OUT / f"results-{size}.json", report)
    methods = [dict(id=n, label=label, **report["methods"][n]) for n, label in LABELS.items()]
    text = (
        f"{count} домов, три проверки на метод. На втором шаге ответ движка изменил выбор "
        f"Qwen в {report['changes'][1]} случаях. Все размеры отсчитываются от исходника. "
        "Показаны сохранённые решения, пояснения к операциям составлены по типу правки."
    )
    atomic(OUT / "web/data.json", dict(summary=text, methods=methods, houses=cases))


if __name__ == "__main__":
    main()
