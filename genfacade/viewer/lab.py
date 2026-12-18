"""Внутренний инженерный пульт «GenFacade Lab» (`/lab`, gf#536).

Четыре живых раздела поверх данных репозитория и папки прогонов:
- Прогоны (`/api/lab/runs`, `/api/lab/runs/{run_id}`) — таблица с мини-превью фасада, мета-инфа,
  история сообщений и версий, `spec.json`, I/O модели шага 4, валидатор, живые 3D + АР.
- Датасеты (`/api/lab/datasets`, `/api/lab/samples/{source}/{id}/house3d`) — пагинация по всем
  4 источникам (синтетика шага 4, корпус шага 1, `строим.дом.рф`, `BuildingNet`) и 3D-просмотр.
- Каталог (`/api/lab/catalog`, `/api/lab/catalog-3d`) — все элементы и стили с SVG-примерами и
  живым 3D-просмотром каждого элемента на эталонном доме.
- Метрики (`/api/lab/metrics`) — живые таблицы и `loss.json` из артефактов обучения и оценки.
"""

import json
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from genfacade import color_harmony, edit, pipeline, revisions
from genfacade.config import Config
from genfacade.datasets import preview, store
from genfacade.datasets.synthetic import build
from genfacade.models.step1_schema import (
    DoorKind,
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
)
from genfacade.render.house3d import house_3d
from genfacade.schema import (
    NONE_KIND,
    FacadeSheet,
    HouseSpec,
    HouseTrim,
    OpeningVariant,
    PaletteRole,
    Refusal,
    RoofKind,
    Source,
    Trim,
    VariantKind,
    WallDecorKind,
    WindowGrid,
    refusal_record,
)
from genfacade.train import step1_corpus
from genfacade.viewer import catalog, lab_metrics, lab_responses, samples
from genfacade.viewer import lab_datasets as datasets_api
from genfacade.viewer.house_response import House3dResponse

LAB_STATIC = files(__package__).joinpath("static").joinpath("lab")
_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKIP_CATALOG_SECTIONS = frozenset({"colors", "schemes", "finishes"})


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
            found.setdefault(str(path.relative_to(base)), path)
    return list(found.values())


def _safe_segment(val: str) -> bool:
    return bool(val) and "/" not in val and "\\" not in val and ".." not in val


def register(app: FastAPI, cfg: Config) -> None:
    """Подключить страницу `/lab` и маршруты `/api/lab/*` к FastAPI-приложению."""
    _register_run_routes(app, cfg.viewer.paths.runs_dir)
    _register_data_routes(app, cfg)
    datasets_api.register(app, cfg)
    lab_metrics.register(app, cfg)


def _register_run_routes(app: FastAPI, runs_dir: Path) -> None:
    @app.get("/lab", response_class=FileResponse)
    def lab_page() -> FileResponse:
        return FileResponse(str(LAB_STATIC.joinpath("index.html")), media_type="text/html")

    @app.get("/api/lab/runs", response_model=lab_responses.Runs, response_model_exclude_unset=True)
    def lab_runs():
        items = _collect_runs(runs_dir)
        ok_count = sum(1 for r in items if r["errors"] == 0)
        return {"total": len(items), "ok": ok_count, "runs": items}

    @app.get("/api/lab/runs/{run_id}",
             response_model=lab_responses.Detail, response_model_exclude_unset=True)
    def lab_run_detail(run_id: str):
        return _run_detail(runs_dir, run_id)

    @app.get("/api/lab/runs/{run_id}/file/{filename:path}", response_class=FileResponse)
    def lab_run_file(run_id: str, filename: str) -> FileResponse:
        if not _safe_segment(run_id) or not filename or ".." in filename or "\\" in filename:
            raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, filename))
        folder = (runs_dir / run_id).resolve()
        target = (folder / filename).resolve()
        if not target.is_file() or not target.is_relative_to(folder):
            raise HTTPException(404, refusal_record(Refusal.NO_RUN, f"{run_id}/{filename}"))
        return FileResponse(str(target))


