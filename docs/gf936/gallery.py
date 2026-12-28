"""Журнал витрины по каждому дому с фактическим seed, метриками и хешем GLB."""

import hashlib
import json
import sys
from pathlib import Path

from lume import pipeline
from lume.cad.model import Lighting


def measure(slot, folder):
    solved = slot.solve()
    house = solved.project()
    raw = solved.mesh(Lighting.DAY)
    if raw[:4] != b"glTF" or len(raw) != int.from_bytes(raw[8:12], "little"):
        raise ValueError(f"Повреждён GLB {slot.slot_id}")
    (folder / f"{slot.slot_id}.glb").write_bytes(raw)
    return dict(
        slot=slot.slot_id,
        requested=slot.seed,
        seed=house.seed,
        house=house.house_id,
        style=house.style_profile_id,
        terrain=house.terrain_mode,
        status=house.result.search_status,
        material=house.rich_case.case.inputs.spec.palette.primary_material,
        sha256=hashlib.sha256(raw).hexdigest(),
        metrics=house.model_dump(mode="json", include={"metrics"})["metrics"],
    )


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(exist_ok=True, parents=True)
    slots = pipeline.hundred_gallery_slots()
    for number in map(int, sys.argv[2:]):
        if not 1 <= number <= len(slots):
            raise ValueError(number)
        row = measure(slots[number - 1], target)
        print(json.dumps(row, ensure_ascii=False, allow_nan=False), flush=True)
