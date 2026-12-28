"""Повтор абляции декора на действующей метрике."""

import csv
from pathlib import Path

from lume.cli.executor import _ablation
from lume.pipeline.showcase import build_showcase_gallery

with Path("outputs/gf934/recheck.csv").open("w") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["profile", "count", "alignment", "bare", "bare_attested"])
    for item in build_showcase_gallery():
        scores = _ablation(item)
        full, bare = scores["full"], scores["without_decor"]
        if bare["decor_count"] or bare["style_attested_ratio"] is not None:
            raise ValueError("Пустая выборка получила оценку")
        writer.writerow(
            [
                item.style_profile_id,
                full["decor_count"],
                full["alignment_score"],
                bare["alignment_score"],
                bare["style_attested_ratio"],
            ]
        )