def _register_data_routes(app: FastAPI, cfg: Config) -> None:
    @app.get("/api/lab/datasets",
             response_model=lab_responses.Datasets, response_model_exclude_unset=True)
    def lab_datasets(
        source: str = "synthetic",
        mode: str = "",
        q: str = "",
        offset: int = 0,
        limit: int = 24,
    ):
        return _datasets_payload(
            cfg, source, mode, q.strip().lower(), max(0, offset), max(1, min(limit, 60))
        )

    @app.get("/api/lab/samples/{source}/{sample_id}/house3d",
             response_model=House3dResponse, response_model_exclude_unset=True)
    def lab_sample_3d(source: str, sample_id: str):
        return _sample_house3d(cfg, source, sample_id)

    @app.get("/api/lab/stroim/{house_id}/house3d",
             response_model=House3dResponse, response_model_exclude_unset=True)
    def lab_stroim_3d(house_id: str):
        return _stroim_house3d(cfg, house_id)

    @app.get("/api/lab/stroim/{house_id}/{filename}", response_class=FileResponse)
    def lab_stroim_image(house_id: str, filename: str) -> FileResponse:
        if not (_safe_segment(house_id) and _safe_segment(filename)):
            raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, filename))
        path = datasets_api.stroim_dir(cfg) / house_id / filename
        if not path.is_file():
            raise HTTPException(404, refusal_record(Refusal.NO_RUN, f"{house_id}/{filename}"))
        return FileResponse(str(path))

    @app.get("/api/lab/catalog",
             response_model=lab_responses.Catalog, response_model_exclude_unset=True)
    def lab_catalog():
        return _catalog_payload(cfg)

    @app.get("/api/lab/catalog-3d",
             response_model=House3dResponse, response_model_exclude_unset=True)
    def lab_catalog_3d(section: str, name: str):
        return _catalog_item_3d(cfg, section, name)

    @app.get("/api/lab/metrics",
             response_model=lab_responses.Metrics, response_model_exclude_unset=True)
    def lab_metrics():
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
        if not (folder / pipeline.META).is_file():
            continue
        with revisions.locked(folder, shared=True):
            meta = _read_json(folder / pipeline.META)
            if isinstance(meta, dict) and not preview.is_preview(meta):
                rows.append(_summarize_run(folder, meta))
    return rows


def _spec(folder: Path) -> dict:
    raw = _read_json(folder / pipeline.SPEC)
    if not isinstance(raw, dict):
        return {}
    spec = raw.get("spec", raw)
    return spec if isinstance(spec, dict) else {}


def _summarize_run(folder: Path, meta: dict[str, object]) -> dict[str, object]:
    spec = _spec(folder)
    request = meta.get("request")
    request = request if isinstance(request, dict) else meta
    hist_raw = _read_json(folder / revisions.HISTORY)
    hist = hist_raw if isinstance(hist_raw, dict) else {}
    raw_versions = hist.get("versions")
    versions: list[object] = raw_versions if isinstance(raw_versions, list) else []

    sheet = pipeline.read_sheet_locked(folder)
    palette = _extract_palette(sheet, spec)
    harmony = round(edit.sheet_harmony(sheet), 2) if sheet is not None else None
    roof = spec.get("roof")
    roof_kind = roof.get("kind") if isinstance(roof, dict) else None
    layout = meta.get("layout")
    step4_model = layout.get("model") if isinstance(layout, dict) else None
    raw_err = meta.get("errors")
    raw_warn = meta.get("warnings")
    inputs = _collect_run_inputs(folder, meta, folder.name, include_mesh=False)
    input_kind = _detect_input_kind(inputs, meta)

    return {
        "id": folder.name,
        "date": str(meta.get("date") or ""),
        "plan": str(request.get("plan") or ""),
        "mode": str(request.get("mode") or ""),
        "prompt": str(request.get("text") or ""),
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
        "thumb_url": f"/api/runs/{folder.name}/sheet.svg" if sheet is not None else None,
        "input_kind": input_kind,
        "has_reference": inputs.get("reference_image") is not None,
    }


_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_MAX_OBJ_TRIS = 4000


def _detect_input_kind(inputs: dict[str, object], meta: dict[str, object]) -> str:
    if inputs.get("reference_image") is not None:
        return "photo"
    if inputs.get("model_obj") is not None or meta.get("source_obj"):
        return "obj3d"
    plan_info = inputs.get("plan")
    if isinstance(plan_info, dict) and plan_info.get("is_raster"):
        return "raster"
    return "svg"


def _find_first_file(folder: Path, candidates: list[str]) -> str | None:
    for rel in candidates:
        if not rel or ".." in rel:
            continue
        p = folder / rel
        if p.is_file():
            return rel
    return None


