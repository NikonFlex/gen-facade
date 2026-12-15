"""API итеративного редактирования дома и истории версий в Studio (gf#573).

Маршруты поверх папки прогона:
- `GET /api/runs/{run_id}/versions` — текущая версия и история правок;
- `POST /api/runs/{run_id}/edit` — применить текстовую правку через модель шага 1;
- `POST /api/runs/{run_id}/edit-reference` — изменить дом по фото;
- `POST /api/runs/{run_id}/versions/{version}/restore` — откатить лист на выбранную версию.
"""

import base64
import binascii
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, TypeAdapter

from genfacade import edit, edit_summary, local_edit, native_edit, pipeline, revisions, window_edit
from genfacade.config import Config
from genfacade.metrics.reference import palette_similarity
from genfacade.models import bridge
from genfacade.models.reference_palette import ReferencePalette
from genfacade.models.step1_lora import predictor_from_env
from genfacade.models.step1_reference import reference_predictor_from_env
from genfacade.models.step1_schema import Step1Response, extract_step1_state
from genfacade.models.stub import ModelError
from genfacade.plan.genplan_svg import PlanError
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import FacadeSheet, Refusal, refusal_record
from genfacade.viewer import responses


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

    @app.get("/api/runs/{run_id}/versions",
             response_model=responses.VersionsResponse, response_model_exclude_unset=True)
    def list_versions(run_id: str):
        folder = resolve(run_id)
        with revisions.locked(folder, shared=True):
            return _versions_payload(folder)

    @app.post("/api/runs/{run_id}/edit",
              response_model=responses.EditBundleResponse, response_model_exclude_unset=True)
    def edit_run(run_id: str, body: EditRequest):
        folder = resolve(run_id)
        with revisions.locked(folder):
            return _handle_edit(folder, cfg, body.prompt)

    @app.post("/api/runs/{run_id}/edit-reference",
              response_model=responses.ReferenceBundle, response_model_exclude_unset=True)
    def edit_reference(run_id: str, body: ReferenceEditRequest):
        encoded = body.photo_b64.split(",", 1)[-1]
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise HTTPException(
                422, refusal_record(Refusal.INVALID_REQUEST, "invalid base64 photo")
            ) from exc
        if not raw:
            raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, "empty photo"))
        folder = resolve(run_id)
        with revisions.locked(folder):
            return _handle_reference_edit(folder, cfg, raw, body.prompt, body.filename)

    @app.post("/api/runs/{run_id}/versions/{version}/restore",
              response_model=responses.Restored, response_model_exclude_unset=True)
    def restore_version(run_id: str, version: int):
        folder = resolve(run_id)
        with revisions.locked(folder):
            return _handle_restore(folder, cfg, version)


def _resolve_run(cfg: Config, run_id: str) -> Path:
    folder = cfg.viewer.paths.runs_dir / run_id
    if not pipeline.RUN_ID.match(run_id) or not (folder / pipeline.META).exists():
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, run_id))
    return folder


def _read_sheet_or_404(folder: Path) -> FacadeSheet:
    loaded = pipeline.read_sheet_locked(folder)
    if loaded is None:
        raise HTTPException(404, refusal_record(Refusal.NO_SHEET, folder.name))
    return loaded


def _versions_payload(folder: Path) -> dict:
    if pipeline.read_sheet_locked(folder) is None:
        return {"current": 0, "versions": []}
    return revisions.history(folder)


def _house(sheet: FacadeSheet, cfg: Config) -> dict[str, object]:
    try:
        return house_3d(sheet, cfg)
    except PlanError as exc:
        raise HTTPException(404, refusal_record(Refusal.HOUSE_NOT_BUILT, str(exc))) from exc


def _handle_edit(folder: Path, cfg: Config, prompt: str) -> dict[str, object]:
    sheet = _read_sheet_or_404(folder)
    if native_edit.enabled():
        return _model_edit(folder, cfg, sheet, prompt)
    history = revisions.history(folder)
    current = history["current"]
    previous = history["versions"][current - 1].get("prompt", "") if current > 1 else ""
    resolved = local_edit.resolve(prompt, previous)
    response = edit.guard_prompt(prompt) or window_edit.request(prompt, sheet)
    if response is not None:
        return _apply_and_persist(folder, cfg, sheet, prompt, response)
    if not resolved:
        response = Step1Response(reply="Уточни, какой элемент дома изменить.")
    else:
        state = extract_step1_state(sheet)
        response = predictor_from_env().predict(resolved, state, cfg)
        response = local_edit.constrain(resolved, sheet, response, cfg)
    return _apply_and_persist(folder, cfg, sheet, prompt, response)


