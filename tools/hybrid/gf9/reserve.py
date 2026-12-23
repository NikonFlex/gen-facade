"""One prespecified follow-up on unused contours; no fitting or policy changes."""

import sys

import torch

from tools.hybrid.gf9 import learn, policy, results

LABELS = {"net": "Сеть", "required": "Сеть с обязательной правкой", "fixed": "Единый порядок"}


def documents():
    docs = [policy.read(f"reserve/{i['id']}.json") for i in policy.read("reserve.json")]
    all_docs = docs + policy.panel("train") + policy.panel("test")
    for get in (lambda d: d["key"], lambda d: d["base"]["hash"]):
        if len(set(map(get, all_docs))) != len(all_docs):
            raise ValueError("Repeated house")
    return docs


def plan():
    net, stats = learn.restore()
    docs = documents()
    original = iter(learn.infer(net, stats, docs))
    required = iter(learn.infer(net, stats, docs, True))
    orders = {}
    for d in docs:
        cases = []
        for j, fixed in zip(policy.requests(), policy.read("fixed-order.json"), strict=True):
            if j != fixed["job"]:
                raise ValueError("Wrong request")
            methods = dict(net=next(original), required=next(required), fixed=fixed["order"])
            for name, commands in methods.items():
                policy.validate(commands, j)
                if name != "net" and any(not a["dw"] and not a["up"] for a in commands):
                    raise ValueError("Missing window change")
            old = [a for a in methods["net"] if a["dw"] or a["up"]]
            if methods["required"][:len(old)] != old:
                raise ValueError("Reordered nonzero proposals")
            cases.append(dict(job=j, methods=methods))
        orders[d["id"]] = cases
    policy.save("reserve-order.json", orders)


def report():
    jobs = []
    orders = policy.read("reserve-order.json")
    for d in documents():
        trials = policy.read(f"reserve-trials/{d['id']}.json")
        if trials["id"] != d["id"]:
            raise ValueError("Wrong house")
        rows = zip(orders[d["id"]], trials["traces"], strict=True)
        for plan_row, trace in rows:
            methods = {
                name: results.pick(d["base"], plan_row["job"], commands, trace[name])
                for name, commands in plan_row["methods"].items()
            }
            jobs.append(dict(id=d["id"], job=plan_row["job"], methods=methods))
    comparisons = [("required", "fixed"), ("required", "net"), ("net", "fixed")]
    policy.save("reserve-selected.json", jobs)
    policy.save("reserve-results.json", dict(
        summary=[results.summarize(jobs, name, label) for name, label in LABELS.items()],
        pairs={a + "_" + b: results.paired(jobs, a, b) for a, b in comparisons},
    ))


if __name__ == "__main__":
    torch.set_num_threads(1)
    {"plan": plan, "report": report}[sys.argv[1]]()