def _parse_obj_vertex(line: str) -> tuple[float, float, float] | None:
    parts = line.split()
    if len(parts) < 4:
        return None
    try:
        return (float(parts[1]), float(parts[2]), float(parts[3]))
    except ValueError:
        return None


def _parse_obj_face(line: str, n_verts: int) -> list[int]:
    idxs: list[int] = []
    for tok in line.split()[1:]:
        head = tok.split("/")[0]
        if not head:
            continue
        try:
            vi = int(head)
        except ValueError:
            continue
        vi = vi - 1 if vi > 0 else n_verts + vi
        if 0 <= vi < n_verts:
            idxs.append(vi)
    return idxs


def _parse_obj_mesh(path: Path) -> dict[str, object] | None:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return None
    verts: list[tuple[float, float, float]] = []
    tris: list[tuple[int, int, int]] = []
    face_count = 0
    for raw in lines:
        line = raw.strip()
        if line.startswith("v "):
            v = _parse_obj_vertex(line)
            if v is not None:
                verts.append(v)
        elif line.startswith("f "):
            face_count += 1
            idxs = _parse_obj_face(line, len(verts))
            for k in range(1, len(idxs) - 1):
                if len(tris) < _MAX_OBJ_TRIS:
                    tris.append((idxs[0], idxs[k], idxs[k + 1]))
    if not verts:
        return None
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    bbox = [round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2), round(max(zs) - min(zs), 2)]
    return {
        "vertices": len(verts),
        "faces": face_count,
        "bbox_m": bbox,
        "positions": [[round(v[0], 3), round(v[1], 3), round(v[2], 3)] for v in verts],
        "triangles": [list(t) for t in tris],
    }


def _collect_run_inputs(
    folder: Path, meta: dict[str, object], run_id: str, *, include_mesh: bool = True
) -> dict[str, object]:
    base_url = f"/api/lab/runs/{run_id}/file"
    ref_candidates: list[str] = []
    if isinstance(meta.get("reference_image"), str):
        ref_candidates.append(str(meta["reference_image"]))
    ref_candidates.extend(
        ["reference.jpg", "reference.jpeg", "reference.png", "reference.webp"]
    )
    ref_rel = _find_first_file(folder, ref_candidates)
    ref_info = (
        {"name": Path(ref_rel).name, "url": f"{base_url}/{ref_rel}"}
        if ref_rel is not None
        else None
    )

    plan_candidates: list[str] = []
    if isinstance(meta.get("plan_input"), str):
        plan_candidates.append(str(meta["plan_input"]))
    plan_candidates.extend(
        [
            "input_plan.png",
            "input_plan.jpg",
            "input_plan.jpeg",
            "input_plan.svg",
            "02_plan.svg",
        ]
    )
    plan_rel = _find_first_file(folder, plan_candidates)
    plan_info: dict[str, object] | None = None
    if plan_rel is not None:
        ext = Path(plan_rel).suffix.lower()
        plan_info = {
            "name": Path(plan_rel).name,
            "is_raster": ext in _IMAGE_EXTS,
            "url": f"{base_url}/{plan_rel}",
        }

    obj_candidates: list[str] = []
    if isinstance(meta.get("input_obj"), str):
        obj_candidates.append(str(meta["input_obj"]))
    obj_candidates.extend(["input_model.obj", "input.obj"])
    for p in sorted(folder.glob("*.obj")):
        obj_candidates.append(p.name)
    if meta.get("source_obj") or (folder / "obj_export" / "house.obj").is_file():
        obj_candidates.append("obj_export/house.obj")
    obj_rel = _find_first_file(folder, obj_candidates)
    obj_info: dict[str, object] | None = None
    if obj_rel is not None:
        obj_info = {
            "name": str(meta.get("source_obj") or Path(obj_rel).name),
            "url": f"{base_url}/{obj_rel}",
        }
        if include_mesh:
            mesh = _parse_obj_mesh(folder / obj_rel)
            if mesh is not None:
                obj_info.update(mesh)

    return {
        "reference_image": ref_info,
        "plan": plan_info,
        "model_obj": obj_info,
    }


def _extract_palette(sheet: FacadeSheet | None, spec: dict[str, object]) -> list[str]:
    if sheet is not None:
        return [m.color for m in sheet.spec.materials if m.color][:5]
    mats = spec.get("materials")
    if isinstance(mats, list):
        return [str(m["color"]) for m in mats if isinstance(m, dict) and m.get("color")][:5]
    return []


