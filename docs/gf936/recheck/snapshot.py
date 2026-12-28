"""Дневные модели и решения штатной серии через публичный API витрины."""

import json
import sys
from pathlib import Path

from lume import pipeline
from lume.cad.model import Lighting


def snapshot(folder):
    data = folder / "data"
    meshes = folder / "glb"
    data.mkdir(parents=True, exist_ok=True)
    meshes.mkdir(parents=True, exist_ok=True)
    for slot in (*pipeline.hundred_gallery_slots(), *pipeline.compact_gallery_slots()):
        item = slot.solve()
        model = item.mesh(Lighting.DAY)
        document = {
            "style": slot.style_label,
            "plan": item.solution.plan.model_dump(mode="json"),
            "details": item.solution.details.model_dump(mode="json"),
        }
        (data / f"{slot.index}.json").write_text(json.dumps(document, ensure_ascii=False))
        (meshes / f"{slot.index}-mesh.glb").write_bytes(model)
        print(slot.index, flush=True)


if __name__ == "__main__":
    snapshot(Path(sys.argv[1]))
