"""Score immutable joint traces, with the original house as a possible fallback."""

from collections import Counter
from statistics import mean

import numpy

from tools.hybrid.gf9 import policy

METHODS = {"rule": "Правило", "net": "Нейросеть", "hybrid": "Гибрид"}
CONTROL = "shuffled"
FINISH = {
    "plaster": "светлая штукатурка и тёмные рамы",
    "brick": "красный кирпич и светлые рамы",
    "wood": "дерево тёплого оттенка и светлые рамы",
}
MATERIAL = {"plaster": "Штукатурка", "brick": "Кирпич", "wood": "Дерево"}


def phrase(job):
    lock = "Окна других комнат не менять." if job["locked"] else (
        "Изменения окон других комнат покажите для согласования."
    )
    return (
        f"В самой тёмной гостиной нужно на {job['goal']}% больше света. "
        f"Со стороны входа — {FINISH[job['material']]}. "
        "Покрытие должно занимать хотя бы половину видимой стены, рамы выделяться. "
        + lock
    )


def describe(action, result):
    if action is None:
        return "Исходный дом"
    info = [MATERIAL[action["material"]], f"палитра №{action['theme']}"]
    if action["dw"]:
        info.append(f"ширина +{action['dw']} см")
    if action["up"]:
        info.append(f"верх +{action['up']} см")
    if result["ok"]:
        info.append(f"изменено окон {result['windows']}")
    elif action["scope"]:
        info.append("со связанными окнами")
    return " · ".join(info)


def metrics(base, result, job):
    light = policy.gain_score(base["lux"], result["lux"], job["goal"])
    finish = result["finish"][job["material"]]
    return dict(s=(light + finish) / 2, finish=finish, light=light)


def proposal(base, job, action, result):
    facts = metrics(base, result, job)
    dim = 0 if action is None else action["dw"] + action["up"]
    return dict(
        **facts, a=result["a"], lux=result["lux"], outside=len(result["outside"]),
        gain=100 * (result["lux"] / base["lux"] - 1), action=describe(action, result),
        windows=result["windows"], size=dim, hash=result["hash"], raw=action,
        material=result["material"], share=result["mainShare"], contrast=result["contrast"],
        private=result["privateRays"], flags=result["flags"],
    )


def utility(p):
    return p["s"], p["a"], -p["outside"], -p["windows"], -p["size"]


def check_result(base, result, job):
    if job["locked"] and result["outside"]:
        raise ValueError("Lock violated")
    if result["privateRays"] > base["privateRays"]:
        raise ValueError("Privacy regressed")
    for old, new in zip(base["flags"], result["flags"], strict=True):
        if new is False and old is not False:
            raise ValueError("New recommendation failure")


def pick(base, job, actions, trace):
    policy.validate(actions, job)
    if not 1 <= len(trace) <= policy.BUDGET:
        raise ValueError("Unexpected trace length")
    best = proposal(base, job, None, base)
    history, errors, first = [], [], False
    for i, r in enumerate(trace):
        if best["s"] == 100:
            raise ValueError("Attempt after success")
        if not r["ok"]:
            errors.append(r["reason"])
            history.append(f"{describe(actions[i], r)}. Отказ — {r['reason']}")
            continue
        check_result(base, r, job)
        p = proposal(base, job, actions[i], r)
        history.append(f"{p['action']}. Свет {p['gain']:+.1f}%, отделка {p['finish']:.1f}%.")
        first = first or (i == 0 and p["s"] == 100)
        best = max(best, p, key=utility)
    if len(trace) < policy.BUDGET and best["s"] != 100:
        raise ValueError("Unexpected early stop")
    return dict(best, first=first, attempts=history, refusals=errors)


def collect(doc, plans, records):
    if doc["id"] != records["id"]:
        raise ValueError("Wrong house")
    out = []
    for i, (job, plan, traces) in enumerate(
        zip(policy.requests(), plans, records["traces"], strict=True), 1
    ):
        if job != plan["job"]:
            raise ValueError("Order changed")
        base = doc["base"]
        src = proposal(base, job, None, base)
        methods = {"base": dict(src, attempts=[])}
        for name in (*METHODS, CONTROL):
            methods[name] = pick(base, job, plan["methods"][name], traces[name])
        out.append(dict(id=f"{doc['id']}/{i}", request=phrase(job), **job, methods=methods))
    return out


def summarize(jobs, name, label=None):
    rows = [j["methods"][name] for j in jobs]
    success = [r for r in rows if r["s"] == 100]
    refused = Counter(e for r in rows for e in r["refusals"])
    return dict(
        key=name, label=label if label is not None else METHODS[name],
        full=len(success), total=len(rows),
        first=sum(r["first"] for r in rows), calls=sum(len(r["attempts"]) for r in rows),
        consent=sum(r["outside"] > 0 for r in success),
        unchanged=sum(r["raw"] is None for r in rows),
        light=sum(r["light"] == 100 for r in rows),
        finish=sum(r["finish"] == 100 for r in rows),
        joint=sum(r["windows"] > 0 and r["finish"] == 100 for r in success),
        s=mean(r["s"] for r in rows), a=mean(r["a"] for r in rows),
        rejected=refused.total(), reasons=refused.most_common(5),
    )


def paired(jobs, a, b):
    delta = numpy.array([
        int(j["methods"][a]["s"] == 100) - int(j["methods"][b]["s"] == 100) for j in jobs
    ])
    counts = delta.reshape(-1, len(policy.requests())).sum(1)
    rng = numpy.random.default_rng(782)
    samples = rng.choice(counts, size=(10000, len(counts))).sum(1)
    ci = numpy.percentile(samples * 100 / len(jobs), [2.5, 97.5])
    return dict(
        wins=int((delta > 0).sum()), losses=int((delta < 0).sum()), ties=int((delta == 0).sum()),
        houses_up=int((counts > 0).sum()), houses_down=int((counts < 0).sum()),
        pp=100 * float(delta.mean()), ci=ci.tolist(),
    )


def record():
    plans = policy.read("order.json")
    jobs, unique = [], 0
    for doc in policy.panel("test"):
        data = policy.read(f"trials/{doc['id']}.json")
        jobs.extend(collect(doc, plans[doc["id"]], data))
        unique += data["unique"]
    pairs = [("net", "rule"), ("hybrid", "rule"), ("hybrid", "net"), ("net", CONTROL)]
    n = len(policy.requests())
    report = dict(
        summary=[summarize(jobs, k) for k in METHODS],
        pairs={a + "_" + b: paired(jobs, a, b) for a, b in pairs},
        baseline_a=mean(j["methods"]["base"]["a"] for j in jobs),
        requests=[{k: summarize(jobs[i::n], k)["full"] for k in METHODS} for i in range(n)],
        unique=unique, control=summarize(jobs, CONTROL, "Чужой дом"),
    )
    policy.save("results.json", report)
    controls = {j["id"]: j["methods"].pop(CONTROL) for j in jobs}
    policy.save("shuffled.json", controls)
    policy.save("selected.json", jobs)
    print(report)


if __name__ == "__main__":
    record()
