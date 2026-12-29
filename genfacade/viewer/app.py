"""Сервер смотрелки: планы и прогоны, примеры датасета, режимы и подписи, файлы трассы, слепая
проверка листов глазами (/review, gf#268), опыт с оценками людей (/study, gf#389), каталог видов
(/catalog, gf#354), правила (/rules, gf#356).

Страница ничего не считает сама: SVG рисует тот же render/, что и на выходе
(docs/decisions.md, 29.09 «трасса каждого шага и веб-смотрелка»).
"""

import io
import json
import sys
import tempfile
import zipfile
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from genfacade import pipeline, revisions
from genfacade.config import Config, Review
from genfacade.datasets import preview, store
from genfacade.metrics import calibrate
from genfacade.parts import StaleParts
from genfacade.plan.genplan_svg import PlanError
from genfacade.render.dxf import sheet_dxf
from genfacade.render.house3d import house_3d
from genfacade.render.ifc import IFC_FILE, house_ifc
from genfacade.render.svg import sheet_svg
from genfacade.schedule import FacadeSchedule, build_schedule, schedule_csv
from genfacade.schema import (
    OPENINGS,
    FacadeSheet,
    Mode,
    Refusal,
    Sample,
    Source,
    Split,
    refusal_record,
)
from genfacade.viewer import (
    ar,
    catalog,
    data_page,
    data_responses,
    edit,
    frontier_preview,
    houses,
    lab,
    markup,
    newhouse,
    presets,
    responses,
    restyle,
    review,
    rules,
)
from genfacade.viewer.house_response import House3dResponse

STATIC = files(__package__).joinpath("static")
REFERENCE_SLOT = "ref"  # место настоящего листа на странице проверки


def _load_braille():
    """braille — соседний пакет репозитория; старая editable-установка может его не видеть."""
    try:
        import braille
    except ModuleNotFoundError:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        import braille
    return braille


braille = _load_braille()


class RunRequest(BaseModel):
    """План с описанием (plan_run): план — из списка по имени или присланный SVG (svg),
    плюс опциональный стартовый фото-референс (ref_photo_b64) для прямой генерации v1."""

    plan_run: pipeline.PlanRun
    svg: str | None = None
    ref_photo_b64: str | None = None
    ref_filename: str = "reference.png"


def create_app(cfg: Config, checked: Path | None = None, marked: Path | None = None,
               study: Path | None = None,
               research_memory_state_dir: Path | None = None) -> FastAPI:
    """checked — папка `genfacade realtest` для слепой проверки; None — страница /review пуста.
    marked — папка разметки для правки в браузере (/markup, gf#348); None — из настроек.
    study — собранный опыт с оценками людей (/study, gf#389); None — outputs/study, если он есть."""
    runs_dir = cfg.viewer.paths.runs_dir
    runs_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="GenFacade · смотрелка")
    app.middleware("http")(_revalidate_page)
    app.exception_handler(RequestValidationError)(_invalid_request)
    app.exception_handler(StaleParts)(_stale_parts)
    _api(app, cfg, runs_dir)
    _model_exports(app, cfg, runs_dir)
    _dxf_api(app, cfg, runs_dir)
    _schedule_api(app, cfg, runs_dir)
    ar.register(app, cfg, lambda run_id: _run_sheet(_run_dir(runs_dir, run_id)))
    _samples_api(app, cfg)
    _review_api(app, cfg, checked)
    markup.api(app, cfg, marked or cfg.viewer.markup.folder)
    catalog.api(app, cfg)
    newhouse.api(app, cfg)
    rules.api(app, cfg)
    restyle.api(app, cfg, lambda run_id: _run_dir(runs_dir, run_id))
    edit.register(app, cfg)
    frontier_preview.register(app)
    lab.register(app, cfg)
    presets.register(app, cfg)
    _mount_study(app, study if study is not None else _default_study(cfg))
    app.mount("/files", StaticFiles(directory=runs_dir), name="files")
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

    agent_enabled = braille.install(app)

    @app.get("/", response_class=Response)
    def index() -> Response:
        page = STATIC.joinpath("index.html")
        if not agent_enabled:
            return FileResponse(str(page))
        script = f'<script src="{braille.SCRIPT_URL}"></script>'
        html = page.read_text(encoding="utf-8")
        return HTMLResponse(html.replace("</head>", f"{script}\n</head>"))

    @app.get("/review", response_class=FileResponse)
    def review_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("review.html")))

    @app.get("/markup", response_class=FileResponse)
    def markup_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("markup.html")))

    @app.get("/rules", response_class=FileResponse)
    def rules_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("rules.html")))

    @app.get("/catalog", response_class=FileResponse)
    def catalog_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("catalog.html")))

    _studio_routes(app, runs_dir)
    _research_memory_routes(app, research_memory_state_dir)
    return app


