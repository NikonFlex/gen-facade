"""Временный просмотрщик смотровой матрицы 1 дома (`/frontier-preview`, gf#749..756).

Показывает все ячейки матрицы из `outputs/frontier/preview-1house/` (или пути в
`GENFACADE_FRONTIER_PREVIEW_DIR`): 2D SVG, 3D-модель (`HouseStage`), точный промпт,
сырые ответы по попыткам, диагностику валидатора, проверки честности и FacadeBench 0.2.1.
"""

from __future__ import annotations

import json
import os
from importlib.resources import files
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from genfacade.schema import Refusal, refusal_record

_STATIC = files(__package__).joinpath("static")
_DEFAULT_DIR = Path("outputs/frontier/preview-1house")


class FrontierPreviewIndex(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str = ""
    house_id: str = ""
    split: str = ""
    attempts_limit: int = 5
    cells: list[dict[str, Any]] = []


class FrontierPreviewCell(BaseModel):
    model_config = ConfigDict(extra="allow")

    meta: dict[str, Any]
    trace: list[dict[str, Any]] = []
    eval: dict[str, Any] = {}
    input: dict[str, Any] = {}
    has_sheet_json: bool = False
    has_sheet_raw: bool = False


class FrontierPreviewHouse3D(BaseModel):
    model_config = ConfigDict(extra="allow")

    meshes: list[dict[str, Any]] = []


def _root() -> Path:
    env = os.environ.get("GENFACADE_FRONTIER_PREVIEW_DIR")
    return Path(env) if env else _DEFAULT_DIR


def _safe(val: str) -> str:
    bad = not val or any(sep in val for sep in ("/", "\\", ".."))
    if bad:
        raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, val))
    return val


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _read_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def _cell_payload(cell_id: str) -> dict[str, Any]:
    cid = _safe(cell_id)
    cdir = _root() / "cells" / cid
    meta = _read_json(cdir / "meta.json")
    if meta is None:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, cid))
    return {
        "meta": meta,
        "trace": _read_json(cdir / "trace.json") or [],
        "eval": _read_json(cdir / "artifacts" / "eval.json") or {},
        "input": {
            "prompt": _read_text(cdir / "input" / "prompt.txt"),
            "has_plan_svg": (cdir / "input" / "plan.svg").is_file(),
            "spec": _read_json(cdir / "input" / "spec.json"),
            "case": _read_json(cdir / "input" / "case.json"),
        },
        "has_sheet_json": (cdir / "artifacts" / "sheet.json").is_file(),
        "has_sheet_raw": (cdir / "artifacts" / "sheet_raw.json").is_file(),
    }


def _svg_response(cell_id: str, rel: str) -> Response:
    cid = _safe(cell_id)
    text = _read_text(_root() / "cells" / cid / rel)
    if text is None:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, f"{cid}/{rel}"))
    return Response(content=text, media_type="image/svg+xml")


def _index_payload() -> dict[str, Any]:
    root = _root()
    data: dict[str, Any] = _read_json(root / "manifest.json") or {
        "title": "gf#749 · Смотровая матрица 1 дома (val, идёт прогон…)",
        "house_id": "st-54687",
        "split": "manual/val",
        "attempts_limit": 5,
        "weights": {
            "vocab_len": 684,
            "vocab_exact_match": True,
            "matches_final_manifest": True,
        },
        "models": {},
        "isolation": {},
    }
    cells_dir = root / "cells"
    if cells_dir.is_dir():
        disk_cells = sorted(
            (json.loads(p.read_text(encoding="utf-8")) for p in cells_dir.glob("*/meta.json")),
            key=lambda item: item["cell_id"],
        )
        if disk_cells:
            data["cells"] = disk_cells
    if not data.get("cells") and not (root / "manifest.json").is_file():
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, "manifest.json"))
    return data


def register(app: FastAPI) -> None:
    """Подключить `/frontier-preview` и `/api/frontier-preview/*` к FastAPI."""

    @app.get("/frontier-preview", response_class=FileResponse)
    def frontier_preview_page() -> FileResponse:
        return FileResponse(
            str(_STATIC.joinpath("frontier_preview.html")), media_type="text/html"
        )

    @app.get("/api/frontier-preview/index", response_model=FrontierPreviewIndex)
    def frontier_preview_index() -> FrontierPreviewIndex:
        return FrontierPreviewIndex.model_validate(_index_payload())

    @app.get("/api/frontier-preview/cell/{cell_id}", response_model=FrontierPreviewCell)
    def frontier_preview_cell(cell_id: str) -> FrontierPreviewCell:
        return FrontierPreviewCell.model_validate(_cell_payload(cell_id))

    @app.get(
        "/api/frontier-preview/cell/{cell_id}/svg",
        response_class=Response,
        responses={200: {"content": {"image/svg+xml": {}}}},
    )
    def frontier_preview_svg(cell_id: str) -> Response:
        return _svg_response(cell_id, "artifacts/sheet.svg")

    @app.get(
        "/api/frontier-preview/cell/{cell_id}/plan-svg",
        response_class=Response,
        responses={200: {"content": {"image/svg+xml": {}}}},
    )
    def frontier_preview_plan_svg(cell_id: str) -> Response:
        return _svg_response(cell_id, "input/plan.svg")

    @app.get(
        "/api/frontier-preview/cell/{cell_id}/house3d",
        response_model=FrontierPreviewHouse3D,
    )
    def frontier_preview_house3d(cell_id: str) -> FrontierPreviewHouse3D:
        cid = _safe(cell_id)
        data = _read_json(_root() / "cells" / cid / "artifacts" / "house3d.json")
        if data is None:
            raise HTTPException(404, refusal_record(Refusal.NO_RUN, f"{cid}/house3d.json"))
        return FrontierPreviewHouse3D.model_validate(data)
