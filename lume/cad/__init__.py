"""Ярус 3: экспорт векторных чертежей в форматы САПР и BIM."""

from lume.contracts import ExportManifest, FacadeSheet


def export_package_stub(sheet: FacadeSheet) -> ExportManifest:
    """Контрактная заглушка формирования комплекта чертежей."""
    raise NotImplementedError(f"export_package_stub awaiting cad wave ({sheet.sheet_id})")


__all__ = ["export_package_stub"]
