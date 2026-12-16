"""Пресеты планов, загрузка SVG/PNG/OBJ в Studio (gf#536)."""

import base64
import binascii
import tempfile
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from genfacade import pipeline
from genfacade.config import Config
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.raster import raster_to_svg
from genfacade.schema import Mode, Refusal, refusal_record
from genfacade.viewer import responses

PLAN_TITLES: dict[str, str] = {
    "simple_house": "Прямоугольный 10×8 м (базовый)",
    "01_compact_8x7": "Компактный дачный 8×7 м",
    "02_wide_14x8": "Широкий коттедж 14×8 м",
    "03_square_10x10": "Квадратный 10×10 м",
    "04_barnhouse_15x7": "Вытянутый барнхаус 15×7 м",
    "05_L_classic_12x10": "Г-образный классический 12×10 м",
    "06_L_large_14x11": "Г-образный просторный 14×11 м",
    "07_L_mirror_11x9": "Г-образный зеркальный 11×9 м",
    "08_U_courtyard_14x10": "П-образный с двором 14×10 м",
    "09_U_wide_16x10": "П-образный широкий 16×10 м",
    "10_T_manor_14x11": "Т-образный усадебный 14×11 м",
    "11_T_compact_11x9": "Т-образный компактный 11×9 м",
    "12_bay_front_11x9": "С центральным эркером 11×9 м",
    "13_stepped_12x9": "Ступенчатый 12×9 м",
    "14_porch_recess_12x9": "С утопленным крыльцом 12×9 м",
    "15_cross_villa_13x13": "Крестообразная вилла 13×13 м",
}


class UploadPlanRequest(BaseModel):
    """Запрос генерации из загруженного файла (SVG, PNG/JPG план или 3D OBJ)."""

    filename: str
    content_b64: str
    text: str = ""
    mode: Mode = Mode.WITH_OPENINGS
    ref_photo_b64: str | None = None
    ref_filename: str = "reference.png"


def studio_plans(cfg: Config) -> dict[str, Path]:
    """Все планы для Studio: базовые `plans_dirs` + набор готовых пресетов `presets/`."""
    dirs: list[Path] = []
    for folder in cfg.viewer.paths.plans_dirs:
        dirs.append(folder)
        presets_dir = folder / "presets"
        if presets_dir.is_dir():
            dirs.append(presets_dir)
    found: dict[str, Path] = {}
    for directory in dirs:
        for svg_path in sorted(directory.glob("*.svg")):
            found.setdefault(svg_path.stem, svg_path)
    return found


def plan_entries(plans: dict[str, Path]) -> list[dict[str, str]]:
    """Список пресетов планов с человекочитаемыми подписями и ссылкой на SVG."""
    return [
        {"name": name, "title": PLAN_TITLES.get(name, name), "url": f"/api/plans/{name}"}
        for name in plans
    ]


def decode_upload_b64(raw: str) -> bytes:
    """Декодировать base64 (поддерживает data-URI префикс)."""
    payload = raw.split(",", 1)[1] if "," in raw else raw
    try:
        return base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(
            400, refusal_record(Refusal.INVALID_REQUEST, "Некорректный base64 файла")
        ) from exc


def _convert_via_temp[T](safe_name: str, raw: bytes, fn: Callable[[Path], T]) -> T:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td) / safe_name
        tmp_path.write_bytes(raw)
        try:
            return fn(tmp_path)
        except (PlanError, OSError, ValueError) as exc:
            raise HTTPException(
                400, refusal_record(Refusal.INVALID_REQUEST, str(exc))
            ) from exc


def decode_optional_ref(photo_b64: str | None, filename: str) -> tuple[bytes, str] | None:
    """Декодировать необязательный стартовый фото-референс или вернуть None."""
    if not photo_b64:
        return None
    raw = decode_upload_b64(photo_b64)
    if not raw:
        raise HTTPException(422, refusal_record(Refusal.INVALID_REQUEST, "пустой фото-референс"))
    return raw, Path(filename).name or "reference.png"


def start_uploaded_run(req: UploadPlanRequest, cfg: Config) -> Path:
    """Создать прогон из загруженного SVG, растрового PNG/JPG плана или 3D OBJ-модели."""
    raw = decode_upload_b64(req.content_b64)
    ref_photo = decode_optional_ref(req.ref_photo_b64, req.ref_filename)
    safe_name = Path(req.filename).name or "plan.svg"
    ext = Path(safe_name).suffix.lower()
    text = req.text.strip() or ("" if ref_photo else "двухэтажный загородный дом")

    if ext == ".svg":
        svg_text = raw.decode("utf-8", errors="replace")
        return _run_upload(safe_name, svg_text, text, req.mode, cfg, {}, ref_photo=ref_photo)

    if ext in pipeline.RASTER_SUFFIXES:
        svg_text = _convert_via_temp(safe_name, raw, raster_to_svg)
        saved_name = f"input_plan{ext}"
        out = _run_upload(safe_name, svg_text, text, req.mode, cfg,
                          {"plan_input": saved_name}, ref_photo=ref_photo)
        (out / saved_name).write_bytes(raw)
        return out

    if ext == ".obj":
        return _convert_via_temp(safe_name, raw, lambda path: _run_upload(
            safe_name, path, text, Mode.BLIND, cfg, {}, ref_photo=ref_photo))

    msg = f"Неподдерживаемый формат: {ext or 'без расширения'}"
    raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, msg))


def register(app: FastAPI, cfg: Config) -> None:
    """Подключить маршруты пресетов планов и загрузки SVG/PNG/OBJ."""

    @app.get("/api/studio/plans",
             response_model=list[responses.StudioPlan], response_model_exclude_unset=True)
    def studio_plans_api():
        return plan_entries(studio_plans(cfg))

    @app.post("/api/runs/upload",
              response_model=responses.Identifier, response_model_exclude_unset=True)
    def start_upload(req: UploadPlanRequest):
        return {"id": start_uploaded_run(req, cfg).name}


def _run_upload(
    plan_name: str,
    svg_text: str | Path,
    text: str,
    mode: Mode,
    cfg: Config,
    extra_meta: dict[str, object],
    *,
    ref_photo: tuple[bytes, str] | None = None,
) -> Path:
    run = pipeline.PlanRun(plan=plan_name, text=text, mode=mode)
    out = pipeline.new_run_dir(cfg.viewer.paths.runs_dir, Path(plan_name).stem)
    try:
        return pipeline.generate(run, svg_text, out, cfg, extra_meta=extra_meta,
                                 ref_photo=ref_photo)
    except pipeline.REFUSALS as exc:
        raise HTTPException(400, exc.record()) from exc
