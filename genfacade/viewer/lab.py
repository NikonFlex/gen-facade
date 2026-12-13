"""Внутренний инженерный пульт «GenFacade Lab» (`/lab`, gf#536).

Четыре живых раздела поверх данных репозитория и папки прогонов:
- Прогоны (`/api/lab/runs`, `/api/lab/runs/{run_id}`) — таблица прогонов, мета-информация,
  история сообщений и версий, I/O моделей шага 1 и шага 4, нарушения валидатора, 3D + АР.
- Датасеты (`/api/lab/datasets`) — синтетика шага 4, корпус шага 1, `строим.дом.рф`, `BuildingNet`.
- Каталог (`/api/lab/catalog`) — 12 стилей с OKLCH-гармонией, 12 окружений, двери, окна, крыши.
- Метрики (`/api/lab/metrics`) — живые таблицы и `loss.json` из артефактов обучения и оценки.
"""

import json
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from genfacade import edit, pipeline
from genfacade.config import Config
from genfacade.datasets import store
from genfacade.metrics import color_harmony
from genfacade.models.step1_schema import DoorKind
from genfacade.schema import (
    FacadeSheet,
    PaletteRole,
    Refusal,
    RoofKind,
    Source,
    WallDecorKind,
    WindowGrid,
    refusal_record,
)
from genfacade.train import step1_corpus
from genfacade.viewer.edit import HISTORY_FILE, VERSIONS_DIR

LAB_STATIC = files(__package__).joinpath("static").joinpath("lab")
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _find_dir(rel: str) -> Path:
    for base in (Path.cwd(), _REPO_ROOT):
        cand = base / rel
        if cand.is_dir():
            return cand
    return _REPO_ROOT / rel


def _glob_roots(pattern: str) -> list[Path]:
    found: dict[str, Path] = {}
    for base in (Path.cwd(), _REPO_ROOT):
        for path in sorted(base.glob(pattern)):
            found.setdefault(path.name, path)
    return list(found.values())


def register(app: FastAPI, cfg: Config) -> None:
    """Подключить страницу `/lab` и маршруты `/api/lab/*` к FastAPI-приложению."""
    runs_dir = cfg.viewer.paths.runs_dir

    @app.get("/lab")
    def lab_page() -> FileResponse:
        return FileResponse(str(LAB_STATIC.joinpath("index.html")), media_type="text/html")

    @app.get("/api/lab/runs")
    def lab_runs() -> dict[str, object]:
        items = _collect_runs(runs_dir)
        ok_count = sum(1 for r in items if r["errors"] == 0)
        return {"total": len(items), "ok": ok_count, "runs": items}

    @app.get("/api/lab/runs/{run_id}")
    def lab_run_detail(run_id: str) -> dict[str, object]:
        return _run_detail(runs_dir, run_id)

    @app.get("/api/lab/datasets")
    def lab_datasets(
        source: str = "synthetic",
        mode: str = "",
        q: str = "",
        limit: int = 24,
    ) -> dict[str, object]:
        return _datasets_payload(cfg, source, mode, q.strip().lower(), max(1, min(limit, 80)))

    @app.get("/api/lab/stroim/{house_id}/{filename}")
    def lab_stroim_image(house_id: str, filename: str) -> FileResponse:
        if "/" in house_id or ".." in house_id or "/" in filename or ".." in filename:
            raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, filename))
        path = _find_dir("data/stroim") / house_id / filename
        if not path.is_file():
            raise HTTPException(404, refusal_record(Refusal.NO_RUN, f"{house_id}/{filename}"))
        return FileResponse(str(path))

    @app.get("/api/lab/catalog")
    def lab_catalog() -> dict[str, object]:
        return _catalog_payload(cfg)

    @app.get("/api/lab/metrics")
    def lab_metrics() -> dict[str, object]:
        return _metrics_payload()


def _read_json(path: Path) -> object | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _collect_runs(runs_dir: Path) -> list[dict[str, object]]:
    if not runs_dir.is_dir():
        return []
    rows: list[dict[str, object]] = []
    for folder in sorted(runs_dir.iterdir(), reverse=True):
        meta = _read_json(folder / pipeline.META)
        if not folder.is_dir() or not isinstance(meta, dict):
            continue
        rows.append(_summarize_run(folder, meta))
    return rows