class ResearchMemorySourceResponse(BaseModel):
    source_id: str
    path: str
    version: str
    sha256: str
    title: str
    topic: str
    body: str


def _research_memory_routes(app: FastAPI, state_dir: Path | None) -> None:
    from research_memory.models import GapReport, SearchHit

    class ResearchMemorySearchResponse(BaseModel):
        hits: list[SearchHit]

    repo_root = Path(__file__).resolve().parents[2]

    def _call(action, *, not_found_is_404: bool = False):
        from research_memory.generated.enums import RefusalCode
        from research_memory.service import MemoryService
        from research_memory.state import MemoryRefusal

        svc = MemoryService(repo_root=repo_root, state_dir=state_dir)
        try:
            return action(svc)
        except MemoryRefusal as exc:
            status = (
                404
                if not_found_is_404 and exc.code is RefusalCode.RECORD_NOT_FOUND
                else 503
            )
            raise HTTPException(
                status_code=status,
                detail={"code": exc.code.value, "message": exc.message},
            ) from exc

    @app.get("/research-memory", response_class=FileResponse)
    def research_memory_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("research_memory.html")))

    @app.get(
        "/api/research-memory/gaps",
        response_model=GapReport,
    )
    def research_memory_gaps():
        return _call(lambda svc: svc.gap_map().model_dump(mode="json"))

    @app.get(
        "/api/research-memory/search",
        response_model=ResearchMemorySearchResponse,
    )
    def research_memory_search(q: str, limit: int = 5, mode: str = "hybrid"):
        return _call(
            lambda svc: {
                "hits": [
                    hit.model_dump(mode="json")
                    for hit in svc.search(q, limit=limit, mode=mode)
                ]
            }
        )

    @app.get(
        "/api/research-memory/source/{source_id}",
        response_model=ResearchMemorySourceResponse,
    )
    def research_memory_source(source_id: str):
        return _call(lambda svc: svc.get_source(source_id), not_found_is_404=True)


def _studio_routes(app: FastAPI, runs_dir: Path) -> None:
    @app.get("/studio", include_in_schema=False)
    def studio_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("studio", "index.html")))

    @app.get("/api/studio",
             response_model=responses.StudioResponse, response_model_exclude_unset=True)
    def studio_info():
        ar_svg = any(getattr(route, "path", "") == "/api/runs/{run_id}/ar.svg"
                     for route in app.router.routes)
        return {"ar_svg": ar_svg}

    @app.get("/api/runs/{run_id}/pipeline",
             response_model=responses.PipelineViewResponse, response_model_exclude_unset=True)
    def run_pipeline(run_id: str):
        folder = _run_dir(runs_dir, run_id)
        with revisions.locked(folder, shared=True):
            meta = json.loads((folder / pipeline.META).read_text())
            return pipeline_view(folder, meta, run_id)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            '<path d="M4 15L16 5l12 10v12H4z" fill="#c05832"/>'
            '<rect x="13" y="18" width="6" height="9" fill="#faf7f1"/></svg>'
        )
        return Response(svg, media_type="image/svg+xml")


