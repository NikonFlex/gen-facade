"""Искажаем только одно условие. Дом, лист и декор остаются теми же."""

import csv
import sys
from dataclasses import replace

from lume import contracts, metrics_core, pipeline


def measure(h):
    spec = h.rich_case.case.inputs.spec
    args = metrics_core.MetricsEvaluationInput(
        plan=h.plan,
        sheet=h.sheet,
        details=h.details,
        spec=spec,
        requested_roof=h.rich_case.case.recipe.roof,
    )
    roof = next(x for x in contracts.RoofKind if x != h.roof_kind)
    material = next(x for x in contracts.MaterialKind if x != spec.palette.primary_material)
    palette = spec.palette.model_copy(update={"primary_material": material})
    cases = [
        args,
        replace(args, requested_roof=roof),
        replace(args, spec=spec.model_copy(update={"full_storeys": 3 - spec.full_storeys})),
        replace(args, spec=spec.model_copy(update={"palette": palette})),
    ]
    values = [metrics_core.alignment(x).brief_clauses_satisfied_ratio for x in cases]
    if not all(v < values[0] for v in values[1:]):
        raise ValueError((h.house_id, values))
    return [h.style_profile_id, *values]


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["profile", "original", "roof", "storeys", "material"])
    for profile in range(1, 25):
        writer.writerow(measure(pipeline.build_showcase_house(profile)))
