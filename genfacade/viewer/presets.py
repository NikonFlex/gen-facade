"""Пресеты планов, загрузка SVG/PNG/OBJ и подключение Step 1 LoRA на старте Studio (gf#536)."""

import base64
import binascii
import json
import tempfile
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from genfacade import edit, pipeline
from genfacade.config import Config
from genfacade.models.step1_lora import predictor_from_env
from genfacade.models.step1_schema import extract_step1_state
from genfacade.plan import mesh3d
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.raster import raster_to_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import Mode, Plan, Refusal, refusal_record
from genfacade.viewer.edit import HISTORY_FILE, VERSIONS_DIR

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

_RASTER_EXTS = frozenset({".png", ".jpg", ".jpeg"})
_WALL_PX = 15
_PAD_PX = 100


class UploadPlanRequest(BaseModel):
    """Запрос генерации из загруженного файла (SVG, PNG/JPG план или 3D OBJ)."""

    filename: str
    content_b64: str
    text: str = ""
    mode: Mode = Mode.WITH_OPENINGS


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


def plan_to_svg(plan: Plan) -> str:
    """Перевести ортогональный контур `Plan` (из 3D OBJ) в валидный SVG-план."""
    pts = [(round(x * 100), round(y * 100)) for x, y in plan.outline]
    min_x = min(x for x, _ in pts)
    min_y = min(y for _, y in pts)
    shifted = [(x - min_x + _PAD_PX, y - min_y + _PAD_PX) for x, y in pts]
    max_x = max(x for x, _ in shifted) + _PAD_PX + _WALL_PX
    max_y = max(y for _, y in shifted) + _PAD_PX + _WALL_PX
    rects: list[str] = []
    n = len(shifted)
    for i in range(n):
        x0, y0 = shifted[i]
        x1, y1 = shifted[(i + 1) % n]
        if y0 == y1:
            xa, xb = min(x0, x1), max(x0, x1)
            rects.append(
                f'<rect x="{xa}" y="{y0}" width="{xb - xa + _WALL_PX}" '
                f'height="{_WALL_PX}" fill="#000000" />'
            )
        else:
            ya, yb = min(y0, y1), max(y0, y1)
            rects.append(
                f'<rect x="{x0}" y="{ya}" width="{_WALL_PX}" '
                f'height="{yb - ya + _WALL_PX}" fill="#000000" />'
            )
    body = "\n".join(rects)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{max_x}" height="{max_y}" '
        f'viewBox="0 0 {max_x} {max_y}">\n{body}\n</svg>\n'
    )


def apply_step1_if_loaded(folder: Path, prompt: str, cfg: Config) -> None:
    """Если подключён обученный адаптер Step 1 QLoRA, применить его на старте прогона."""
    predictor = predictor_from_env()
    if not predictor.has_adapter() or not prompt.strip():
        return
    sheet = pipeline.read_sheet(folder)
    if sheet is None:
        return
    state = extract_step1_state(sheet)
    response = predictor.predict(prompt, state, cfg)
    result = edit.apply_edit(sheet, response, cfg)
    if result.changed:
        (folder / pipeline.SHEET_JSON).write_text(
            result.sheet.model_dump_json(indent=2), encoding="utf-8"
        )
        (folder / pipeline.SPEC).write_text(
            result.sheet.spec.model_dump_json(indent=2), encoding="utf-8"
        )
        (folder / pipeline.SHEET).write_text(sheet_svg(result.sheet, cfg), encoding="utf-8")
    _record_step1_meta(folder, prompt, result.reply, result.unsupported)


def _record_step1_meta(
    folder: Path, prompt: str, reply: str, unsupported: list[str]
) -> None:
    meta_path = folder / pipeline.META
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["step1_model"] = "qlora-v3"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    vdir = folder / VERSIONS_DIR
    vdir.mkdir(exist_ok=True)
    hist_path = vdir / HISTORY_FILE
    if not hist_path.is_file():
        sheet = pipeline.read_sheet(folder)
        if sheet is not None:
            (vdir / "v1.json").write_text(sheet.model_dump_json(indent=2), encoding="utf-8")
        hist = {
            "current": 1,
            "versions": [
                {"version": 1, "prompt": prompt, "reply": reply, "unsupported": unsupported}
            ],
        }
        hist_path.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")


def _update_meta(folder: Path, updates: dict[str, object]) -> None:
    meta_path = folder / pipeline.META
    if not meta_path.is_file():
        return
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.update(updates)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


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


def start_uploaded_run(req: UploadPlanRequest, cfg: Config) -> Path:
    """Создать прогон из загруженного SVG, растрового PNG/JPG плана или 3D OBJ-модели."""
    raw = decode_upload_b64(req.content_b64)
    safe_name = Path(req.filename).name or "plan.svg"
    ext = Path(safe_name).suffix.lower()
    text = req.text.strip() or "двухэтажный загородный дом"

    if ext == ".svg":
        svg_text = raw.decode("utf-8", errors="replace")
        return _run_and_apply(safe_name, svg_text, text, req.mode, cfg, {})

    if ext in _RASTER_EXTS:
        svg_text = _convert_via_temp(safe_name, raw, raster_to_svg)
        saved_name = f"input_plan{ext}"
        out = _run_and_apply(safe_name, svg_text, text, req.mode, cfg, {"plan_input": saved_name})
        (out / saved_name).write_bytes(raw)
        return out

    if ext == ".obj":
        plan, _eaves = _convert_via_temp(safe_name, raw, mesh3d.mesh_to_plan)
        svg_text = plan_to_svg(plan)
        out = _run_and_apply(
            safe_name,
            svg_text,
            text,
            Mode.BLIND,
            cfg,
            {"source_obj": safe_name, "input_obj": "input_model.obj"},
        )
        (out / "input_model.obj").write_bytes(raw)
        return out

    msg = f"Неподдерживаемый формат: {ext or 'без расширения'}"
    raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, msg))


def register(app: FastAPI, cfg: Config) -> None:
    """Подключить маршруты пресетов планов и загрузки SVG/PNG/OBJ."""

    @app.get("/api/studio/plans")
    def studio_plans_api() -> list[dict[str, str]]:
        return plan_entries(studio_plans(cfg))

    @app.post("/api/runs/upload")
    def start_upload(req: UploadPlanRequest) -> dict[str, str]:
        return {"id": start_uploaded_run(req, cfg).name}


def _run_and_apply(
    plan_name: str,
    svg_text: str,
    text: str,
    mode: Mode,
    cfg: Config,
    extra_meta: dict[str, object],
) -> Path:
    run = pipeline.PlanRun(plan=plan_name, text=text, mode=mode)
    out = pipeline.new_run_dir(cfg.viewer.paths.runs_dir, Path(plan_name).stem)
    try:
        folder = pipeline.generate(run, svg_text, out, cfg)
    except pipeline.REFUSALS as exc:
        raise HTTPException(400, exc.record()) from exc
    if extra_meta:
        _update_meta(folder, extra_meta)
    apply_step1_if_loaded(folder, text, cfg)
    return folder