def _mount_study(app: FastAPI, root: Path | None) -> None:
    """Страница /study и её API; модуль импортируется здесь, чтобы имя `study` — параметр
    create_app — не спорило с модулем viewer/study.py (сокращения импорта запрещены)."""
    from genfacade.viewer import study

    study.api(app, root)


def _default_study(cfg: Config) -> Path | None:
    """Собранный опыт рядом с прогонами: outputs/study при outputs/runs (gf#389)."""
    folder = cfg.viewer.paths.runs_dir.parent / "study"
    return folder if folder.is_dir() else None


async def _revalidate_page(request: Request, call_next):
    """Страница и её JS/CSS — всегда с перепроверкой: иначе после обновления браузер
    берёт старый app.js к новому index.html, и страница ломается (хозяин, 30.09).
    Файлы прогонов не меняются — их кэш не трогаем."""
    response = await call_next(request)
    if not request.url.path.startswith("/files/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def refuse(status: int, code: Refusal, detail: str = "") -> HTTPException:
    """Отказ смотрелки: detail — `{code, text, detail}`, страница рисует его как есть и своих
    списков кодов не держит (docs/clean-contour.md, п. 17)."""
    return HTTPException(status, refusal_record(code, detail))


async def _stale_parts(request: Request, exc: StaleParts) -> JSONResponse:
    """Лист собран другим разбиением контура на части: любой вид дома по нему — 409 с кодом отказа,
    а не 500 (сохранённые прогоны живут дольше разбиения, gf#322)."""
    return JSONResponse({"detail": exc.record()}, 409)


async def _invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Ошибки схемы запроса — тем же отказом, по строке на поле; «Value error, » — служебная
    приставка pydantic, человеку она ничего не говорит."""
    lines = [f"{'.'.join(str(p) for p in e['loc'] if p not in ('body', 'sheet'))}: "
             f"{e['msg'].removeprefix('Value error, ')}" for e in exc.errors()]
    return JSONResponse({"detail": refusal_record(Refusal.INVALID_REQUEST, lines)}, 422)


def _api(app: FastAPI, cfg: Config, runs_dir: Path) -> None:
    @app.get("/api/runs", response_model=list[responses.RunCard], response_model_exclude_unset=True)
    def runs():
        return _runs(runs_dir, cfg)

    @app.get("/api/runs/{run_id}",
             response_model=responses.RunMeta, response_model_exclude_unset=True)
    def run_meta(run_id: str):
        return json.loads((_run_dir(runs_dir, run_id) / pipeline.META).read_text())

    @app.get("/api/runs/{run_id}/house3d",
             response_model=House3dResponse, response_model_exclude_unset=True)
    def run_house(run_id: str):
        return _house(_run_dir(runs_dir, run_id), cfg)

    @app.get("/api/runs/{run_id}/sheet.svg", response_class=Response)
    def run_sheet(run_id: str) -> Response:
        """Лист прогона по sheet.json — картинка карточки, когда PNG нет (viewer/houses.py)."""
        svg = sheet_svg(_run_sheet(_run_dir(runs_dir, run_id)), cfg)
        return Response(svg, media_type="image/svg+xml")

    @app.get("/api/options",
             response_model=responses.OptionsResponse, response_model_exclude_unset=True)
    def options():
        return _options(cfg)

    @app.get("/api/plans", response_model=list[responses.Plan], response_model_exclude_unset=True)
    def plans():
        return [{"name": name} for name in _plans(cfg)]

    @app.get("/api/plans/{name}", response_class=FileResponse)
    def plan_file(name: str) -> FileResponse:
        found = presets.studio_plans(cfg)
        if name not in found:
            raise refuse(404, Refusal.NO_PLAN, name)
        return FileResponse(str(found[name]), media_type="image/svg+xml")

    @app.post("/api/runs", response_model=responses.Identifier, response_model_exclude_unset=True)
    def start(req: RunRequest):
        ref = presets.decode_optional_ref(req.ref_photo_b64, req.ref_filename)
        return {"id": _start_plan(req.plan_run, req.svg, cfg, ref_photo=ref).name}


def _model_exports(app: FastAPI, cfg: Config, runs_dir: Path) -> None:
    @app.get("/api/runs/{run_id}/house.zip", response_class=Response)
    def run_obj(run_id: str) -> Response:
        folder = _run_dir(runs_dir, run_id)
        with revisions.locked(folder, shared=True), tempfile.TemporaryDirectory() as tmp:
            sheet = pipeline.read_sheet_locked(folder)
            if sheet is None:
                raise refuse(404, Refusal.NO_SHEET)
            meta = json.loads((folder / pipeline.META).read_text())
            source = folder / pipeline.INPUT_OBJ if meta.get("input_obj") else None
            try:
                exported = pipeline.export_obj(sheet, cfg, Path(tmp), source)
            except (PlanError, ValueError) as exc:
                raise refuse(400, Refusal.HOUSE_NOT_BUILT, str(exc)) from exc
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as archive:
                for path in [exported.obj, exported.mtl, *exported.textures]:
                    archive.write(path, path.name)
        return Response(data.getvalue(), media_type="application/zip", headers={
            "Content-Disposition": 'attachment; filename="house.zip"'})

    @app.get("/api/runs/{run_id}/house.ifc", response_class=Response)
    def run_ifc(run_id: str, download: bool = False) -> Response:
        """Дом прогона в BIM (render/ifc.py, gf#392): текст IFC4; download — отдать файлом."""
        folder = _run_dir(runs_dir, run_id)
        try:
            text = house_ifc(_run_sheet(folder), cfg, IFC_FILE)
        except PlanError as e:
            raise refuse(404, Refusal.HOUSE_NOT_BUILT, str(e)) from e
        head = {"Content-Disposition": f'attachment; filename="{run_id}.ifc"'} if download else {}
        return Response(text, media_type="application/x-step", headers=head)


def _schedule_api(app: FastAPI, cfg: Config, runs_dir: Path) -> None:
    @app.get("/api/runs/{run_id}/schedule",
             response_model=FacadeSchedule, response_model_exclude_unset=True)
    def run_schedule(run_id: str):
        """Ведомости фасадов прогона (schedule.py, gf#528): проёмы, отделка и WWR."""
        return build_schedule(_run_sheet(_run_dir(runs_dir, run_id)), cfg).model_dump(mode="json")

    @app.get("/api/runs/{run_id}/schedule.csv", response_class=Response)
    def run_schedule_csv(run_id: str) -> Response:
        """Те же ведомости файлом CSV для Excel: скачивается, а не открывается в браузере."""
        text = schedule_csv(build_schedule(_run_sheet(_run_dir(runs_dir, run_id)), cfg))
        head = {"Content-Disposition": 'attachment; filename="schedule.csv"'}
        return Response(text, media_type="text/csv; charset=utf-8", headers=head)


def _dxf_api(app: FastAPI, cfg: Config, runs_dir: Path) -> None:
    @app.get("/api/runs/{run_id}/sheet.dxf", response_class=Response)
    def run_dxf(run_id: str) -> Response:
        """Лист прогона в DXF для CAD (render/dxf.py, gf#402): слои по классам, файл скачивается."""
        text = sheet_dxf(_run_sheet(_run_dir(runs_dir, run_id)), cfg)
        head = {"Content-Disposition": f'attachment; filename="{run_id}.dxf"'}
        return Response(text, media_type="image/vnd.dxf", headers=head)


def _samples_api(app: FastAPI, cfg: Config) -> None:
    @lru_cache(maxsize=cfg.viewer.data_view.sheet_cache)
    def thumbnail(source: Source, sample_id: str, _mtime_ns: int) -> str:
        """Лист примера; mtime в ключе — пересобранный файл рисуется заново."""
        return sheet_svg(_sample(source, sample_id, cfg).sheet, cfg)

    @app.get("/api/data", response_model=data_responses.Overview, response_model_exclude_unset=True)
    def data():
        return data_page.overview(cfg)

    @app.get("/api/data/{source}/samples",
             response_model=data_responses.Listing, response_model_exclude_unset=True)
    def data_samples(source: Source, page: int = 1, split: Split | None = None,
                     q: str = ""):
        if not store.ids(cfg.data.paths.samples_dir, source):
            raise refuse(404, Refusal.NO_SAMPLE, source)
        return data_page.listing(cfg, source, page, split, q)

    @app.get("/api/samples",
             response_model=list[data_responses.Manifest], response_model_exclude_unset=True)
    def samples():
        return _samples(cfg)

    @app.post("/api/samples/{source}/{sample_id}",
              response_model=responses.Identifier, response_model_exclude_unset=True)
    def open_sample(source: Source, sample_id: str):
        # Папка просмотра рисуется заново при каждом открытии — тем же render/.
        return {"id": preview.render(_sample(source, sample_id, cfg), cfg).name}

    @app.get("/api/samples/{source}/{sample_id}/sheet.svg", response_class=Response)
    def sample_sheet(source: Source, sample_id: str) -> Response:
        _sample(source, sample_id, cfg)  # 404 для чужого имени до кэша
        file = store.path(cfg.data.paths.samples_dir, source, sample_id)
        return Response(thumbnail(source, sample_id, file.stat().st_mtime_ns),
                        media_type="image/svg+xml")


def _review_api(app: FastAPI, cfg: Config, root: Path | None) -> None:
    settings = cfg.viewer.review

    @app.get("/api/review",
             response_model=responses.ReviewResponse, response_model_exclude_unset=True)
    def review_items():
        """Дома × режимы: сколько мест и отметки; чья строка на месте — не отдаётся. reference —
        показывать ли настоящий дом отдельно, modes — сколько режимов у проверки, done — размечен
        ли дом целиком (считает сервер)."""
        if root is None:
            return {"folder": None, "items": []}
        found = review.marks(root)
        n = len(settings.rows)
        items = [{"mode": m, "house": h, "slots": n, "done": review.is_done(found, m, h, n),
                  "marks": {s: _public(found.get(review.key(m, h, s))) for s in range(n)}}
                 for m in settings.modes for h in review.houses(root)]
        return {"folder": str(root), "items": items, "reference": settings.reference,
                "modes": len(settings.modes)}

    @app.get("/api/review/{mode}/{house}/{slot}/sheet.svg", response_class=Response)
    def review_sheet(mode: Mode, house: str, slot: str) -> Response:
        """Лист места (A, B… — номер) или настоящий (`ref`); отказ модели — 422 с её кодом."""
        place = (mode, house, slot)
        return Response(sheet_svg(_sheet(root, place, settings), cfg),
                        media_type="image/svg+xml")

    @app.get("/api/review/{mode}/{house}/{slot}/house3d",
             response_model=House3dResponse, response_model_exclude_unset=True)
    def review_house(mode: Mode, house: str, slot: str):
        """Дом места объёмом, как вкладка «Дом в 3D» (хозяин 03.11: проверять по 3D-модели)."""
        try:
            return house_3d(_sheet(root, (mode, house, slot), settings), cfg)
        except PlanError as e:
            raise refuse(404, Refusal.HOUSE_NOT_BUILT, str(e)) from e

    @app.put("/api/review/{mode}/{house}/{slot}",
             response_model=responses.Saved, response_model_exclude_unset=True)
    def review_mark(mode: Mode, house: str, slot: int, mark: review.Mark):
        done = _guarded(lambda: review.save(_root(root), mode, house, slot, mark, settings))
        return {"saved": True, "done": done}


def _sheet(root: Path | None, place: tuple[Mode, str, str], settings: Review) -> FacadeSheet:
    """Лист места проверки (режим, дом, место); отказ модели — 422 с её кодом."""
    mode, house, slot = place
    row = _row(root, place, settings)
    got = _guarded(lambda: review.sheet(_root(root), mode, house, row))
    if not isinstance(got, FacadeSheet):
        raise HTTPException(422, got)
    return got


def _row(root: Path | None, place: tuple[Mode, str, str], settings: Review) -> str:
    """Папка строки на месте: `ref` — настоящий дом, номер — строка по перемешанному порядку."""
    mode, house, slot = place
    if slot == REFERENCE_SLOT:
        return calibrate.REFERENCE
    order = _guarded(lambda: review.slots(_root(root), mode, house, settings))
    if not slot.isdigit() or int(slot) >= len(order):
        raise refuse(404, Refusal.NO_REVIEW_ITEM, f"нет места {slot!r}")
    return order[int(slot)]


def _root(root: Path | None) -> Path:
    if root is None:
        raise refuse(404, Refusal.NO_REVIEW)
    return root


def _guarded(call):
    try:
        return call()
    except review.Missing as e:
        raise HTTPException(404, e.record()) from e


def _public(mark: dict | None) -> dict | None:
    """Отметка без строки: страница не должна знать, чья строка на месте."""
    return None if mark is None else {"ok": mark["ok"], "why": mark["why"]}


def _samples(cfg: Config) -> list[dict]:
    """Источники, в которых есть примеры: опись и первые имена для вкладки «Датасеты»."""
    root, shown = cfg.data.paths.samples_dir, cfg.viewer.samples.shown
    return [{"ids": store.ids(root, source)[:shown], **store.load_manifest(root, source)}
            for source in Source if store.ids(root, source)]


def _sample(source: Source, sample_id: str, cfg: Config) -> Sample:
    root = cfg.data.paths.samples_dir
    # Файл примера проверяется напрямую: список имён набора в 10 000 файлов на каждую миниатюру
    # страницы «Данные» читался бы заново.
    known = Path(sample_id).name == sample_id and not sample_id.startswith("_")
    if not (known and store.path(root, source, sample_id).is_file()):
        raise refuse(404, Refusal.NO_SAMPLE, f"{source}/{sample_id}")
    return store.read(root, source, sample_id)


def _options(cfg: Config) -> dict:
    """Режимы и подписи к классам, ролям и типам окон: страница своих списков не держит."""
    labels = cfg.drawing.labels
    modes = [{"value": m, **labels.mode[m].model_dump()} for m in Mode]
    palette_role = {k.value: v for k, v in cfg.viewer.markup.labels.role.items()}
    return {"modes": modes, "default_mode": pipeline.PlanRun.model_fields["mode"].default,
            "house3d": cfg.drawing.house3d.model_dump(),
            "palette_role": palette_role,
            **labels.model_dump(mode="json", exclude={"mode"})}


def _run_sheet(folder: Path) -> FacadeSheet:
    """Лист прогона; прогон до листа не дошёл — 404 с причиной."""
    sheet = pipeline.read_sheet(folder)
    if sheet is None:
        raise refuse(404, Refusal.NO_SHEET)
    return sheet


def _house(folder: Path, cfg: Config) -> dict:
    """Дом объёмом по листу прогона; нет листа или контур не ортогональный — 404 с причиной."""
    sheet = _run_sheet(folder)
    try:
        return house_3d(sheet, cfg)
    except PlanError as e:
        raise refuse(404, Refusal.HOUSE_NOT_BUILT, str(e)) from e


def _plans(cfg: Config) -> dict[str, Path]:
    found = {}
    for folder in cfg.viewer.paths.plans_dirs:
        for path in sorted(folder.glob("*.svg")):
            found.setdefault(path.stem, path)
    return found


def _start_plan(run: pipeline.PlanRun, svg: str | None, cfg: Config, *,
                ref_photo: tuple[bytes, str] | None = None) -> Path:
    """План из списка по имени или присланный SVG; отказ — 400 с причиной, а трасса до отказа
    с meta.json остаётся в списке прогонов."""
    plans = presets.studio_plans(cfg)
    if svg is None and run.plan not in plans:
        raise refuse(404, Refusal.NO_PLAN, run.plan)
    text = svg if svg is not None else plans[run.plan].read_text()
    out = pipeline.new_run_dir(cfg.viewer.paths.runs_dir, Path(run.plan).stem)
    try:
        folder = pipeline.generate(run, text, out, cfg, ref_photo=ref_photo)
    except pipeline.REFUSALS as e:
        raise HTTPException(400, e.record()) from e
    return folder


def _runs(runs_dir: Path, cfg: Config) -> list[dict]:
    """Прогоны с трассой карточками страницы «Дома» (viewer/houses.py), новые сверху; папки без
    meta.json со списком шагов и просмотры примеров датасета — пропуск."""
    result = []
    for meta_path in sorted(runs_dir.glob(f"*/{pipeline.META}"), reverse=True):
        with revisions.locked(meta_path.parent, shared=True):
            meta = json.loads(meta_path.read_text())
            if "steps" in meta and not preview.is_preview(meta):
                result.append(houses.card(meta_path.parent, meta, cfg))
    return result


def _run_dir(runs_dir: Path, run_id: str) -> Path:
    path = runs_dir / run_id
    if not pipeline.RUN_ID.match(run_id) or not (path / pipeline.META).exists():
        raise refuse(404, Refusal.NO_RUN, run_id)
    return path


def pipeline_view(folder: Path, meta: dict, run_id: str) -> dict:
    """Вкладка «Пайплайн» Studio: вход, шаг 1, шаг 4 и шаг 5 одной сводкой."""
    request = meta.get("request") or {}
    return {
        "run": {"id": run_id, "date": meta.get("date"), "text": request.get("text"),
                "plan": request.get("plan"), "mode": request.get("mode")},
        "plan_svg": meta.get("plan_input"),
        "spec": _spec_part(folder),
        "model": _model_part(folder, meta),
        "check": _check_part(folder, meta),
    }


def _spec_part(folder: Path) -> dict | None:
    file = folder / pipeline.SPEC
    return json.loads(file.read_text()) if file.is_file() else None


def _model_part(folder: Path, meta: dict) -> dict | None:
    step = next((s for s in meta.get("steps", []) if s.get("n") == 4 and s.get("json")), None)
    layout = meta.get("layout")
    if step is None or layout is None:
        return None
    sheet = FacadeSheet.model_validate_json((folder / step["json"]).read_text())
    elements = [e for facade in sheet.facades for e in facade.elements]
    return {"file": step["json"], "name": layout.get("model"),
            "attempts": len(layout.get("attempts", [])), "facades": len(sheet.facades),
            "elements": len(elements), "zones": sum(len(f.zones) for f in sheet.facades)}


def _check_part(folder: Path, meta: dict) -> dict | None:
    step = next((s for s in meta.get("steps", []) if s.get("n") == 5 and s.get("json")), None)
    if step is None or "errors" not in meta:
        return None
    sheet = FacadeSheet.model_validate_json((folder / step["json"]).read_text())
    openings = sum(1 for facade in sheet.facades for e in facade.elements if e.cls in OPENINGS)
    v_file = meta.get("violations")
    violations = json.loads((folder / v_file).read_text()) if v_file else []
    return {"file": step["json"], "errors": meta["errors"], "warnings": meta["warnings"],
            "openings": openings, "violations": violations}