def _run_detail(runs_dir: Path, run_id: str) -> dict[str, object]:
    if not _safe_segment(run_id):
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, run_id))
    folder = runs_dir / run_id
    if not folder.is_dir():
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, run_id))
    with revisions.locked(folder, shared=True):
        return _detail_locked(folder, run_id)


def _detail_locked(folder: Path, run_id: str) -> dict[str, object]:
    meta = _read_json(folder / pipeline.META)
    if not isinstance(meta, dict):
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, run_id))

    summary = _summarize_run(folder, meta)
    sheet = pipeline.read_sheet_locked(folder)
    spec = _spec(folder)
    if not spec and sheet is not None:
        spec = sheet.spec.model_dump(mode="json")
    hist_raw = _read_json(folder / revisions.HISTORY)
    hist = hist_raw if isinstance(hist_raw, dict) else {"current": 1, "versions": []}
    viol_name = meta.get("violations")
    violations = (
        _read_json(folder / str(viol_name))
        if isinstance(viol_name, str) and viol_name
        else []
    )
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
        "inputs": _collect_run_inputs(folder, meta, run_id),
        "sheet_svg_url": f"/api/runs/{run_id}/sheet.svg" if sheet is not None else None,
        "ar_svg_url": f"/api/runs/{run_id}/ar.svg" if sheet is not None else None,
        "house3d_url": f"/api/runs/{run_id}/house3d" if sheet is not None else None,
        "ifc_url": f"/api/runs/{run_id}/house.ifc" if sheet is not None else None,
        "dxf_url": f"/api/runs/{run_id}/sheet.dxf" if sheet is not None else None,
    }


def _datasets_payload(
    cfg: Config, source: str, mode: str, query: str, offset: int, limit: int
) -> dict[str, object]:
    samples_dir = cfg.data.paths.samples_dir
    synth_ids = _sample_ids(samples_dir, Source.SYNTHETIC)
    bnet_ids = _sample_ids(samples_dir, Source.BUILDINGNET)
    stroim_all = _list_stroim_houses(cfg)
    step1_records = _load_step1_records(cfg)

    counts = {
        "synthetic": len(synth_ids),
        "step1": len(step1_records),
        "stroim": len(stroim_all),
        "buildingnet": len(bnet_ids),
    }
    if source == "step1":
        total, items = _page_step1(step1_records, mode=mode, q=query, skip=offset, take=limit)
    elif source == "stroim":
        filtered = _filter_items(stroim_all, query)
        total, items = len(filtered), filtered[offset:offset + limit]
    elif source == Source.BUILDINGNET.value:
        total, items = _page_samples(
            samples_dir, Source.BUILDINGNET, bnet_ids, query, offset, limit
        )
    else:
        total, items = _page_samples(
            samples_dir, Source.SYNTHETIC, synth_ids, query, offset, limit
        )
    return {
        "source": source,
        "counts": counts,
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": items,
    }


def _sample_ids(samples_dir: Path, wanted: Source) -> list[str]:
    return store.ids(samples_dir, wanted) if samples_dir.is_dir() else []


def _page_samples(
    samples_dir: Path,
    wanted: Source,
    sample_ids: list[str],
    query: str,
    offset: int,
    limit: int,
) -> tuple[int, list[dict[str, object]]]:
    matched = [sid for sid in sample_ids if not query or query in sid.lower()]
    page_ids = matched[offset:offset + limit]
    out: list[dict[str, object]] = []
    for sid in page_ids:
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
            "preview_url": f"/api/samples/{sample.source.value}/{sample.id}/sheet.svg",
            "house3d_url": f"/api/lab/samples/{sample.source.value}/{sample.id}/house3d",
        })
    return len(matched), out


def _sample_house3d(cfg: Config, source: str, sample_id: str) -> dict[str, object]:
    if not _safe_segment(sample_id):
        raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, sample_id))
    try:
        src = Source(source)
    except ValueError as exc:
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, source)) from exc
    samples_dir = cfg.data.paths.samples_dir
    if not store.path(samples_dir, src, sample_id).is_file():
        raise HTTPException(404, refusal_record(Refusal.NO_RUN, sample_id))
    sample = store.read(samples_dir, src, sample_id)
    return house_3d(sample.sheet, cfg)


