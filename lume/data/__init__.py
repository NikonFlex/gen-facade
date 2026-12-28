"""Ярус 3: подготовка, загрузка и валидация наборов данных."""

from lume.contracts import PlanIR, Rng
from lume.data.compact import CompactSize
from lume.data.houses import (
    DEFAULT_RICH_OPTIONS,
    RichHouseOptions,
    RichSyntheticCase,
    house_layout,
    synthesize_house_plan,
    synthesize_rich_house,
)
from lume.data.markup_schema import (
    DrawingBox,
    FacadeMarkupSheet,
    OpeningMark,
    StackMark,
    markup_to_plan_and_spec,
    synthesize_brief_from_markup,
)
from lume.data.real_corpora import (
    BuildingNetEntry,
    StroimDomProject,
    extract_buildingnet_cottages,
    load_stroim_dom_corpus,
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
from lume.data.vectorizer import (
    VectorizedFacadeResult,
    VectorizeFailure,
    VectorizeOptions,
    vectorize_facade_raster,
)
from lume.data.yards import synthesize_yard


def synthesize_case_stub(case_seed: int, rng: Rng) -> PlanIR:
    """Контрактная заглушка синтеза учебного примера плана."""
    raise NotImplementedError(
        f"synthesize_case_stub awaiting dataset ({case_seed}, {type(rng).__name__})"
    )


__all__ = [
    "BuildingNetEntry",
    "StroimDomProject",
    "load_stroim_dom_corpus",
    "extract_buildingnet_cottages",
    "VectorizeOptions",
    "VectorizedFacadeResult",
    "VectorizeFailure",
    "vectorize_facade_raster",
    "FacadeMarkupSheet",
    "OpeningMark",
    "DrawingBox",
    "StackMark",
    "markup_to_plan_and_spec",
    "synthesize_brief_from_markup",
    "DEFAULT_RICH_OPTIONS",
    "RichHouseOptions",
    "RichSyntheticCase",
    "CompactSize",
    "house_layout",
    "synthesize_house_plan",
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
