"""Приёмка из замороженных отчётов и совпадения из рамок исходных ответов."""

import json

import numpy

from genfacade.metrics import opening_matches
from genfacade.schema import ElementClass
from tools.final_eval.freeze import load


def upper(sheet):
    if sheet is None:
        return None
    walls = [
        f.model_copy(update={"elements": [e for e in f.elements if (e.floor or 1) > 1]})
        for f in sheet.facades
    ]
    return sheet.model_copy(update={"facades": walls})


def house(folder, method, name, ref):
    sheet = load(folder, method, name)
    row = {"PASS": 0, "Отказ": int(sheet is None)}
    if sheet is not None:
        report = json.loads(
            (folder.parent / "reports" / folder.name / method / f"{name}.json").read_bytes()
        )
        row["PASS"] = int(report["status"] == "PASS")
    counts = opening_matches.house_counts(ref, sheet)
    high = opening_matches.house_counts(upper(ref), upper(sheet))
    for title, cells in (
        ("Окна", counts[ElementClass.WINDOW]),
        ("Двери", counts[ElementClass.DOOR]),
        ("Верх", high[ElementClass.WINDOW]),
    ):
        for threshold, cell in cells.items():
            row[f"{title} {threshold}"] = cell
    return row


def ratio(a, b):
    return numpy.divide(a, b, out=numpy.zeros_like(a, float), where=b != 0)


def aggregate(rows, w):
    out = {}
    for key in rows[0]:
        total = w @ numpy.asarray([r[key] for r in rows])
        if total.ndim == 1:
            out[key] = total / w.sum(axis=1)
        else:
            tp, fp, fn = total.T
            out[key + " P"] = ratio(tp, tp + fp)
            out[key + " R"] = ratio(tp, tp + fn)
            out[key + " F1"] = ratio(2 * tp, 2 * tp + fp + fn)
    return out