def _summarize_run(folder: Path, meta: dict[str, object]) -> dict[str, object]:
    spec_raw = _read_json(folder / pipeline.SPEC)
    spec = spec_raw if isinstance(spec_raw, dict) else {}
    hist_raw = _read_json(folder / VERSIONS_DIR / HISTORY_FILE)
    hist = hist_raw if isinstance(hist_raw, dict) else {}
    raw_versions = hist.get("versions")
    versions: list[object] = raw_versions if isinstance(raw_versions, list) else []

    sheet = pipeline.read_sheet(folder)
    palette = _extract_palette(sheet, spec)
    harmony = round(edit.sheet_harmony(sheet), 2) if sheet is not None else None
    roof = spec.get("roof")
    roof_kind = roof.get("kind") if isinstance(roof, dict) else None
    layout = meta.get("layout")
    step4_model = layout.get("model") if isinstance(layout, dict) else None
    raw_err = meta.get("errors")
    raw_warn = meta.get("warnings")

    return {
        "id": folder.name,
        "date": str(meta.get("date") or ""),
        "plan": str(meta.get("plan") or ""),
        "mode": str(meta.get("mode") or ""),
        "prompt": str(meta.get("text") or ""),
        "versions": len(versions) or 1,
        "style": str(spec.get("style") or (sheet.spec.style if sheet else "")),
        "roof": str(roof_kind or (sheet.spec.roof.kind.value if sheet else "")),
        "floors": spec.get("floors") or (sheet.spec.floors if sheet else None),
        "palette": palette,
        "harmony": harmony,
        "errors": raw_err if isinstance(raw_err, int) else 0,
        "warnings": raw_warn if isinstance(raw_warn, int) else 0,
        "step1_model": str(meta.get("step1_model") or "step1"),
        "step4_model": str(step4_model or "stub"),
        "has_sheet": sheet is not None,
    }


def _extract_palette(sheet: FacadeSheet | None, spec: dict[str, object]) -> list[str]:
    if sheet is not None:
        return [m.color for m in sheet.spec.materials if m.color][:5]
    mats = spec.get("materials")
    if isinstance(mats, list):
        return [str(m["color"]) for m in mats if isinstance(m, dict) and m.get("color")][:5]
    return []


def _run_detail(runs_dir: Path, run_id: str) -> dict[str, object]:
    folder = runs_dir / run_id
    meta = _read_json(folder / pipeline.META)
    if not pipeline.RUN_ID.match(run_id) or not isinstance(meta, dict):
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, run_id))

    summary = _summarize_run(folder, meta)
    spec = _read_json(folder / pipeline.SPEC)
    hist_raw = _read_json(folder / VERSIONS_DIR / HISTORY_FILE)
    hist = hist_raw if isinstance(hist_raw, dict) else {"current": 1, "versions": []}
    viol_name = meta.get("violations")
    violations = (
        _read_json(folder / str(viol_name))
        if isinstance(viol_name, str) and viol_name
        else []
    )
    sheet = pipeline.read_sheet(folder)
    facades_summary = [
        {
            "index": f.side.index,
            "length_m": round(f.side.length_m, 2),
            "elements": len(f.elements),
            "zones": len(f.zones),
        }
        for f in (sheet.facades if sheet is not None else ())
    ]
    return {
        "summary": summary,
        "meta": meta,
        "spec": spec,
        "history": hist,
        "steps": meta.get("steps") or [],
        "layout": meta.get("layout"),
        "violations": violations if isinstance(violations, list) else [],
        "facades": facades_summary,
        "sheet_svg_url": f"/files/{run_id}/{pipeline.SHEET}" if sheet is not None else None,
        "ar_svg_url": f"/api/runs/{run_id}/ar.svg" if sheet is not None else None,
        "house3d_url": f"/api/runs/{run_id}/house3d" if sheet is not None else None,
        "ifc_url": f"/api/runs/{run_id}/house.ifc" if sheet is not None else None,
        "dxf_url": f"/api/runs/{run_id}/sheet.dxf" if sheet is not None else None,
    }


def _datasets_payload(
    cfg: Config, source: str, mode: str, query: str, limit: int
) -> dict[str, object]:
    samples_dir = cfg.data.paths.samples_dir
    synth_ids = _sample_ids(samples_dir, Source.SYNTHETIC)
    bnet_ids = _sample_ids(samples_dir, Source.BUILDINGNET)
    stroim_all = _list_stroim_houses()
    step1_total, step1_rows = _load_step1_corpus(cfg, mode, query, limit)

    counts = {
        "synthetic": len(synth_ids),
        "step1": step1_total,
        "stroim": len(stroim_all),
        "buildingnet": len(bnet_ids),
    }
    if source == "step1":
        items: list[dict[str, object]] = step1_rows
    elif source == "stroim":
        items = _filter_items(stroim_all, query)[:limit]
    elif source == Source.BUILDINGNET.value:
        items = _read_samples(samples_dir, Source.BUILDINGNET, bnet_ids, query, limit)
    else:
        items = _read_samples(samples_dir, Source.SYNTHETIC, synth_ids, query, limit)
    return {"source": source, "counts": counts, "items": items}