def _list_stroim_houses(cfg: Config) -> list[dict[str, object]]:
    samples_dir = cfg.data.paths.samples_dir
    stroim_dir = datasets_api.stroim_dir(cfg)
    if not stroim_dir.is_dir():
        return []
    manual_ids = set(_sample_ids(samples_dir, Source.MANUAL))
    items: list[dict[str, object]] = []
    for folder in sorted(stroim_dir.iterdir()):
        if not folder.is_dir():
            continue
        facades = sorted(p.name for p in folder.glob("facade*.jpg"))
        plans = sorted(p.name for p in folder.glob("plan*.jpg"))
        if not facades:
            continue
        marked = f"st-{folder.name}" in manual_ids
        items.append({
            "id": folder.name,
            "facades": len(facades),
            "plans": len(plans),
            "marked": marked,
            "thumb_url": f"/api/lab/stroim/{folder.name}/{facades[0]}",
            "house3d_url": f"/api/lab/stroim/{folder.name}/house3d" if marked else "",
            "sheet_svg_url": (
                f"/api/samples/{Source.MANUAL.value}/st-{folder.name}/sheet.svg"
                if marked
                else None
            ),
        })
    return items


def _stroim_house3d(cfg: Config, house_id: str) -> dict[str, object]:
    if not _safe_segment(house_id):
        raise HTTPException(400, refusal_record(Refusal.INVALID_REQUEST, house_id))
    samples_dir = cfg.data.paths.samples_dir
    manual_id = f"st-{house_id}"
    if store.path(samples_dir, Source.MANUAL, manual_id).is_file():
        sample = store.read(samples_dir, Source.MANUAL, manual_id)
        return house_3d(sample.sheet, cfg)
    raise HTTPException(404, refusal_record(Refusal.NO_RUN, house_id))


def _load_step1_records(cfg: Config) -> list[step1_corpus.CorpusRecord]:
    jsonl = _find_dir("tmp/gpu-results-step1") / "data" / "train.jsonl"
    if jsonl.is_file():
        return step1_corpus.read_jsonl(jsonl)
    return step1_corpus.build_records(40, seed=42, prefix="preview", cfg=cfg)


def _page_step1(
    records: list[step1_corpus.CorpusRecord], *, mode: str, q: str, skip: int, take: int
) -> tuple[int, list[dict[str, object]]]:
    matched = [
        rec for rec in records
        if (not mode or rec.mode == mode)
        and (not q or q in rec.prompt.lower() or q in rec.id.lower())
    ]
    rows: list[dict[str, object]] = [
        {
            "id": rec.id,
            "mode": rec.mode,
            "lang": rec.lang,
            "prompt": rec.prompt,
            "response": rec.response.model_dump(mode="json", exclude_none=True),
        }
        for rec in matched[skip:skip + take]
    ]
    return len(matched), rows


def _filter_items(items: list[dict[str, object]], query: str) -> list[dict[str, object]]:
    if not query:
        return items
    return [it for it in items if query in json.dumps(it, ensure_ascii=False).lower()]


def _catalog_payload(cfg: Config) -> dict[str, object]:
    styles_items: list[dict[str, object]] = []
    for name, rule in sorted(cfg.styles.styles.items()):
        pal = dict(rule.theme[0].colors) if rule.theme else {}
        harmony = round(color_harmony.score(pal, name), 2) if len(pal) >= 2 else None
        styles_items.append({
            "name": name,
            "title": name,
            "palette": [pal[r] for r in PaletteRole if r in pal],
            "harmony": harmony,
            "meta": " · ".join(r.value for r in rule.roof_weights),
            "house3d_url": f"/api/lab/catalog-3d?section=styles&name={name}",
        })

    env_items = [
        {
            "name": env_id,
            "title": env_id,
            "meta": "3D-окружение",
            "house3d_url": f"/api/lab/catalog-3d?section=environments&name={env_id}",
        }
        for env_id in sorted(cfg.drawing.house3d.environments)
    ]

    decor_items = [
        {
            "name": wd.value,
            "title": wd.value,
            "meta": "Декор стен",
            "house3d_url": f"/api/lab/catalog-3d?section=wall_decor&name={wd.value}",
        }
        for wd in WallDecorKind
    ]

    sections_out: list[dict[str, object]] = [
        {"id": "styles", "title": "Стили и палитры", "items": styles_items},
        {"id": "environments", "title": "Окружения", "items": env_items},
    ]
    for sec in catalog.listing(cfg)["sections"]:
        sid = str(sec["id"])
        if sid in _SKIP_CATALOG_SECTIONS:
            continue
        sec_items = [
            {
                "name": str(it["name"]),
                "title": str(it.get("title") or it["name"]),
                "image_url": str(it["image"]),
                "house3d_url": f"/api/lab/catalog-3d?section={sid}&name={it['name']}",
            }
            for it in sec["items"]
        ]
        sections_out.append({"id": sid, "title": str(sec["title"]), "items": sec_items})

    sections_out.append({"id": "wall_decor", "title": "Декор стен", "items": decor_items})
    return {"sections": sections_out}


