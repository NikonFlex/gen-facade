"""Настройки, вынесенные из кода: материалы, лист, смотрелка, план, проверка, данные,
синтетика, токены, обучение, модели.

По умолчанию — файлы этой папки. Свой конфиг — папка с любыми из тех же файлов:
TOML сливается с умолчаниями поключно, sheet.css дописывается после умолчаний
(правила CSS переопределяют предыдущие). Опечатка в ключе — ошибка, а не молчание.
Здесь только настройки приложения; данные заглушек моделей — в genfacade/models/.
"""

# Публичные импорты оставляем компактными, по доменам.
# isort: off
import re
import tomllib
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from genfacade.config.base import DOOR_FIELD, HEX_COLOR, Section
from genfacade.config.baselines_cfg import (
    Baselines, CnetRun, Diffusion, EvoVecRun, Generator, GeneratorDetect, GeneratorPrompt,
    GeneratorSize, GenPlanRule, Llm, LlmEndpoint, LlmPrompt, SdxlRun, Texture, Vectorizer,
    VtracerRun,
)
from genfacade.config.data_cfg import (
    BuildingNet, BuildingNetPaths, Data, DataPaths, Manual, ManualPaths, ManualSplits,
    MarkupColors, MarkupCompare,
)
from genfacade.config.derive_cfg import (
    CanopyLook, CasingLook, Derive, DoorLeaf, RoofShape, ShutterLook, SillLook,
)
from genfacade.config.drawing_cfg import Drawing, Environment, House3d, Presentation, Reveal
from genfacade.config.export_cfg import DormerNames, DormerRules, Ifc, IfcExport, IfcNames, IfcPset
from genfacade.config.library_cfg import Course, Fill, Hatch, Library
from genfacade.config.models_cfg import (
    DormerStub, Finish, FinishColor, FinishRole, LayoutModel, Models, Scheme, SkylightWords,
    SpecStub,
)
from genfacade.config.plan_cfg import (
    Checks, Gaps, Guideline, GuidelineParams, Guidelines, GuidelineSource, Outline, Parts,
    PlanConfig, param_class, param_number, param_numbers,
)
from genfacade.config.sheet_cfg import (
    Axes, DoorLook, Ground, Levels, MuntinLook, PlanLook, PorchRoofLook, Preview, RoofDrawing,
    RoofItemsLook, Sheet, SheetLayout, SkylightLook, SpecLook, Title, TrimLook,
)
from genfacade.config.styles_cfg import (
    DEFAULT_PORCH, PaletteTheme, PorchStyle, StyleRule, StyleTable, WallDecor,
)
from genfacade.config.synthetic_cfg import (
    Build, Canvas, Composite, Contours, Cornice, Door, Entry, FacadeRules, FinishRules,
    GableWindows, HouseSize, OpeningRules, Partitions, Range, SizeMix, Sizes, SpecRules, Synthetic,
    TrimWeights, Windows,
)
from genfacade.config.train_cfg import (
    BlindDensity, Calibrate, Evaluate, Fit, GPTSize, HumanStudy, Metrics, Probe, Realism,
    RealismReference, Realtest, SampleRun, Sampling, Svd, Tokens, Tolerances, Train, TrainPaths,
    Visual,
)
from genfacade.config.validation import Config
from genfacade.config.viewer_cfg import (
    Catalog, CatalogSample, CatalogSection, DataSetLabel, DataView, Labels, MarkStyle,
    MarkupEditor, MarkupLabels, ModeLabel, OutcomeLabel, Review, RuleItem, Rules, RuleSheet,
    SamplesView, Server, Size, Tone, Viewer, ViewerPaths, ZoneStyle,
)
from genfacade.obj import Label
from genfacade.schema import (
    NONE_KIND, CanopyShape, CasingShape, CheckState, ColumnStyle, ContourKind, DataAttr, DataRole,
    DeckMaterial, Device, DoorShape, DormerRoof, ElementClass, Facing, GroundCover, GuidelineCheck,
    GuidelineUse, HedgeKind, HouseScore, HouseTrim, LevelKind, LlmProvider, MarkKind, MarkShape,
    Mode, PaletteRole, Placement, PlanShape, PorchKind, RailingStyle, Region, RejectReason, Roof,
    RoofKind, RuleDraw, RuleFrom, RuleVariant, RunOutcome, ShutterShape, SillShape, Source, Split,
    Surface, TreeKind, Trim, VariantKind, WallDecorKind, WindowGrid, ZoneRole,
)

