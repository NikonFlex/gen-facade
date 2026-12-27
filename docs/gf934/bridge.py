"""Контрольный вход учебного конвейера и тот же рецепт со двором."""

import hashlib

from lume import contracts, data, metrics_core
from lume.pipeline import corpus


def attempt(example):
    body = example.model_dump_json().encode()
    pin = data.SourcePin(
        source_id="lume", version="1", body_sha256=hashlib.sha256(body).hexdigest()
    )
    record = data.Record(data.Split.TRAIN, pin, lambda: body)
    training, _ = corpus.prepare((record,))
    return len(training)


if __name__ == "__main__":
    seed = 1
    rich = data.synthesize_rich_house(seed, contracts.make_rng(seed), metrics_core.total_flux_ulx)
    simple = data.synthesize_case(
        seed, contracts.make_rng(seed), metrics_core.total_flux_ulx, rich.case.recipe
    )
    print("basic", attempt(simple.inputs))
    try:
        print("rich", attempt(rich.case.inputs))
    except data.UncertifiedCase as error:
        print("rich", str(error))
