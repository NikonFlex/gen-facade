"""Выпуск комплекта по одному снимку итогового плана."""

import csv
import json
from io import StringIO
from pathlib import Path

from lume.cad import drawing, mesh, site
from lume.cad.bim import ifc
from lume.cad.model import Elevation, ExportInputs, elevations, filling, transform
from lume.cad.pdf import pdf
from lume.cad.solids import solids
from lume.contracts.geometry import SceneIR
from lume.contracts.inputs import PlanOpening
from lume.contracts.results import (
    A3_HEIGHT_MM,
    A3_WIDTH_MM,
    ExportManifest,
    FacadeSheet,
    GenPlan3DExchange,
)


def _records(views: list[Elevation], scene: SceneIR, data: ExportInputs) -> tuple[bytes, bytes]:
    walls = {v.record.wall_id: v for v in views}
    schedule = StringIO()
    writer = csv.DictWriter(schedule, fieldnames=[*PlanOpening.model_fields, "kind"])
    writer.writeheader()
    rows = []
    for hole in data.plan.openings:
        row = hole.model_dump()
        row["kind"] = filling(data, hole)
        writer.writerow(row)
        origin = walls[hole.wall_id].point(hole.offset_m, hole.sill_m)
        rows.append(
            dict(
                row,
                origin=origin,
                ifc_origin=transform(scene.ifc_transform, origin),
                genplan3d_origin=transform(scene.genplan3d_transform, origin),
            )
        )
    return schedule.getvalue().encode(), json.dumps(rows, ensure_ascii=False).encode()


def export_package(
    sheet: FacadeSheet, scene: SceneIR, inputs: ExportInputs, output_dir: Path
) -> ExportManifest:
    views = elevations(sheet, scene, inputs)
    pages = drawing.pages(sheet, inputs, views)
    font, document = pdf(pages, inputs.font_bytes)
    parts = solids(views, sheet, inputs)
    schedule, instances = _records(views, scene, inputs)
    exchange = _exchange(sheet, scene, inputs)
    files = {
        "facade.svg": drawing.svg(pages[0]),
        "ar_sheet.pdf": document,
        "model.ifc": ifc(parts, scene.ifc_transform),
        "drawing.dxf": mesh.dxf(parts),
        "mesh.obj": mesh.obj(parts),
        "mesh.glb": mesh.glb(parts),
        "schedule.csv": schedule,
        "openings_instances.json": instances,
        "genplan3d_exchange.json": exchange.model_dump_json().encode(),
    }
    if inputs.yard:
        source = inputs.plan, sheet, inputs.roof_triangles
        files["site_plan.svg"] = site.render(
            inputs.yard, source, inputs.details, inputs.lighting_mode
        )
    manifest = _manifest(font, len(pages), tuple(files))
    _write(output_dir, files, manifest)
    return manifest


def _write(output_dir: Path, files: dict[str, bytes], manifest: ExportManifest) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in manifest.artifacts:
        path = output_dir / name
        size = path.write_bytes(files[name])
        if not size or size != len(files[name]) or path.stat().st_size != size:
            raise OSError(f"Неполная запись {path}")


def _manifest(font: str, count: int, names: tuple[str, ...]) -> ExportManifest:
    return ExportManifest(
        pdf_width_mm=A3_WIDTH_MM,
        pdf_height_mm=A3_HEIGHT_MM,
        margin_left_mm=drawing.LEFT,
        margin_other_mm=drawing.BORDER,
        stamp_width_mm=drawing.STAMP_W,
        stamp_height_mm=drawing.STAMP_H,
        embedded_gost_font=font,
        requires_sheet2=count > 1,
        artifacts=names,
    )


def _exchange(sheet, scene, inputs):
    return GenPlan3DExchange(
        exchange_id=f"{sheet.sheet_id}/{scene.scene_id}",
        source_sheet_id=sheet.sheet_id,
        ifc_transform=scene.ifc_transform,
        openings_count=len(inputs.plan.openings),
    )
