"""API итеративного редактирования дома и истории версий в Studio (gf#573).

Три маршрута поверх папки прогона:
- `GET /api/runs/{run_id}/versions` — текущая версия и история правок;
- `POST /api/runs/{run_id}/edit` — применить текстовую правку через `stub_edit` + `apply_edit`;
- `POST /api/runs/{run_id}/versions/{version}/restore` — откатить лист на выбранную версию.
"""

import base64
import binascii
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from genfacade import edit, pipeline
from genfacade.config import Config
from genfacade.metrics.reference import palette_similarity
from genfacade.models.step1_lora import predictor_from_env
from genfacade.models.step1_reference import reference_predictor_from_env
from genfacade.models.step1_schema import Step1Response, extract_step1_state
from genfacade.plan.genplan_svg import PlanError
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import FacadeSheet, Refusal, refusal_record

VERSIONS_DIR = "versions"
HISTORY_FILE = "history.json"


class EditRequest(BaseModel):
    """Запрос на текстовую правку дома в чате Studio."""

    prompt: str = Field(min_length=1)


class ReferenceEditRequest(BaseModel):
    """Запрос на правку дома по фото-референсу (base64 data-URL или сырой base64)."""

    photo_b64: str = Field(min_length=1)
    filename: str = "reference.png"
    prompt: str = ""


def register(
    app: FastAPI,
    cfg: Config,
    run_dir: Callable[[str], Path] | None = None,
) -> None:
    """Подключить маршруты чата правок и версий к FastAPI-приложению."""
    resolve = run_dir if run_dir is not None else lambda run_id: _resolve_run(cfg, run_id)

    @app.get("/api/runs/{run_id}/versions")
    def list_versions(run_id: str) -> dict[str, object]:
        return _versions_payload(resolve(run_id))

    @app.post("/api/runs/{run_id}/edit")
    def edit_run(run_id: str, body: EditRequest) -> dict[str, object]:
        return _handle_edit(resolve(run_id), cfg, body.prompt)

    @app.post("/api/runs/{run_id}/edit-reference")
    def edit_reference(run_id: str, body: ReferenceEditRequest) -> dict[str, object]:
        encoded = body.photo_b64.split(",", 1)[-1]
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise HTTPException(
                422, refusal_record(Refusal.INVALID_REQUEST, "invalid base64 photo")
            ) from exc
        if not raw:
            raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, "empty photo"))
        return _handle_reference_edit(resolve(run_id), cfg, raw, body.prompt, body.filename)

    @app.post("/api/runs/{run_id}/versions/{version}/restore")
    def restore_version(run_id: str, version: int) -> dict[str, object]:
        return _handle_restore(resolve(run_id), cfg, version)


def _resolve_run(cfg: Config, run_id: str) -> Path:
    folder = cfg.viewer.paths.runs_dir / run_id
    if not pipeline.RUN_ID.match(run_id) or not (folder / pipeline.META).exists():
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, run_id))
    return folder


def _read_sheet_or_404(folder: Path) -> FacadeSheet:
    loaded = pipeline.read_sheet(folder)
    if loaded is None:
        raise HTTPException(404, refusal_record(Refusal.NO_SHEET, folder.name))
    return loaded


def _version_path(folder: Path, version: int) -> Path:
    return folder / VERSIONS_DIR / f"v{version:03d}.json"


def _history_path(folder: Path) -> Path:
    return folder / VERSIONS_DIR / HISTORY_FILE


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _load_history(folder: Path) -> dict[str, object]:
    hpath = _history_path(folder)
    if hpath.is_file():
        return json.loads(hpath.read_text(encoding="utf-8"))
    return {"current": 0, "versions": []}


def _save_history(folder: Path, data: dict[str, object]) -> None:
    vdir = folder / VERSIONS_DIR
    vdir.mkdir(parents=True, exist_ok=True)
    _history_path(folder).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _ensure_initial_version(folder: Path, sheet: FacadeSheet) -> dict[str, object]:
    history = _load_history(folder)
    versions = history.get("versions")
    if isinstance(versions, list) and versions:
        return history
    vdir = folder / VERSIONS_DIR
    vdir.mkdir(parents=True, exist_ok=True)
    _version_path(folder, 1).write_text(sheet.model_dump_json(indent=2), encoding="utf-8")
    initial: dict[str, object] = {
        "current": 1,
        "versions": [
            {
                "version": 1,
                "prompt": "",
                "reply": "Исходная версия дома.",
                "unsupported": [],
                "timestamp": _now_iso(),
            }
        ],
    }
    _save_history(folder, initial)
    return initial


