"""Attainability on the same house and request. Never pass a reference to the generator."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy

from tools.hybrid.gf9 import policy, results

ROOT = Path("outputs/gf10")
PRIOR = Path("outputs/gf91")
JOBS = policy.requests()[:9]
GROUPS = ["edit", "axes", "design"]
LABELS = {"edit": "Правки GF9.1", "design": "Раскладки GF10",
          "axes": "Размеры на прежних осях"}


def read(path):
    return json.loads(path.read_text())


def store(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False))


def success(base, r, job):
    return (
        r["ok"]
        and not (job["locked"] and r["outside"])
        and results.metrics(base, r, job)["s"] == 100
    )


def axes(fixed, level):
    return tuple(
        sorted(
            (i, int((o["b"] + 1e-6) / level), round(o["u"], 6))
            for i, xs in enumerate(fixed)
            for o in xs
            if o["kind"] == "window"
        )
    )


def geometry(fixed):
    return tuple(
        sorted(
            (i, o["u"], o["b"], o["t"], o["width"])
            for i, xs in enumerate(fixed)
            for o in xs
            if o["kind"] == "window"
        )
    )


def best(doc, job, choices):
    base = doc["base"]

    def key(pair):
        r = pair[1]
        return results.metrics(base, r, job)["s"], -len(r["outside"]), r["a"]

    valid = [p for p in choices if p[1]["ok"]]
    return max([(None, base), *valid], key=key)


def paired(values):
    rows = numpy.asarray(values)
    houses = rows.mean(1)
    rng = numpy.random.default_rng(782)
    samples = rng.choice(houses, size=(10000, len(houses))).mean(1)
    return dict(
        pp=float(100 * houses.mean()),
        ci=numpy.percentile(100 * samples, [2.5, 97.5]).tolist(),
        wins=int((rows > 0).sum()),
        losses=int((rows < 0).sum()),
        up=int((houses > 0).sum()),
        down=int((houses < 0).sum()),
    )


def archive(split, item):
    directory = PRIOR / "confirm" / PRIOR if split == "repeat" else PRIOR
    file = item["id"] + ".json"
    doc = read(directory / ("train" if split == "train" else "test") / file)
    rows = doc if split == "train" else read(directory / "sweep" / file)
    if not (rows["id"] == doc["id"] == item["id"] and item["key"] == doc["key"]):
        raise ValueError("Wrong prior house")
    return doc["base"], rows["outcomes"]


def load(split):
    items = read(ROOT / "panel.json")[split]
    guard = read(ROOT / f"{split}-shutters.json")
    denied = set(guard["denied"])
    checked = 0
    docs = []
    for item in items:
        d = read(ROOT / split / (item["id"] + ".json"))
        if not (all(d[k] == v for k, v in item.items())):
            raise ValueError("Different record")
        base, d["prior"] = archive(split, item)
        if not (dict(d["base"], windows=0) == base):
            raise ValueError("Source changed")
        source = read(Path(item["dir"]) / "project.json")["input"]
        d["level"] = source["level"]
        d["axes"] = axes(source["fixed"], d["level"])
        for i, option in enumerate(d["options"]):
            checked += check_option(d, i, option, denied)
        docs.append(d)
    if not (not denied and checked == guard["checked"] and len(docs) == 48):
        raise ValueError("Incomplete pane")
    return docs


def check_option(d, i, option, denied):
    n = 0
    for m, r in option["outcomes"].items():
        if not r["ok"]:
            continue
        n += 1
        results.check_result(d["base"], r, dict(locked=False))
        if not (m == r["material"] and r["windows"] > 0):
            raise ValueError("Material or opening mismatch")
        key = f"{d['id']}/{i}/{m}"
        if key in denied:
            denied.remove(key)
            option["outcomes"][m] = dict(ok=False, reason="ставни")
    return n


def choices(d, job, method):
    return [(i, d["options"][i]["outcomes"][job["material"]]) for i in d["groups"][method]]


def available(d, job, method):
    return [(i, r) for i, r in choices(d, job, method) if success(d["base"], r, job)]


def targets(d, job):
    m = job["material"]
    hits = {k: available(d, job, k) for k in GROUPS}
    flags = {k: bool(v) for k, v in hits.items()}
    for k, v in hits.items():
        flags[k + "_strict"] = any(r["strict"] for _, r in v)
        flags[k + "_alone"] = any(not r["outside"] for _, r in v)
    flags["archive"] = any(success(d["base"], r, job) for r in d["prior"][m])
    flags["new"] = flags["design"] and not flags["edit"]
    flags["unique"] = flags["new"] and not flags["axes"]
    flags["new_axis"] = any(
        axes(d["options"][i]["fixed"], d["level"]) != d["axes"] for i, _ in hits["design"]
    )
    flags["new_count"] = any(r["windows"] != d["base"]["windows"] for _, r in hits["design"])
    return flags


def distinct(d):
    def count(job, key):
        return len({key(d["options"][i]["fixed"]) for i, r in choices(d, job, "design") if r["ok"]})

    variants = [count(j, geometry) for j in JOBS[:3]]
    patterns = [count(j, lambda f: axes(f, d["level"])) for j in JOBS[:3]]
    useful = any(
        n >= 2 and available(d, j, "design") for n, j in zip(variants, JOBS[:3], strict=True)
    )
    return dict(valid=max(variants), patterns=max(patterns), useful=useful)


def make_summary(docs):
    rows = [[targets(d, j) for j in JOBS] for d in docs]
    counts = Counter(k for row in rows for v in row for k, hit in v.items() if hit)
    diversity = [distinct(d) for d in docs]
    comparisons = {}
    for a, b in [
        ("design", "edit"),
        ("design", "axes"),
        ("axes", "edit"),
        ("design_strict", "edit_strict"),
        ("design", "archive"),
    ]:
        comparisons[a + "-" + b] = paired([[int(v[a]) - int(v[b]) for v in row] for row in rows])
    return dict(
        houses=len(rows),
        jobs=sum(map(len, rows)),
        full=counts,
        pairs=comparisons,
        diverse=sum(r["valid"] >= 2 for r in diversity),
        multiple_axes=sum(r["patterns"] >= 2 for r in diversity),
        useful=sum(r["useful"] for r in diversity),
        locked={k: sum(row[3][k + "_alone"] for row in rows) for k in GROUPS},
        sizes={k: sum(len(d["groups"][k]) for d in docs) for k in GROUPS},
        per_request={k: [sum(r[j][k] for r in rows) for j in range(len(JOBS))] for k in GROUPS},
        rejected={k: rejections(docs, k) for k in GROUPS},
    )


def rejections(docs, method):
    counts = Counter(
        r["reason"].split(";")[0]
        for d in docs
        for j in JOBS[:3]
        for _, r in choices(d, j, method)
        if not r["ok"]
    )
    return dict(total=counts.total(), reasons=counts.most_common(8))


def describe(d, index, method):
    if index is None:
        return "Исходный дом"
    option = d["options"][index]
    moved = axes(option["fixed"], d["level"]) != d["axes"]
    title = "Изменены оси или число окон" if moved else "Сохранены оси и число окон"
    if method == "axes":
        return title + " · размеры по профилям GF10"
    if method == "edit":
        return title + " · правка окон готового проекта"
    name = [
        "базовая",
        "сбалансированная",
        "сбалансированная",
        "открытая",
        "открытая",
        "спокойная",
        "спокойная",
    ][option["index"]]
    return f"{title} · композиция {name}"


def selected(d, job, method):
    i, r = (None, d["base"]) if method == "base" else best(d, job, choices(d, job, method))
    return dict(
        index=i,
        hash=r["hash"],
        full=success(d["base"], r, job),
        windows=r["windows"],
        gain=100 * (r["lux"] / d["base"]["lux"] - 1),
        outside=len(r["outside"]),
        finish=r["finish"][job["material"]],
        action=describe(d, i, method),
    )


def gallery(docs):
    jobs = []
    for d in docs:
        for i, job in enumerate(JOBS, 1):
            methods = {k: selected(d, job, k) for k in ("base", *LABELS)}
            jobs.append(
                dict(id=f"{d['id']}/{i}", request=results.phrase(job), **job, methods=methods)
            )
    summary = []
    for k, label in LABELS.items():
        full = [j["methods"][k] for j in jobs if j["methods"][k]["full"]]
        summary.append(
            dict(
                key=k,
                label=label,
                full=len(full),
                total=len(jobs),
                consent=sum(r["outside"] > 0 for r in full),
            )
        )
    return dict(summary=summary, jobs=jobs)


def main(train_only):
    splits = ["train"] if train_only else ["train", "main", "repeat"]
    panels = {k: load(k) for k in splits}
    all_docs = [d for docs in panels.values() for d in docs]
    if not (len({d["base"]["hash"] for d in all_docs}) == len(all_docs)):
        raise ValueError("House reused")
    summary = {k: make_summary(docs) for k, docs in panels.items()}
    if not train_only:
        page = gallery(panels["main"] + panels["repeat"])
        for row in page["summary"]:
            count = sum(summary[k]["full"][row["key"]] for k in splits[1:])
            if not (row["full"] == count):
                raise ValueError("Gallery and report disagree")
        store(ROOT / "selected.json", page)
    store(ROOT / ("gate.json" if train_only else "results.json"), summary)
    for k, data in summary.items():
        print(k, data["full"], data["pairs"]["design-edit"], data["useful"])


if __name__ == "__main__":
    main(sys.argv[1:] == ["train"])
