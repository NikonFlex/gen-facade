"""Проверка выбранных планов через полный синтез входа со светом."""

import csv
import hashlib
import sys

from lume import contracts, data, metrics_core, pipeline

slots = {s.index: s for s in pipeline.hundred_gallery_slots()}
out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(["slot", "seed", "same_plan", "certificates"])
for row in csv.DictReader(open(sys.argv[1])):
    slot = slots[int(row["slot"])]
    seed = int(row["seed"])
    try:
        record = data.synthesize_rich_house(
            seed, contracts.make_rng(seed), metrics_core.total_flux_ulx, slot.options
        )
        plan = record.case.inputs.plan
        digest = hashlib.sha256(plan.model_dump_json().encode()).hexdigest()
        out.writerow(
            [slot.index, seed, digest == row["sha256"], type(record.case.certificates).__name__]
        )
    except Exception as exc:
        out.writerow([slot.index, seed, type(exc).__name__ + str(exc)[:65], ""])
    sys.stdout.flush()