def _versions_payload(folder: Path) -> dict[str, object]:
    sheet = pipeline.read_sheet(folder)
    if sheet is None:
        return _load_history(folder)
    return _ensure_initial_version(folder, sheet)


def _persist_sheet(folder: Path, sheet: FacadeSheet, svg: str) -> None:
    (folder / pipeline.SHEET_JSON).write_text(sheet.model_dump_json(indent=2), encoding="utf-8")
    (folder / pipeline.SHEET).write_text(svg, encoding="utf-8")


def _render_bundle(sheet: FacadeSheet, cfg: Config) -> tuple[str, dict[str, object]]:
    try:
        return sheet_svg(sheet, cfg), house_3d(sheet, cfg)
    except PlanError as exc:
        raise HTTPException(404, refusal_record(Refusal.HOUSE_NOT_BUILT, str(exc))) from exc


def _handle_edit(folder: Path, cfg: Config, prompt: str) -> dict[str, object]:
    sheet = _read_sheet_or_404(folder)
    state = extract_step1_state(sheet)
    response = predictor_from_env().predict(prompt, state, cfg)
    return _apply_and_persist(folder, cfg, sheet, prompt, response)


def _handle_reference_edit(
    folder: Path,
    cfg: Config,
    photo_bytes: bytes,
    prompt: str,
    filename: str,
) -> dict[str, object]:
    sheet = _read_sheet_or_404(folder)
    state = extract_step1_state(sheet)
    try:
        response, ref_pal = reference_predictor_from_env().predict(
            photo_bytes, prompt, state, cfg
        )
    except OSError as exc:
        raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, str(exc))) from exc
    ext = Path(filename).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    (folder / f"reference{ext}").write_bytes(photo_bytes)
    label = f"📷 {filename}" + (f": {prompt.strip()}" if prompt.strip() else "")
    payload = _apply_and_persist(folder, cfg, sheet, label, response)
    updated_sheet = _read_sheet_or_404(folder)
    payload["palette_similarity"] = palette_similarity(ref_pal.colors, updated_sheet)
    return payload


def _apply_and_persist(
    folder: Path,
    cfg: Config,
    sheet: FacadeSheet,
    prompt_label: str,
    response: Step1Response,
) -> dict[str, object]:
    history = _ensure_initial_version(folder, sheet)
    raw_versions = history.get("versions")
    versions: list[dict[str, object]] = raw_versions if isinstance(raw_versions, list) else []

    try:
        result = edit.apply_edit(sheet, response, cfg)
    except ValueError as exc:
        raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, str(exc))) from exc

    svg, house = _render_bundle(result.sheet, cfg)
    raw_current = history.get("current")
    current = raw_current if isinstance(raw_current, int) else 1

    if result.changed:
        next_version = len(versions) + 1
        _version_path(folder, next_version).write_text(
            result.sheet.model_dump_json(indent=2),
            encoding="utf-8",
        )
        _persist_sheet(folder, result.sheet, svg)
        versions.append({
            "version": next_version,
            "prompt": prompt_label,
            "reply": result.reply,
            "unsupported": result.unsupported,
            "timestamp": _now_iso(),
        })
        current = next_version
        history["current"] = current
        history["versions"] = versions
        _save_history(folder, history)

    return {
        "svg": svg,
        "house3d": house,
        "reply": result.reply,
        "unsupported": result.unsupported,
        "changed": result.changed,
        "version": current,
        "versions": versions,
        "harmony_score": result.harmony_score,
        "environment": result.environment,
    }


def _handle_restore(folder: Path, cfg: Config, version: int) -> dict[str, object]:
    snapshot = _version_path(folder, version)
    if not snapshot.is_file():
        raise HTTPException(404, refusal_record(Refusal.NO_SHEET, f"v{version}"))
    sheet = FacadeSheet.model_validate_json(snapshot.read_text(encoding="utf-8"))
    svg, house = _render_bundle(sheet, cfg)
    _persist_sheet(folder, sheet, svg)

    history = _ensure_initial_version(folder, sheet)
    history["current"] = version
    _save_history(folder, history)

    return {
        "svg": svg,
        "house3d": house,
        "version": version,
        "versions": history["versions"],
        "harmony_score": edit.sheet_harmony(sheet),
    }