_SNIPPET_WALL = (4.2, 1.4)
_SNIPPET_CUBE = (5.0, 5.0)
_DOOR_SECTIONS = frozenset({"doors", "canopies", "porch"})
_WINDOW_SECTIONS = frozenset({"windows", "shutters", "casings", "sills", "walls", "wall_decor"})
_ROOF_SECTIONS = frozenset({"roofs", "roofing"})


def _catalog_item_3d(cfg: Config, section: str, name: str) -> dict[str, object]:
    """Построить 3D-сниппет элемента каталога (стеночка, кубик для крыши или дом для стиля)."""
    if section in ("styles", "environments"):
        sheet = _full_house_preview(cfg, section, name)
    elif section in _ROOF_SECTIONS:
        sheet = _roof_cube_snippet(cfg, section, name)
    else:
        sheet = _wall_snippet(cfg, section, name)
    payload = house_3d(sheet, cfg)
    if section == "environments" and name in cfg.drawing.house3d.environments:
        payload["environment"] = name
    return payload


def _full_house_preview(cfg: Config, section: str, name: str) -> FacadeSheet:
    base_sheet = build.sample(0, cfg).sheet
    patch = _catalog_patch(section, name)
    if patch is None:
        return base_sheet
    return edit.apply_edit(base_sheet, Step1Response(patch=patch, reply=name), cfg, seed=1).sheet


def _roof_cube_snippet(cfg: Config, section: str, name: str) -> FacadeSheet:
    spec = samples.default_spec(cfg)
    if section == "roofs":
        roof = cfg.models.spec.roof_shape.roof(RoofKind(name), PaletteRole.ROOF)
        spec = spec.model_copy(update={"roof": roof})
    else:
        mat = samples.role_material(spec, PaletteRole.ROOF, kind=name)
        roof = cfg.models.spec.roof_shape.roof(RoofKind.GABLE, PaletteRole.ROOF)
        spec = samples.with_materials(spec, mat).model_copy(update={"roof": roof})
    view = samples.View(spec, _SNIPPET_CUBE, side=0)
    opening = samples.window(cfg, view, 0.5)
    return samples._sheet(cfg, samples.View(spec, _SNIPPET_CUBE, side=0, openings=(opening,)))


_PORCH_SECTIONS = frozenset({"porch"})
_WALL_MAT_SECTIONS = frozenset({"walls"})
_DECOR_STYLE_MAP: dict[str, str] = {
    WallDecorKind.NONE.value: "modern",
    WallDecorKind.HALF_TIMBER.value: "chalet",
    WallDecorKind.QUOINS.value: "classic",
    WallDecorKind.PILASTERS.value: "english",
}
_TRIM_SECTION_MAP: dict[str, tuple[str, Trim | None]] = {
    "canopies": ("canopy", Trim.CANOPY),
    "shutters": ("shutters", Trim.SHUTTERS),
    "casings": ("casing", Trim.CASING),
    "sills": ("sill", Trim.SILL),
}


def _wall_snippet(cfg: Config, section: str, name: str) -> FacadeSheet:
    spec, trims, variant = _snippet_spec(cfg, section, name)
    is_porch = section in _PORCH_SECTIONS
    plan = (4.8, 2.2) if is_porch else _SNIPPET_WALL
    view = samples.View(spec, plan, side=0, trims=trims)
    if section in _DOOR_SECTIONS:
        opening = samples.door(cfg, view, 0.5, variant=variant)
    else:
        opening = samples.window(cfg, view, 0.5, variant=variant)
    sheet = samples._sheet(
        cfg, samples.View(spec, plan, side=0, openings=(opening,), trims=trims)
    )
    if is_porch:
        resp = Step1Response(patch=Step1Patch(porch_roof=PorchPatch(enabled=True)), reply=name)
        return edit.apply_edit(sheet, resp, cfg, seed=1).sheet
    return sheet