def _model_edit(folder: Path, cfg: Config, sheet: FacadeSheet, prompt: str) -> dict[str, object]:
    guarded = edit.guard_prompt(prompt)
    if guarded and "prompt_injection" in guarded.unsupported:
        return _apply_and_persist(folder, cfg, sheet, prompt, guarded)
    history, previous = native_edit.context(folder)
    try:
        answer = predictor_from_env().infer_only(prompt, native_edit.state(sheet, history))
        result = native_edit.execute(sheet, answer, cfg, previous)
    except ModelError as exc:
        raise HTTPException(503, exc.record()) from exc
    except ValueError as exc:
        return _apply_and_persist(folder, cfg, sheet, prompt, Step1Response(reply=str(exc)))
    return _publish(folder, cfg, prompt, result, False)


def _save_reference_photo(folder: Path, photo_bytes: bytes, filename: str) -> str:
    """Сохранить фото-референс под версионным именем и продублировать в reference.<ext>."""
    ext = Path(filename).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    next_ver = len(revisions.history(folder)["versions"]) + 1
    versioned = f"reference_v{next_ver:03d}{ext}"
    (folder / versioned).write_bytes(photo_bytes)
    (folder / f"reference{ext}").write_bytes(photo_bytes)
    return versioned


def _handle_reference_edit(
    folder: Path,
    cfg: Config,
    photo_bytes: bytes,
    prompt: str,
    filename: str,
) -> dict[str, object]:
    sheet = _read_sheet_or_404(folder)
    guarded = edit.guard_prompt(prompt)
    if guarded and "prompt_injection" in guarded.unsupported:
        raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, guarded.reply))
    state = extract_step1_state(sheet)
    try:
        if session := bridge.current.get():
            payload = session.request("/reference", prompt=prompt, state=state,
                                      photo=base64.b64encode(photo_bytes).decode())
            response = Step1Response.model_validate(payload["answer"])
            ref_pal = TypeAdapter(ReferencePalette).validate_python(payload["palette"])
        else:
            response, ref_pal = reference_predictor_from_env().predict(
                photo_bytes, prompt, state, cfg
            )
    except OSError as exc:
        raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, str(exc))) from exc
    ref_file = _save_reference_photo(folder, photo_bytes, filename)
    label = f"📷 {filename}" + (f": {prompt.strip()}" if prompt.strip() else "")
    payload = _apply_and_persist(folder, cfg, sheet, label, response, reference_file=ref_file)
    updated_sheet = _read_sheet_or_404(folder)
    payload["palette_similarity"] = palette_similarity(ref_pal.colors, updated_sheet)
    return payload


def _apply_and_persist(
    folder: Path,
    cfg: Config,
    sheet: FacadeSheet,
    prompt_label: str,
    response: Step1Response,
    *,
    reference_file: str | None = None,
) -> dict[str, object]:
    if "prompt_injection" in response.unsupported:
        response = Step1Response(unsupported=["prompt_injection"], reply="Запрос отклонён.")
    try:
        result = edit.apply_edit(sheet, response, cfg)
    except ValueError as exc:
        raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, str(exc))) from exc

    if not response._windows and (not response.patch.is_empty() or response.wall_ops):
        reply = edit_summary.describe(sheet, result.sheet, cfg, response.patch.shutters)
        result = replace(result, reply=reply)
    return _publish(folder, cfg, prompt_label, result, response.fallback,
                    reference_file=reference_file)


def _publish(folder: Path, cfg: Config, prompt_label: str, result: edit.EditResult,
             fallback: bool, *, reference_file: str | None = None) -> dict[str, object]:
    house = _house(result.sheet, cfg)
    reply = result.reply
    if result.changed:
        message = revisions.entry(prompt_label, reply, result.unsupported)
        message["step1_fallback"] = fallback
        message["parent"] = revisions.history(folder)["current"]
        if reference_file:
            message["reference_file"] = reference_file
        svg, history = pipeline.save_revision(folder, result.sheet, cfg, message)
    else:
        svg, history = sheet_svg(result.sheet, cfg), revisions.history(folder)
    return {
        "svg": svg,
        "house3d": house,
        "reply": reply,
        "unsupported": result.unsupported,
        "step1_fallback": fallback,
        "changed": result.changed,
        "version": history["current"],
        "versions": history["versions"],
        "harmony_score": result.harmony_score,
        "environment": result.environment,
    }


def _handle_restore(folder: Path, cfg: Config, version: int) -> dict[str, object]:
    history = _versions_payload(folder)
    snapshot = folder / revisions.snapshot(version)
    if version == 1 and not snapshot.exists():
        snapshot = folder / revisions.LEGACY_FIRST
        if not (folder / revisions.HISTORY).exists():
            snapshot = folder / pipeline.SHEET_JSON
    if not snapshot.is_file() or not any(v["version"] == version for v in history["versions"]):
        raise HTTPException(404, refusal_record(Refusal.NO_SHEET, f"v{version}"))
    sheet = FacadeSheet.model_validate_json(snapshot.read_bytes())
    house = _house(sheet, cfg)
    svg, history = pipeline.save_revision(folder, sheet, cfg, version)
    return {
        "svg": svg,
        "house3d": house,
        "version": version,
        "versions": history["versions"],
        "harmony_score": edit.sheet_harmony(sheet),
    }
