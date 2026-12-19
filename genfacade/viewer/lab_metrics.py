"""Тонкие маршруты `/api/lab/metrics/*` для вкладки «Метрики» в Lab (gf#739).

Отдают канонический индекс `metrics_hub.json`, 2D SVG-листы, 3D-геометрию (`house_3d`),
PNG-изображения и 47-строчный дифф `FacadeBench 0.2.1` по любому из 64 домов `manual/test`,
12 домов `Blender vs GPT`, 3 домов фото-домена и 17 кейсов сквозного пилота `e2e`.
"""

import json
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from genfacade import pipeline
from genfacade.config import Config
from genfacade.render import house3d, svg
from genfacade.schema import FacadeSheet, Refusal, refusal_record
from genfacade.viewer import lab_metrics_responses
from genfacade.viewer.house_response import House3dResponse

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_HUB = Path(__file__).resolve().parent / "metrics_hub.json"
_DEFAULT_FINAL = Path("/root/.bb/thread-storage/thr_pmj9d34ggr/final")
_DEFAULT_BLENDER = Path("/root/.bb/thread-storage/thr_32xhug5z6i/final")
_DEFAULT_PHOTO = Path("/root/.bb/thread-storage/thr_32xhug5z6i/photo")
_ALLOWED_METHODS = frozenset({
    "gpt", "axes", "grid", "genplan", "anchor",
    "owl", "owl-snap", "seg", "seg-snap", "svgseg", "svgseg-snap",
    "manual", "random",
})


def _require_safe(val: str) -> str:
    if not val or "/" in val or "\\" in val or ".." in val:
        raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, val))
    return val


def _hub_path() -> Path:
    env = os.environ.get("GENFACADE_METRICS_HUB")
    return Path(env) if env else _DEFAULT_HUB


def _media_dir(env_name: str, folder: str, default: Path) -> Path:
    env = os.environ.get(env_name)
    if env:
        return Path(env)
    for root in (Path("data"), Path("outputs")):
        path = root / "metrics" / folder
        if path.is_dir():
            return path
    return default


def _final_dir() -> Path:
    return _media_dir("GENFACADE_METRICS_FINAL_DIR", "final", _DEFAULT_FINAL)


def _blender_dir() -> Path:
    return _media_dir("GENFACADE_METRICS_BLENDER_DIR", "blender", _DEFAULT_BLENDER)


def _photo_dir() -> Path:
    return _media_dir("GENFACADE_METRICS_PHOTO_DIR", "photo", _DEFAULT_PHOTO)


def _readable(path: Path) -> bool:
    # В контейнере и CI каталог хранилища BB может быть закрыт для пользователя Lab.
    try:
        return path.is_file() and os.access(path, os.R_OK)
    except PermissionError:
        return False


def _read_json(path: Path) -> dict[str, object] | None:
    if not _readable(path):
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


def _load_hub() -> dict[str, object]:
    data = _read_json(_hub_path())
    if data is None:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, "metrics_hub.json"))
    return data


def _require_method(method: str) -> str:
    if method not in _ALLOWED_METHODS:
        raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, method))
    return method


def _require_house_id(house_id: str) -> str:
    return _require_safe(house_id)


def _load_sheet(path: Path, ref: str) -> FacadeSheet:
    if not _readable(path):
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, ref))
    try:
        return FacadeSheet.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, ref)) from exc


def _fmt_val(val: object) -> str:
    if val is None:
        return "—"
    if isinstance(val, float):
        return f"{val:.3f}".rstrip("0").rstrip(".")
    return str(val)