def _snippet_spec(
    cfg: Config, section: str, name: str
) -> tuple[HouseSpec, frozenset[Trim], OpeningVariant | None]:
    flat_roof = cfg.models.spec.roof_shape.roof(RoofKind.FLAT, PaletteRole.ROOF)
    spec = samples.default_spec(cfg).model_copy(update={"roof": flat_roof, "gutters": False})
    trim = HouseTrim(door="plain", sill=NONE_KIND, casing=NONE_KIND,
                     shutters=NONE_KIND, canopy=NONE_KIND)
    trims: frozenset[Trim] = frozenset()
    variant: OpeningVariant | None = None

    trim_entry = _TRIM_SECTION_MAP.get(section)
    if section == "doors":
        if name != "blank":
            try:
                variant = OpeningVariant(kind=VariantKind(name))
            except ValueError:
                trim = trim.model_copy(update={"door": name})
    elif trim_entry is not None:
        field_name, trim_flag = trim_entry
        trim = trim.model_copy(update={field_name: name})
        if trim_flag is not None:
            trims = frozenset({trim_flag})
    elif section == "windows":
        variant = _window_variant(name)
    elif section in _WALL_MAT_SECTIONS:
        mat = samples.role_material(spec, PaletteRole.MAIN, kind=name)
        spec = samples.with_materials(spec, mat)
    elif section == "wall_decor":
        style_id = _DECOR_STYLE_MAP.get(name, "modern")
        spec = spec.model_copy(
            update={"style": style_id, "floors": 2, "floor_heights_m": [2.8, 2.7]}
        )
    return spec.model_copy(update={"trim": trim}), trims, variant


def _window_variant(name: str) -> OpeningVariant | None:
    try:
        return OpeningVariant(kind=VariantKind(name))
    except ValueError:
        try:
            return OpeningVariant(muntin=WindowGrid(name))
        except ValueError:
            return None


def _door_patch(name: str) -> Step1Patch | None:
    try:
        return Step1Patch(door_kind=DoorKind(name))
    except ValueError:
        return None


_CATALOG_PATCHERS = {
    "styles": lambda n: Step1Patch(style=n),
    "environments": lambda n: Step1Patch(environment=n),
    "roofs": lambda n: Step1Patch(roof_kind=RoofKind(n)),
    "windows": lambda n: Step1Patch(window_grid=WindowGrid(n)),
    "doors": _door_patch,
    "shutters": lambda n: Step1Patch(shutters=(n != NONE_KIND)),
    "casings": lambda n: Step1Patch(casing=(n != NONE_KIND)),
    "canopies": lambda n: Step1Patch(canopy=n),
    "porch": lambda _n: Step1Patch(porch_roof=PorchPatch(enabled=True)),
    "wall_decor": lambda n: Step1Patch(wall_decor=WallDecorKind(n)),
    "walls": lambda n: Step1Patch(materials={PaletteRole.MAIN: MaterialPatch(kind=n)}),
    "roofing": lambda n: Step1Patch(materials={PaletteRole.ROOF: MaterialPatch(kind=n)}),
}


def _catalog_patch(section: str, name: str) -> Step1Patch | None:
    builder = _CATALOG_PATCHERS.get(section)
    return builder(name) if builder is not None else None


def _extract_md_tables(doc: Path) -> list[dict[str, object]]:
    tables: list[dict[str, object]] = []
    heading = doc.stem
    subheading: str | None = None
    buf: list[str] = []
    for line in doc.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            buf.append(line)
            continue
        if len(buf) >= 3:
            tables.append({"name": subheading or heading, "markdown": "\n".join(buf)})
            subheading = None
        buf = []
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
            subheading = None
        elif stripped.startswith("**") and stripped.endswith("**") and len(stripped) > 4:
            inner = stripped[2:-2].strip()
            if "**" not in inner:
                subheading = inner.rstrip(":").strip()
    if len(buf) >= 3:
        tables.append({"name": subheading or heading, "markdown": "\n".join(buf)})
    return tables


def _doc_tables() -> list[dict[str, object]]:
    """Таблицы из закоммиченного docs/metrics-results.md, чтобы /lab работал без tmp/."""
    tables: list[dict[str, object]] = []
    for doc in _glob_roots("docs/metrics-results.md"):
        tables.extend(_extract_md_tables(doc))
    return tables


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
        "doc_tables": _doc_tables(),
    }