# isort: on
__all__ = [
    "Axes", "BaseModel", "Baselines", "BlindDensity", "Build", "BuildingNet", "BuildingNetPaths",
    "Calibrate", "CanopyLook", "CanopyShape", "Canvas", "CasingLook", "CasingShape", "Catalog",
    "CatalogSample", "CatalogSection", "CheckState", "Checks", "CnetRun", "ColumnStyle",
    "Composite", "Config", "ConfigDict", "ContourKind", "Contours", "Cornice", "Course",
    "DEFAULTS", "DEFAULT_PORCH", "DOOR_FIELD", "Data", "DataAttr", "DataPaths", "DataRole",
    "DataSetLabel", "DataView", "DeckMaterial", "Derive", "Device", "Diffusion", "Door",
    "DoorLeaf", "DoorLook", "DoorShape", "DormerNames", "DormerRoof", "DormerRules", "DormerStub",
    "Drawing", "ElementClass", "Entry", "Environment", "Evaluate", "EvoVecRun", "FacadeRules",
    "Facing", "Field", "Fill", "Finish", "FinishColor", "FinishRole", "FinishRules", "Fit",
    "GPTSize", "GableWindows", "Gaps", "GenPlanRule", "Generator", "GeneratorDetect",
    "GeneratorPrompt", "GeneratorSize", "Ground", "GroundCover", "Guideline", "GuidelineCheck",
    "GuidelineParams", "GuidelineSource", "GuidelineUse", "Guidelines", "HEX_COLOR", "Hatch",
    "HedgeKind", "House3d", "HouseScore", "HouseSize", "HouseTrim", "HumanStudy", "Ifc",
    "IfcExport", "IfcNames", "IfcPset", "Label", "Labels", "LayoutModel", "LevelKind", "Levels",
    "Library", "Llm", "LlmEndpoint", "LlmPrompt", "LlmProvider", "Manual", "ManualPaths",
    "ManualSplits", "MarkKind", "MarkShape", "MarkStyle", "MarkupColors", "MarkupCompare",
    "MarkupEditor", "MarkupLabels", "Metrics", "Mode", "ModeLabel", "Models", "MuntinLook",
    "NONE_KIND", "NamedTuple", "OpeningRules", "OutcomeLabel", "Outline", "PaletteRole",
    "PaletteTheme", "Partitions", "Parts", "Path", "Placement", "PlanConfig", "PlanLook",
    "PlanShape", "PorchKind", "PorchRoofLook", "PorchStyle", "Presentation", "Preview", "Probe",
    "RailingStyle", "Range", "Realism", "RealismReference", "Realtest", "Region", "RejectReason",
    "Reveal", "Review", "Roof", "RoofDrawing", "RoofItemsLook", "RoofKind", "RoofShape",
    "RuleDraw", "RuleFrom", "RuleItem", "RuleSheet", "RuleVariant", "Rules", "RunOutcome",
    "SampleRun", "SamplesView", "Sampling", "Scheme", "SdxlRun", "Section", "Self", "Server",
    "Sheet", "SheetLayout", "ShutterLook", "ShutterShape", "SillLook", "SillShape", "Size",
    "SizeMix", "Sizes", "SkylightLook", "SkylightWords", "Source", "SpecLook", "SpecRules",
    "SpecStub", "Split", "StrEnum", "StyleRule", "StyleTable", "Surface", "Svd", "Synthetic",
    "Texture", "Title", "Tokens", "Tolerances", "Tone", "Train", "TrainPaths", "TreeKind", "Trim",
    "TrimLook", "TrimWeights", "VariantKind", "Vectorizer", "Viewer", "ViewerPaths", "Visual",
    "VtracerRun", "WallDecor", "WallDecorKind", "WindowGrid", "Windows", "ZoneRole", "ZoneStyle",
    "files", "load", "model_validator", "param_class", "param_number", "param_numbers", "re",
    "tomllib",
]

DEFAULTS = files(__package__)


def load(*user_dirs: Path) -> Config:
    """Умолчания пакета, поверх — файлы из user_dirs по порядку: следующая папка перекрывает
    предыдущую (своя папка машины, поверх — настройки одного этапа, tools/retrain.sh)."""
    css = DEFAULTS.joinpath("sheet.css").read_text()
    for folder in user_dirs:
        if (folder / "sheet.css").exists():
            css += "\n" + (folder / "sheet.css").read_text()
    guidelines = Guidelines(**_toml("guidelines.toml", user_dirs))
    norms = {g.check: g.params for g in guidelines.guideline if GuidelineUse.VALIDATE in g.use}
    viewer, drawing = _presentation(user_dirs)
    return Config(
        library=Library(**_toml("library.toml", user_dirs)),
        sheet=Sheet(**_toml("sheet.toml", user_dirs)),
        viewer=viewer,
        drawing=drawing,
        plan=PlanConfig(**_toml("plan.toml", user_dirs)),
        checks=Checks(**_toml("checks.toml", user_dirs), norms=norms),
        data=Data(**_toml("data.toml", user_dirs)),
        synthetic=Synthetic(**_toml("synthetic.toml", user_dirs)),
        styles=StyleTable(**_toml("styles.toml", user_dirs)),
        tokens=Tokens(**_toml("tokens.toml", user_dirs)),
        train=Train(**_toml("train.toml", user_dirs)),
        models=Models(**_toml("models.toml", user_dirs)),
        metrics=Metrics(**_toml("metrics.toml", user_dirs)),
        baselines=Baselines(**_toml("baselines.toml", user_dirs)),
        guidelines=guidelines,
        derive=Derive(**_toml("derive.toml", user_dirs)),
        ifc=Ifc(**_toml("ifc.toml", user_dirs)).ifc,
        dormer=DormerRules(**_toml("dormer.toml", user_dirs)),
        css=css,
    )


def _presentation(user_dirs: tuple[Path, ...]) -> tuple[Viewer, Drawing]:
    """В каждой папке новые настройки чертежа перекрывают старые из viewer.toml."""
    viewer, drawing = _toml("viewer.toml", ()), _toml("drawing.toml", ())
    for folder in user_dirs:
        legacy = _override(folder / "viewer.toml")
        _merge(drawing, {key: legacy.pop(key) for key in drawing if key in legacy})
        _merge(viewer, legacy)
        _merge(drawing, _override(folder / "drawing.toml"))
    return Viewer(**viewer), Drawing(**drawing)


def _override(path: Path) -> dict:
    return tomllib.loads(path.read_text()) if path.exists() else {}


def _toml(name: str, user_dirs: tuple[Path, ...]) -> dict:
    data = tomllib.loads(DEFAULTS.joinpath(name).read_text())
    for folder in user_dirs:
        _merge(data, _override(folder / name))
    return data


def _merge(base: dict, override: dict) -> None:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