def _format_issues(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw[:6]:
        if isinstance(item, dict):
            msg = item.get("message") or item.get("text") or item.get("code") or str(item)
            out.append(str(msg))
        else:
            out.append(str(item))
    return out


def _build_check_diff(
    left_rep: dict[str, object] | None, right_rep: dict[str, object] | None
) -> list[dict[str, object]]:
    l_checks = left_rep.get("checks") if isinstance(left_rep, dict) else None
    r_checks = right_rep.get("checks") if isinstance(right_rep, dict) else None
    l_map = l_checks if isinstance(l_checks, dict) else {}
    r_map = r_checks if isinstance(r_checks, dict) else {}
    keys = list(dict.fromkeys([*l_map.keys(), *r_map.keys()]))
    rows: list[dict[str, object]] = []
    for cid in keys:
        lc_raw = l_map.get(cid)
        rc_raw = r_map.get(cid)
        lc: dict[str, object] = lc_raw if isinstance(lc_raw, dict) else {}
        rc: dict[str, object] = rc_raw if isinstance(rc_raw, dict) else {}
        meta = lc or rc
        l_st = str(lc.get("status") or "—")
        r_st = str(rc.get("status") or "—")
        l_val = _fmt_val(lc.get("value"))
        r_val = _fmt_val(rc.get("value"))
        rows.append({
            "id": str(cid),
            "title": str(meta.get("title") or cid),
            "group": str(meta.get("group") or ""),
            "hard": bool(meta.get("hard")),
            "unit": str(meta.get("unit") or ""),
            "left_status": l_st,
            "left_value": l_val,
            "left_issues": _format_issues(lc.get("issues")),
            "right_status": r_st,
            "right_value": r_val,
            "right_issues": _format_issues(rc.get("issues")),
            "changed": l_st != r_st or l_val != r_val,
        })
    return rows


def _f1_triple(triple: object) -> float | None:
    if not isinstance(triple, list) or len(triple) < 3:
        return None
    tp, fp, fn = int(triple[0]), int(triple[1]), int(triple[2])
    denom = 2 * tp + fp + fn
    return round((2.0 * tp) / denom, 4) if denom > 0 else 0.0


def _house_media(
    folder: Path, hid: str, refused: bool
) -> lab_metrics_responses.MediaAvailability:
    has_3d = not refused and _readable(folder / f"{hid}.json")
    return lab_metrics_responses.MediaAvailability(
        refused=refused,
        has_3d=has_3d,
        has_sheet=has_3d or (not refused and _readable(folder / f"{hid}.svg")),
        has_preview=not refused and _readable(folder / f"{hid}.png"),
    )


def _side_summary(
    final_dir: Path, mode: str, method: str, house_id: str
) -> dict[str, object]:
    scores_doc = _read_json(final_dir / "scores" / mode / f"{method}.json") or {}
    sc_raw = scores_doc.get(house_id)
    sc = sc_raw if isinstance(sc_raw, dict) else {}
    ref = sc.get("refusal")
    mdir = final_dir / mode / method
    media = _house_media(mdir, house_id, sc.get("status") == "REFUSED" or bool(ref))
    return {
        "method": method,
        "status": str(sc.get("status") or "UNKNOWN"),
        "window_f1": _f1_triple(sc.get("window")),
        "door_f1": _f1_triple(sc.get("door")),
        "fails": [str(f) for f in sc.get("fails", [])] if isinstance(sc.get("fails"), list) else [],
        "refusal_code": str(ref["code"]) if isinstance(ref, dict) and ref.get("code") else None,
        "refusal_text": str(ref["text"]) if isinstance(ref, dict) and ref.get("text") else None,
        "refusal_detail": (
            str(ref["detail"]) if isinstance(ref, dict) and ref.get("detail") else None
        ),
        "has_svg": media.has_sheet,
        "has_3d": media.has_3d,
        "has_png": media.has_preview,
    }


def _diff_response(
    house_id: str,
    mode: str,
    left: dict[str, object],
    right: dict[str, object],
    checks: list[dict[str, object]],
) -> dict[str, object]:
    return {
        "house_id": house_id,
        "mode": mode,
        "left": left,
        "right": right,
        "total_checks": len(checks),
        "changed_checks": sum(1 for c in checks if c["changed"]),
        "checks": checks,
    }


def _house_diff(mode: str, house_id: str, left: str, right: str) -> dict[str, object]:
    final = _final_dir()
    l_rep = _read_json(final / "reports" / mode / left / f"{house_id}.json")
    r_rep = _read_json(final / "reports" / mode / right / f"{house_id}.json")
    return _diff_response(
        house_id,
        mode,
        _side_summary(final, mode, left, house_id),
        _side_summary(final, mode, right, house_id),
        _build_check_diff(l_rep, r_rep),
    )


def _blender_side(method: str, exists: bool) -> dict[str, object]:
    return {
        "method": method,
        "status": "PASS" if exists else "UNKNOWN",
        "has_svg": exists,
        "has_3d": exists,
    }


def _blender_diff(house_id: str) -> dict[str, object]:
    bdir = _blender_dir()
    l_ok = _readable(bdir / "blender" / f"{house_id}.json")
    r_ok = _readable(bdir / "gpt" / f"{house_id}.json")
    if not l_ok and not r_ok:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, house_id))
    comp = _read_json(bdir / "comparison.json")
    return _diff_response(
        house_id,
        "blender12",
        _blender_side("blender", l_ok),
        _blender_side("gpt", r_ok),
        _blender_checks_from_comparison(comp),
    )


