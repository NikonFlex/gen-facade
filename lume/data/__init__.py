"""Ярус 3: подготовка, загрузка и валидация наборов данных."""

from lume.contracts import PlanIR, Rng
from lume.data.houses import (
    DEFAULT_RICH_OPTIONS,
    RichHouseOptions,
    RichSyntheticCase,
    synthesize_rich_house,
)
from lume.data.records import (
    ExamPermit,
    Example,
    LoadedRecord,
    Manifest,
    Purpose,
    Recipe,
    Record,
    SourcePin,
    Split,
    Template,
    load_records,
)
from lume.data.synth import SyntheticCase, UncertifiedCase, synthesize_case
from lume.data.yards import synthesize_yard


def synthesize_case_stub(case_seed: int, rng: Rng) -> PlanIR:
    """Контрактная заглушка синтеза учебного примера плана."""
    raise NotImplementedError(
        f"synthesize_case_stub awaiting dataset ({case_seed}, {type(rng).__name__})"
    )


__all__ = [
    "DEFAULT_RICH_OPTIONS",
    "RichHouseOptions",
    "RichSyntheticCase",
    "synthesize_rich_house",
    "synthesize_yard",
    "ExamPermit",
    "Example",
    "LoadedRecord",
    "Manifest",
    "Purpose",
    "Recipe",
    "Record",
    "SourcePin",
    "Split",
    "SyntheticCase",
    "Template",
    "UncertifiedCase",
    "load_records",
    "synthesize_case",
    "synthesize_case_stub",
]
