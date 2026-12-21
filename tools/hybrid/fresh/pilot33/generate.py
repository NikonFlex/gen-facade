"""Детерминированный поток новых домов. Публикацией управляет родительский процесс."""

import json
from functools import lru_cache

from genfacade import config
from genfacade.datasets import genplan_writer
from genfacade.datasets.synthetic import build, contour
from genfacade.render import house3d, svg
from genfacade.schema import Description, TextKind

from . import check, families, text


@lru_cache(maxsize=1)
def profile():
    cfg = config.load().model_copy(deep=True)
    for k, v in cfg.styles.styles.items():
        cfg.styles.styles[k] = v.model_copy(update={"window_grid": {}})
    if cfg.tokens.grid_m != 0.05:
        raise ValueError("Шаг сетки не соответствует протоколу")
    return cfg


def dumps(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def attempt(seed):
    cfg = profile()
    sample = build.sample(seed, cfg)
    sheet = sample.sheet
    syn = build.with_norms(cfg).synthetic
    row: dict = {
        "seed": seed,
        "id": sample.id,
        "floors": sheet.spec.floors,
        "roof": sheet.spec.roof.kind,
        "kind": contour.pick(seed, syn),
        "original_split": sample.split,
        **families.keys(sample),
        "form": families.form(sample),
    }
    sample.split = families.split(row["shape"])
    row["split"] = sample.split
    draft = contour.draft(seed, syn)
    plan = genplan_writer.svg(draft, syn.canvas)
    try:
        row.update(check.check(sample, draft, plan, cfg))
    except check.Reject as ex:
        return row | {"reason": str(ex)}, None
    try:
        phrase, record = text.describe(sample, cfg)
    except ValueError as ex:
        return row | {"reason": "text", "detail": str(ex)}, None
    sample.texts = [Description(kind=TextKind.TEMPLATE, text=phrase)]
    row["text"] = phrase
    data = house3d.house_3d(sheet, cfg)
    if len(data["walls"]) != len(sheet.facades):
        raise ValueError("Неполный комплект 3D")
    files = {
        "plan.svg": plan,
        "facades.svg": svg.sheet_svg(sheet, cfg, annotations=False),
        "house.json": dumps(data),
    }
    return row, (sample, files, record)