def _sample_ids(samples_dir: Path, wanted: Source) -> list[str]:
    return store.ids(samples_dir, wanted) if samples_dir.is_dir() else []


def _read_samples(
    samples_dir: Path,
    wanted: Source,
    sample_ids: list[str],
    query: str,
    limit: int,
) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for sid in sample_ids:
        if query and query not in sid.lower():
            continue
        sample = store.read(samples_dir, wanted, sid)
        openings = sum(len(f.elements) for f in sample.sheet.facades)
        out.append({
            "id": sample.id,
            "source": sample.source.value,
            "split": sample.split.value,
            "style": sample.sheet.spec.style or "",
            "roof": sample.sheet.spec.roof.kind.value,
            "floors": sample.sheet.spec.floors,
            "openings": openings,
            "preview_url": f"/api/samples/{sample.source.value}/{sample.id}/svg",
        })
        if len(out) >= limit:
            break
    return out


def _list_stroim_houses() -> list[dict[str, object]]:
    stroim_dir = _find_dir("data/stroim")
    if not stroim_dir.is_dir():
        return []
    items: list[dict[str, object]] = []
    for folder in sorted(stroim_dir.iterdir()):
        if not folder.is_dir():
            continue
        facades = sorted(p.name for p in folder.glob("facade*.jpg"))
        plans = sorted(p.name for p in folder.glob("plan*.jpg"))
        if not facades:
            continue
        items.append({
            "id": folder.name,
            "facades": len(facades),
            "plans": len(plans),
            "thumb_url": f"/api/lab/stroim/{folder.name}/{facades[0]}",
        })
    return items


def _load_step1_corpus(
    cfg: Config, mode: str, query: str, limit: int
) -> tuple[int, list[dict[str, object]]]:
    jsonl = _find_dir("tmp/gpu-results-step1") / "data" / "train.jsonl"
    if jsonl.is_file():
        records = step1_corpus.read_jsonl(jsonl)
    else:
        records = step1_corpus.build_records(40, seed=42, prefix="preview", cfg=cfg)
    total = len(records)
    rows: list[dict[str, object]] = []
    for rec in records:
        if mode and rec.mode != mode:
            continue
        if query and query not in rec.prompt.lower() and query not in rec.id.lower():
            continue
        rows.append({
            "id": rec.id,
            "mode": rec.mode,
            "lang": rec.lang,
            "prompt": rec.prompt,
            "response": rec.response.model_dump(mode="json", exclude_none=True),
        })
        if len(rows) >= limit:
            break
    return total, rows


def _filter_items(items: list[dict[str, object]], query: str) -> list[dict[str, object]]:
    if not query:
        return items
    return [it for it in items if query in json.dumps(it, ensure_ascii=False).lower()]


def _catalog_payload(cfg: Config) -> dict[str, object]:
    styles_out: list[dict[str, object]] = []
    for name, rule in sorted(cfg.styles.styles.items()):
        pal = dict(rule.theme[0].colors) if rule.theme else {}
        harmony = round(color_harmony.score(pal, name), 2) if len(pal) >= 2 else None
        styles_out.append({
            "id": name,
            "roofs": [r.value for r in rule.roof_weights],
            "palette": [pal[r] for r in PaletteRole if r in pal],
            "harmony": harmony,
        })
    envs = sorted(cfg.viewer.house3d.environments)
    materials = [
        {"id": k, "color": v} for k, v in sorted(cfg.library.kinds.items())
    ]
    return {
        "styles": styles_out,
        "environments": envs,
        "doors": [d.value for d in DoorKind],
        "window_grids": [g.value for g in WindowGrid],
        "roofs": [r.value for r in RoofKind],
        "wall_decor": [w.value for w in WallDecorKind],
        "materials": materials,
    }


def _metrics_payload() -> dict[str, object]:
    step1_tables: list[dict[str, object]] = []
    loss_curves: list[dict[str, object]] = []
    for candidate in _glob_roots("tmp/gpu-results-step1*"):
        summary = candidate / "eval" / "summary.md"
        if not summary.is_file():
            summary = candidate / "summary.md"
        if summary.is_file():
            step1_tables.append({
                "name": candidate.name,
                "markdown": summary.read_text(encoding="utf-8").strip(),
            })
        loss_raw = _read_json(candidate / "loss.json")
        if isinstance(loss_raw, list):
            loss_curves.append({"name": candidate.name, "points": loss_raw})

    ref_tables: list[dict[str, object]] = []
    for ref_md in _glob_roots("tmp/ref_*/reference_summary.md"):
        ref_tables.append({
            "name": ref_md.parent.name,
            "markdown": ref_md.read_text(encoding="utf-8").strip(),
        })
    return {
        "step1_tables": step1_tables,
        "loss_curves": loss_curves,
        "reference_tables": ref_tables,
    }
