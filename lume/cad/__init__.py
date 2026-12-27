"""Ярус 3: экспорт векторных чертежей в форматы САПР и BIM."""

from lume.cad.checks import (
    InstanceProbe,
    StackContext,
    apply_capacity_predicates,
    check_roof_stacks,
)
from lume.cad.model import ExportInputs, trace_wall
from lume.cad.package import export_package
from lume.contracts import ExportManifest, FacadeSheet


def export_package_stub(sheet: FacadeSheet) -> ExportManifest:
    """Контрактная заглушка формирования комплекта чертежей."""
    raise NotImplementedError(f"export_package_stub awaiting cad wave ({sheet.sheet_id})")


__all__ = [
    "export_package_stub",
    "InstanceProbe",
    "StackContext",
    "apply_capacity_predicates",
    "check_roof_stacks",
    "ExportInputs",
    "trace_wall",
    "export_package",
]