def _blender_checks_from_comparison(comp: dict[str, object] | None) -> list[dict[str, object]]:
    if not isinstance(comp, dict) or not isinstance(comp.get("methods"), dict):
        return []
    methods = comp["methods"]
    b_metrics = methods.get("blender", {}).get("metrics", {}) if isinstance(methods, dict) else {}
    g_metrics = methods.get("gpt", {}).get("metrics", {}) if isinstance(methods, dict) else {}
    keys = sorted(set(b_metrics.keys()) | set(g_metrics.keys()))
    rows: list[dict[str, object]] = []
    for cid in keys:
        bm = b_metrics.get(cid, {})
        gm = g_metrics.get(cid, {})
        l_st = next(iter(bm.get("counts", {}).keys()), "—")
        r_st = next(iter(gm.get("counts", {}).keys()), "—")
        l_val = _fmt_val(bm.get("median"))
        r_val = _fmt_val(gm.get("median"))
        rows.append({
            "id": str(cid),
            "title": str(cid),
            "group": "blender12",
            "hard": l_st == "PASS" or r_st == "PASS",
            "unit": "",
            "left_status": str(l_st),
            "left_value": l_val,
            "left_issues": [],
            "right_status": str(r_st),
            "right_value": r_val,
            "right_issues": [],
            "changed": l_st != r_st or l_val != r_val,
        })
    return rows


def _find_e2e_plan(case_id: str) -> Path:
    hub = _load_hub()
    e2e = hub.get("e2e17")
    cases = e2e.get("cases", []) if isinstance(e2e, dict) else []
    for item in cases:
        if isinstance(item, dict) and item.get("id") == case_id:
            rel = str(item.get("plan") or "")
            cand = (_REPO_ROOT / rel).resolve()
            if _readable(cand) and cand.is_relative_to(_REPO_ROOT):
                return cand
    raise HTTPException(404, refusal_record(Refusal.NO_RUN, case_id))


def _find_e2e_sheet(case_id: str) -> Path | None:
    env = os.getenv("GENFACADE_METRICS_E2E_DIR")
    roots = list(dict.fromkeys((Path.cwd(), _REPO_ROOT)))
    folders = [Path(env)] if env else []
    folders.extend(root / base / "metrics/e2e" for base in ("data", "outputs") for root in roots)
    for root in roots:
        folders.extend(sorted((root / "outputs").glob("e2e-pilot*")))
    for folder in folders:
        for name in ("06_sheet.json", pipeline.SHEET_JSON):
            path = folder / case_id / name
            if _readable(path):
                return path
    return None


