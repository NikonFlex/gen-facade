"""Match predictions to drawings and check visibility independently of network confidence."""

import json
from collections import defaultdict
from statistics import mean

from PIL import ImageChops

from tools.hybrid.gf816.experiment import digest, write
from tools.hybrid.gf818.vision import decode
from tools.hybrid.gf819.pixels import THRESHOLD
from tools.hybrid.gf821.vision import BASE, COUNT, JOBS, REPAIR, ROOT, STANDARD

STAGES = (BASE, STANDARD, REPAIR)
MIN_PIXELS, MIN_CONTRAST = 40, 32


def screen(before, after):
    if before.size != after.size:
        raise ValueError("Разные размеры чертежей")
    r, g, b = ImageChops.difference(before, after).split()
    hist = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()
    n = sum(hist[THRESHOLD:])
    delta = sum(i * hist[i] for i in range(THRESHOLD, 256)) / n if n else 0
    return dict(pixels=n, mean=delta, weak=n < MIN_PIXELS or delta < MIN_CONTRAST)


def pair_stats(groups):
    both = increased = total = 0
    for group in groups:
        if len(group) != 2 or {row["yes"] for row in group} != {False, True}:
            raise ValueError("Нет независимой пары")
        pos, neg = sorted(group, key=lambda x: not x["yes"])
        if pos["removed"] != neg["image"] or any(
            pos[k] != neg[k] for k in ("job", "opening", "u", "b", "t", "width") if k in pos
        ):
            raise ValueError("Сравниваются разные окна")
        both += int(pos["found"] and not neg["found"])
        increased += int(pos.get("score", 0) > neg.get("score", 0))
        total += 1
    return dict(total=total, both=both, increased=increased)


def verify_samples(data, predictions, thresholds):
    for i, sample in enumerate(data["samples"]):
        prediction = predictions.pop((data["id"], i))
        score, found = prediction["score"], prediction["found"]
        if not 0 <= score <= 1 or found is not (score >= thresholds[sample["job"]]):
            raise ValueError("Неверное решение сети")
        sample.update(found=found, score=score, weak=False)
        if sample["yes"]:
            img = data["images"]
            check = screen(decode(img[sample["image"]]), decode(img[sample["removed"]]))
            sample.update(check)
        yield sample


def variant(data, row, job):
    indices = row["indices"]
    samples = [data["samples"][i] for i in indices]
    if any(s["image"] != row["image"] or s["job"] != job for s in samples):
        raise ValueError("Фрагмент другого чертежа")
    fields = ("opening", "yes", "found", "score", "weak")
    windows = [{key: s[key] for key in fields} for s in samples]
    if abs(row["s"] - 100 * sum(s["yes"] for s in samples) / max(1, len(samples))) > 1e-6:
        raise ValueError("Неверный охват")
    return dict(row, windows=windows)


def assemble(data, images):
    if sorted(task["job"] for task in data["jobs"]) != sorted(JOBS):
        raise ValueError("Неверный список просьб")
    for task in data["jobs"]:
        job = task["job"]
        vs = {k: variant(data, task[k], job) for k in STAGES}
        if not vs[BASE]["s"] <= vs[STANDARD]["s"] <= vs[REPAIR]["s"]:
            raise ValueError("Потеря пожелания")
        for v in vs.values():
            if v["a"] != vs[BASE]["a"] or v["loss"] > 5.000001:
                raise ValueError("Нарушена защита")
            key = v["image"]
            images[key] = data["images"][key]
        yield dict(id=data["id"], job=job, **vs)


def stage_stats(cases):
    stats = {}
    for key in STAGES:
        rows = [c[key] for c in cases]
        stats[key] = dict(
            full=sum(v["s"] == 100 for v in rows),
            total=len(rows),
            s=mean(v["s"] for v in rows),
            a=mean(v["a"] for v in rows),
            loss=max(v["loss"] for v in rows),
            partial=sum(0 < v["s"] < 100 for v in rows),
        )
    return stats


def performance(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["pair"]:
            groups[r["pair"]].append(r)
    by_stage = {}
    for key in STAGES:
        selected = [g for g in groups.values() if any(r["kind"] == key for r in g)]
        by_stage[key] = pair_stats(selected)
    positive = [r for r in rows if r["yes"]]
    weak = [r for r in positive if r["weak"]]
    return dict(
        pairs=by_stage,
        visible=len(positive),
        weak=len(weak),
        weakFound=sum(r["found"] for r in weak),
        found=sum(r["found"] for r in positive),
        zero=sum(not r["pixels"] for r in positive),
    )


def main():
    report = json.loads((ROOT / "predictions.json").read_text())
    predictions = {(p["id"], p["index"]): p for p in report["cases"]}
    if len(predictions) != len(report["cases"]):
        raise ValueError("Повтор решения")
    images, cases, records = {}, [], []
    for i in range(1, COUNT + 1):
        name = f"601-h{i:02d}"
        path = ROOT / "test" / f"{name}.json"
        data = json.loads(path.read_text())
        if digest(path) != report["inputs"][str(path)] or data["id"] != name:
            raise ValueError(name)
        records.extend(verify_samples(data, predictions, report["thresholds"]))
        cases.extend(assemble(data, images))
    if predictions:
        raise ValueError("Лишние решения")
    stats = dict(all=stage_stats(cases), vision=performance(records))
    for job in JOBS:
        stats[job] = stage_stats([c for c in cases if c["job"] == job])
        stats[job]["vision"] = performance([r for r in records if r["job"] == job])
    write(ROOT / "results.json", stats)
    write(ROOT / "gallery.json", dict(images=images, cases=cases))
    print(stats["all"], stats["vision"])


if __name__ == "__main__":
    main()
