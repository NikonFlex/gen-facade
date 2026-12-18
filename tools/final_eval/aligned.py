"""Одна система координат стен и единый масштаб масок всех методов."""

import hashlib

import numpy

from genfacade.metrics import opening_matches, visual
from genfacade.schema import Mode
from tools.final_eval.freeze import sheets


def images(rows, cfg, openings):
    for sheet in rows:
        for wall in sheet.facades:
            if openings:
                elements = [e for e in wall.elements if e.cls in opening_matches.MATCH_CLASSES]
                wall = wall.model_copy(update={"elements": elements})
            yield visual.mask(wall, sheet.spec, cfg)


def encode(root, manifest, cfg, cache):
    cache.mkdir(parents=True, exist_ok=True)
    for mode in Mode:
        for method in manifest["methods"]:
            rows = sheets(root / mode, method, sorted(manifest["inputs"]))
            for openings in (True, False):
                masks = list(images(rows, cfg, openings))
                keys = [hashlib.sha256(img).hexdigest() for img in masks]
                todo = {
                    k: im for k, im in zip(keys, masks, strict=True) if not (cache / k).exists()
                }
                if todo:
                    values = visual.features(list(todo.values()), cfg)
                    for key, x in zip(todo, values, strict=True):
                        with (cache / key).open("wb") as stream:
                            numpy.save(stream, x)
                print(mode, method, openings, len(todo))
                yield mode, method, openings, numpy.stack([numpy.load(cache / k) for k in keys])