def _register_house_routes(app: FastAPI, cfg: Config) -> None:
    @app.get(
        "/api/lab/metrics/house/{mode}/{house_id}/diff",
        response_model=lab_metrics_responses.HouseDiffResponse,
        response_model_exclude_unset=True,
    )
    def lab_metrics_house_diff(
        mode: lab_metrics_responses.MetricsMode,
        house_id: str,
        left: str = "gpt",
        right: str = "manual",
    ):
        return _house_diff(
            mode.value,
            _require_house_id(house_id),
            _require_method(left),
            _require_method(right),
        )

    @app.get(
        "/api/lab/metrics/house/{mode}/{method}/{house_id}/sheet.svg",
        response_class=Response,
    )
    def lab_metrics_house_svg(
        mode: lab_metrics_responses.MetricsMode, method: str, house_id: str
    ) -> Response:
        m = _require_method(method)
        hid = _require_house_id(house_id)
        folder = _final_dir() / mode.value / m
        svg_path = folder / f"{hid}.svg"
        if _readable(svg_path):
            return FileResponse(str(svg_path), media_type="image/svg+xml")
        sheet = _load_sheet(folder / f"{hid}.json", f"{mode.value}/{m}/{hid}")
        return Response(content=svg.sheet_svg(sheet, cfg), media_type="image/svg+xml")

    @app.get(
        "/api/lab/metrics/house/{mode}/{method}/{house_id}/preview.png",
        response_class=FileResponse,
    )
    def lab_metrics_house_png(
        mode: lab_metrics_responses.MetricsMode, method: str, house_id: str
    ) -> FileResponse:
        m = _require_method(method)
        hid = _require_house_id(house_id)
        png_path = _final_dir() / mode.value / m / f"{hid}.png"
        if not _readable(png_path):
            raise HTTPException(404, refusal_record(Refusal.NO_RUN, f"{mode.value}/{m}/{hid}.png"))
        return FileResponse(str(png_path), media_type="image/png")

    @app.get(
        "/api/lab/metrics/house/{mode}/{method}/{house_id}/house3d",
        response_model=House3dResponse,
        response_model_exclude_unset=True,
    )
    def lab_metrics_house_3d(
        mode: lab_metrics_responses.MetricsMode, method: str, house_id: str
    ):
        m = _require_method(method)
        hid = _require_house_id(house_id)
        path = _final_dir() / mode.value / m / f"{hid}.json"
        sheet = _load_sheet(path, f"{mode.value}/{m}/{hid}")
        return house3d.house_3d(sheet, cfg)


def _register_blender_photo_routes(app: FastAPI, cfg: Config) -> None:
    @app.get(
        "/api/lab/metrics/blender/{house_id}/diff",
        response_model=lab_metrics_responses.HouseDiffResponse,
        response_model_exclude_unset=True,
    )
    def lab_metrics_blender_diff(house_id: str):
        return _blender_diff(_require_house_id(house_id))

    @app.get(
        "/api/lab/metrics/blender/{method}/{house_id}/sheet.svg",
        response_class=Response,
    )
    def lab_metrics_blender_svg(
        method: lab_metrics_responses.BlenderMethod, house_id: str
    ) -> Response:
        hid = _require_house_id(house_id)
        sheet = _load_sheet(_blender_dir() / method.value / f"{hid}.json", f"{method.value}/{hid}")
        return Response(content=svg.sheet_svg(sheet, cfg), media_type="image/svg+xml")

    @app.get(
        "/api/lab/metrics/blender/{method}/{house_id}/house3d",
        response_model=House3dResponse,
        response_model_exclude_unset=True,
    )
    def lab_metrics_blender_3d(
        method: lab_metrics_responses.BlenderMethod, house_id: str
    ):
        hid = _require_house_id(house_id)
        sheet = _load_sheet(_blender_dir() / method.value / f"{hid}.json", f"{method.value}/{hid}")
        return house3d.house_3d(sheet, cfg)

    @app.get("/api/lab/metrics/photo/{filename}", response_class=FileResponse)
    def lab_metrics_photo_file(filename: str) -> FileResponse:
        _require_safe(filename)
        if not filename.endswith(".png"):
            raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, filename))
        path = _photo_dir() / filename
        if not _readable(path):
            raise HTTPException(404, refusal_record(Refusal.NO_RUN, filename))
        return FileResponse(str(path), media_type="image/png")


