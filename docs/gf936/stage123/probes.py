"""Метрики LUME. Изменяем копии только на входе измерителя."""

import csv
import sys

from lume import metrics_core as m
from lume import pipeline


def probe(house, other):
    plan = house.plan
    base = dict(
        plan=plan,
        sheet=house.sheet,
        details=house.details,
        reference_plan=plan,
        spec=house.rich_case.case.inputs.spec,
        requested_roof=house.sheet.roof_kind,
        portfolio=(plan, other.plan),
        train_signatures=(m.house_signature(other.plan),),
    )

    def score(**changes):
        return m.evaluate_five_metric_groups(m.MetricsEvaluationInput(**(base | changes)))

    before = score()
    first = plan.openings[0]

    def changed(**kw):
        return plan.model_copy(
            update={"openings": (first.model_copy(update=kw), *plan.openings[1:])}
        )

    yield (
        "bounds",
        before.geometry.valid_ratio,
        score(plan=changed(offset_m=99)).geometry.valid_ratio,
    )
    duplicate = first.model_copy(update={"opening_id": "control-duplicate"})
    overlap = plan.model_copy(update={"openings": (*plan.openings, duplicate)})
    yield "overlap", before.geometry.overlap_count, score(plan=overlap).geometry.overlap_count
    yield (
        "drift",
        before.consistency.mode2_max_drift_m,
        score(plan=changed(offset_m=first.offset_m + 0.15)).consistency.mode2_max_drift_m,
    )
    missing = plan.model_copy(update={"openings": plan.openings[1:]})
    yield (
        "missing",
        before.consistency.mode2_missing_count,
        score(plan=missing).consistency.mode2_missing_count,
    )
    wrong = next(k for k in type(house.sheet.roof_kind) if k != house.sheet.roof_kind)
    yield (
        "brief",
        before.alignment.brief_clauses_satisfied_ratio,
        score(requested_roof=wrong).alignment.brief_clauses_satisfied_ratio,
    )
    spec = base["spec"]
    pale = spec.palette.model_copy(update={"secondary_color": spec.palette.primary_color})
    contrast = score(spec=spec.model_copy(update={"palette": pale}))
    flat = house.details.model_copy(update={"roof_color": spec.palette.primary_color})
    yield (
        "roof_contrast",
        before.harmony.wall_roof_delta_l,
        score(details=flat).harmony.wall_roof_delta_l,
    )
    sizes = tuple(
        o.model_copy(
            update={
                "frame_color": spec.palette.primary_color,
                "trim_color": spec.palette.primary_color,
            }
        )
        for o in house.details.opening_details
    )
    trim = score(details=house.details.model_copy(update={"opening_details": sizes}))
    yield "trim_contrast", before.harmony.wall_trim_delta_l, trim.harmony.wall_trim_delta_l
    yield "secondary_only", before.harmony.wall_trim_delta_l, contrast.harmony.wall_trim_delta_l
    yield (
        "diversity",
        before.novelty.portfolio_diversity_score,
        score(portfolio=(plan, plan)).novelty.portfolio_diversity_score,
    )
    yield (
        "copy",
        before.novelty.nearest_train_distance,
        score(train_signatures=(m.house_signature(plan),)).novelty.nearest_train_distance,
    )


def run(count):
    houses = [pipeline.build_showcase_house(i) for i in range(1, count + 1)]
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["profile", "defect", "initial", "changed", "reaction"])
    for idx, house in enumerate(houses):
        for name, x, y in probe(house, houses[(idx + 1) % count]):
            expected = y > x if name in ("overlap", "drift", "missing") else y < x
            if name == "secondary_only":
                expected = x == y
            out.writerow([idx + 1, name, x, y, int(expected)])


if __name__ == "__main__":
    run(int(sys.argv[1]))
