"""10 000 независимых вызовов публичного API. Контроль исходного плана."""

import csv
import hashlib
import sys
from pathlib import Path

from lume import contracts, data, pipeline

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "acceptance"))
from series import dimensions, issues  # noqa: E402


def recipes():
    slots = pipeline.hundred_gallery_slots()
    small = [
        s
        for s in slots
        if s.options.recipe.template.value == "rectangle" and not s.options.recipe.has_attic
    ]
    for i in range(10000):
        if i >= 1000:
            s = slots[i % 100]
            yield s.index, 40000 + i, s.options
        else:
            s = small[i % len(small)]
            size = data.CompactSize(width_m=5 + (i % 31) / 10, depth_m=5 + (i // 31 % 31) / 10)
            yield s.index, 40000 + i, data.RichHouseOptions(recipe=s.options.recipe, compact=size)


def assess(options, seed):
    plan = data.synthesize_house_plan(seed, contracts.make_rng(seed), options)
    raw = plan.model_dump(mode="json")
    coords = [(w[k]["x"], w[k]["y"]) for w in raw["walls"] for k in ("start", "end")]
    sizes = dimensions(coords)
    errors = issues(raw)
    if options.compact and sizes != sorted([options.compact.width_m, options.compact.depth_m]):
        errors.append("compact_size")
    return [
        *sizes,
        len(raw["openings"]),
        hashlib.sha256(plan.model_dump_json().encode()).hexdigest(),
        "|".join(errors) or "ok",
    ]


def main():
    report = csv.writer(sys.stdout, lineterminator="\n")
    report.writerow(["slot", "seed", "compact", "short", "long", "openings", "sha256", "result"])
    for slot, seed, options in recipes():
        try:
            values = assess(options, seed)
        except Exception as exc:
            values = ["", "", "", "", type(exc).__name__]
        report.writerow([slot, seed, int(options.compact is not None), *values])
        sys.stdout.flush()


if __name__ == "__main__":
    main()