@lru_cache(maxsize=32)
def _parse_e2e_sheet(raw: bytes) -> FacadeSheet:
    return FacadeSheet.model_validate_json(raw)


def e2e_sheet(case_id: str) -> FacadeSheet | None:
    path = _find_e2e_sheet(_require_house_id(case_id))
    if path is None:
        return None
    try:
        return _parse_e2e_sheet(path.read_bytes())
    except (OSError, ValueError):
        # Во время копирования один неполный файл не должен скрывать остальные дома.
        return None


def require_e2e_sheet(case_id: str) -> FacadeSheet:
    sheet = e2e_sheet(case_id)
    if sheet is None:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, case_id))
    return sheet


def _register_e2e_routes(app: FastAPI, cfg: Config) -> None:
    @app.get("/api/lab/metrics/e2e/{case_id}/plan.svg", response_class=FileResponse)
    def lab_metrics_e2e_plan(case_id: str) -> FileResponse:
        plan_path = _find_e2e_plan(_require_house_id(case_id))
        return FileResponse(str(plan_path), media_type="image/svg+xml")

    @app.get("/api/lab/metrics/e2e/{case_id}/sheet.svg", response_class=Response)
    def lab_metrics_e2e_svg(case_id: str) -> Response:
        svg_text = svg.sheet_svg(require_e2e_sheet(case_id), cfg)
        return Response(content=svg_text, media_type="image/svg+xml")

    @app.get(
        "/api/lab/metrics/e2e/{case_id}/house3d",
        response_model=House3dResponse,
        response_model_exclude_unset=True,
    )
    def lab_metrics_e2e_3d(case_id: str):
        return house3d.house_3d(require_e2e_sheet(case_id), cfg)


def _live_hub() -> lab_metrics_responses.MetricsHubResponse:
    hub = lab_metrics_responses.MetricsHubResponse.model_validate(_load_hub())
    final = _final_dir()
    for house in hub.houses:
        for mode, info in house.modes.items():
            for method, cell in info.methods.items():
                media = _house_media(
                    final / mode / method, house.id,
                    cell.status == "REFUSED" or bool(cell.refusal_code),
                )
                cell.refused = media.refused
                cell.has_sheet = media.has_sheet
                cell.has_3d = media.has_3d
                cell.has_preview = media.has_preview

    for case in hub.e2e17.cases:
        case.refused = case.facadebench == "REFUSAL"
        case.has_sheet = e2e_sheet(case.id) is not None
        case.has_3d = case.has_sheet
        case.has_preview = _readable(_REPO_ROOT / case.plan)

    blender = _blender_dir()
    for entry in hub.blender12.houses:
        entry.has_blender = _readable(blender / "blender" / f"{entry.id}.json")
        entry.has_gpt = _readable(blender / "gpt" / f"{entry.id}.json")

    photo = _photo_dir()
    for item in hub.photo3.houses:
        item.has_plan_mask = _readable(photo / Path(item.plan_mask_url).name)
        item.has_gpt_mask = _readable(photo / Path(item.gpt_mask_url).name)
        for score in item.conditions.values():
            score.has_preview = _readable(photo / Path(score.image_url).name)
    return hub


def register(app: FastAPI, cfg: Config) -> None:
    """Подключить маршруты `/api/lab/metrics/*` к FastAPI-приложению."""
    @app.get(
        "/api/lab/metrics/hub",
        response_model=lab_metrics_responses.MetricsHubResponse,
        response_model_exclude_unset=True,
    )
    def lab_metrics_hub():
        return _live_hub()

    snapshot = Path("data/metrics/frontier")
    if snapshot.is_dir():
        app.mount("/static/lab/frontier", StaticFiles(directory=snapshot), name="frontier")

    _register_house_routes(app, cfg)
    _register_blender_photo_routes(app, cfg)
    _register_e2e_routes(app, cfg)
