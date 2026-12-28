"""Публичные планы, графы и выбор двора серийной и малой витрин."""

import json
import sys
from pathlib import Path

from lume import contracts, data, pipeline


def sample(slot):
    plan, _, graph, yard, doors = data.house_layout(
        slot.seed, contracts.make_rng(slot.seed), slot.options
    )
    return {
        "plan": plan.model_dump(mode="json"),
        "graph": graph.model_dump(mode="json"),
        "yard": yard.chosen_option_id,
        "doors": doors,
    }


if __name__ == "__main__":
    slots = (*pipeline.hundred_gallery_slots(), *pipeline.compact_gallery_slots())
    Path(sys.argv[1]).write_text(json.dumps({s.slot_id: sample(s) for s in slots}))
