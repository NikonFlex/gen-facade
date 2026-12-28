"""HTML-представления реестра и локальные операции редактирования."""

import json
from collections import Counter
from enum import StrEnum
from functools import cache
from html import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import Field

from lume import contracts, data, intent, pipeline
from lume.cad.model import Lighting
from lume.contracts.migration_registry import load_interface_registry
from lume.contracts.openapi import build_studio_openapi
from lume.contracts.style_registry import load_style_registry

from . import cards, pages, showcase_ui, stats
from .cards import Run, Snapshot, render_run
from .storage import Choice, House, Markup, Projects, Store, Vote


class Variant(Snapshot):
    model: str
    output: str
    svg: str = ""


class Comparison(Snapshot):
    input_id: str
    left: Variant
    right: Variant


class Workspace(Snapshot):
    showcase: tuple[pipeline.ShowcaseHouse | pipeline.GallerySlot, ...] = ()
    compact: tuple[pipeline.GallerySlot, ...] = ()
    queue: tuple[str, ...] = ()
    runs: tuple[Run, ...] = ()
    comparison: Comparison | None = None
    rules: tuple[str, ...] = ()
    manifest: tuple[str, ...] = ()


class Section(StrEnum):
    STUDIO = "/studio"
    LAB = "/lab"
    MARKUP = "/markup"
    DATA = "/data"
    CATALOG = "/catalog"
    RULES = "/rules"
    REVIEW = "/review"
    STUDY = "/study"


def _catalog() -> str:
    registry = load_style_registry()
    headings = "".join(f"<th>{escape(p.label)}</th>" for p in registry.profiles)
    rows = []
    for item in registry.items:
        cells = "".join(
            f"<td>{item.evidence_by_profile[str(p.profile_id)]}</td>" for p in registry.profiles
        )
        rows.append(f"<tr><th>{escape(item.name)}</th>{cells}</tr>")
    return f"<table><tr><th>Позиция</th>{headings}</tr>{''.join(rows)}</table>"


@cache
def build_live_workspace(profile_ids: tuple[int, ...] | None = None) -> Workspace:
    if profile_ids is None:
        items = pipeline.hundred_gallery_slots()
        keys = tuple(s.slot_id for s in items)
        manifest = tuple(f"{s.style_label} · № {s.slot_id} · seed {s.seed}" for s in items)
    else:
        items = pipeline.build_showcase_gallery(profile_ids)
        keys = tuple(h.house_id for h in items)
        manifest = tuple(
            f"{h.style_label} · {h.house_id} · {h.rich_case.case.inputs.manifest.plan_sha256}"
            for h in items
        )
    return Workspace(
        showcase=items,
        compact=pipeline.compact_gallery_slots() if profile_ids is None else (),
        queue=keys,
        comparison=Comparison(
            input_id=keys[0],
            left=Variant(model="AnalyticPrior", output=""),
            right=Variant(model="Rule-based", output=""),
        )
        if keys
        else None,
        manifest=manifest,
        rules=tuple(
            f"G · {i.geometry_predicate_id} / {i.name} · {i.geometry_rule}"
            for i in load_style_registry().items
        ),
    )


@cache
def _lab(profile_id: int, seed: int):
    return tuple(cards.lab_results(pipeline.build_showcase_house(profile_id, seed)))


def _compare(pair, section, store, first):
    lab = section is Section.LAB
    results = _lab(first.style_profile_id, first.seed) if first is not None else ()
    if results and lab:
        return pages.laboratory(results)
    if pair is None:
        return "<p>Нет пары для сравнения</p>" + pages.vote_form("disabled")
    content = f"<h2>{escape(pair.input_id)}</h2>" if lab else ""
    content += '<section class="pair">'
    images = {name: pages.drawing(svg) for name, svg, _ in results}
    for label, variant in (("A", pair.left), ("B", pair.right)):
        title = escape(variant.model) if lab else f"Вариант {label}"
        image = images[variant.model] if results else variant.svg
        content += f"<article><h2>{title}</h2>{image}{escape(variant.output)}</article>"
    content += "</section>"
    if not lab:
        content += pages.vote_form("")
    if section is Section.STUDY:
        counts = Counter(store.votes(pair.model_dump_json()))
        votes = " · ".join(f"{key} = {counts[key]}" for key in Choice)
        content += (
            f"<article><h3>{votes}</h3>"
            + stats.summary(*(counts[k] for k in Choice))
            + "</article>"
        )
    return content


class Screens:
    def __init__(self, space, store, projects):
        self.space = space
        self.store = store
        self.projects = projects

    def studio(self, key, mode):
        doc = self.store.read(House)
        runs = "".join(render_run(run) for run in self.space.runs)
        editor = f"""<details><summary>Версия {doc.version} · Сохранить описание</summary>
        <form data-api="/studio"><input name="version" type="hidden" value="{doc.version}">
        <textarea name="house">{escape(doc.house)}</textarea><button>Сохранить</button>
        </form></details>"""
        body = (
            showcase_ui.gallery(self.space.showcase, mode)
            if not key
            else showcase_ui.create_form()
            + showcase_ui.project(
                self.projects.find(key), key, mode, self.projects.views(key, mode)
            )
        )
        if self.space.compact and not key:
            ids = ",".join(s.slot_id for s in self.space.compact)
            compact = (
                f'<a href="/gallery?slots={ids}&amp;lighting={mode}">Компактные дома от 5 м →</a>'
            )
            body = compact + body
        return runs + body + editor

    def gallery(self, route):
        default = self.endpoint(route)

        def show(house: str = "", lighting: Lighting = Lighting.DAY, slots: str = ""):
            if not slots or house:
                return default(house, lighting)
            ids = slots.split(",")
            if len(set(ids)) != len(ids) or any(not key.isdecimal() for key in ids):
                raise HTTPException(
                    422,
                    detail={
                        "status": contracts.SearchStatus.NEEDS_INPUT,
                        "code": contracts.RefusalCode.INVALID_SPEC,
                        "reason": "Ожидаются номера домов без повторов",
                    },
                )
            index = {
                item.slot_id
                if isinstance(item, pipeline.GallerySlot)
                else str(item.style_profile_id): item
                for item in (*self.space.showcase, *self.space.compact)
            }
            if missing := set(ids).difference(index):
                raise HTTPException(
                    404,
                    detail={
                        "status": contracts.SearchStatus.NEEDS_INPUT,
                        "code": contracts.RefusalCode.NEEDS_INPUT,
                        "reason": "Нет домов с номерами " + ", ".join(sorted(missing)),
                    },
                )
            items = tuple(index[key] for key in ids)
            body = showcase_ui.gallery(items, lighting, slots)
            return HTMLResponse(pages.page(route, Section, body))

        return show

    def markup(self):
        doc = self.store.read(Markup)
        scene = ("", "")
        if self.space.showcase:
            key = str(self.space.showcase[0].style_profile_id)
            item = self.projects.find(key)
            views = self.projects.views(key, Lighting.DAY)
            scene = (
                showcase_ui.drawing(views["facade.svg"]),
                showcase_ui.viewer(item, f"/artifacts/{key}/mesh.glb", Lighting.DAY),
            )
        return pages.markup(doc.queue if doc.version else self.space.queue, doc.version, scene)

    def content(self, section, key, mode):
        space = self.space
        match section:
            case Section.STUDIO:
                return self.studio(key, mode)
            case Section.MARKUP:
                return self.markup()
            case Section.CATALOG:
                return pages.catalog(_catalog())
            case Section.RULES:
                return pages.rules() + pages.dashboard(space.rules)
            case Section.DATA:
                data_sources = (
                    "Синтетика · 24×6×6×3 · пространство рецептов",
                    "строим.дом.рф · 🔒 Split.TEST · только экзамен",
                    "BuildingNet · 🔒 требуется подтверждение некоммерческого использования",
                )
                return pages.dashboard(data_sources + space.manifest)
        first = space.showcase[0] if (space.queue and space.showcase) else None
        return _compare(space.comparison, section, self.store, first)

    def endpoint(self, route):
        def show(house: str = "", lighting: Lighting = Lighting.DAY):
            content = self.content(Section(route.path), house, lighting)
            return HTMLResponse(pages.page(route, Section, content))

        return show


class Creation(Snapshot):
    style: int = Field(ge=1, le=24)
    seed: int = Field(default=1, ge=0)
    brief: str = ""
    contour: data.Template = data.Template.RECTANGLE
    roof: contracts.RoofKind = contracts.RoofKind.GABLE
    terrain: contracts.TerrainMode = contracts.TerrainMode.FLAT
    priority: contracts.YardPriority = contracts.YardPriority.BALANCED


class Restyle(Snapshot):
    house_id: str
    style: int = Field(ge=1, le=24)


class Locks(Snapshot):
    house_id: str
    pinned_slot_ids: frozenset[str] = frozenset()
    pinned_catalog_ids: frozenset[int] = frozenset()
    roof: contracts.RoofKind | None = None
    opening: contracts.PlanOpening | None = None


def _create(doc, reference):
    text = json.dumps(dict(text=doc.brief, style_profile_id=doc.style, roof_request=doc.roof))
    parsed = intent.parse_brief(text, reference.plan)
    if isinstance(parsed, intent.IntentRefusal):
        raise ValueError(parsed.reason)
    levels = max(count for _, count in parsed.wing_storeys)
    recipe = data.Recipe(
        style_profile_id=parsed.style_profile_id,
        template=doc.contour,
        roof=doc.roof,
        full_storeys=2 if doc.contour is data.Template.EXTENSION else levels,
        has_attic=parsed.has_attic,
    )
    options = data.RichHouseOptions(recipe=recipe, terrain_mode=doc.terrain, priority=doc.priority)
    return cards.build_custom(doc.seed, options)


def _edits(app, projects):
    @app.post("/studio/create")
    def create(doc: Creation):
        return projects.publish(_create(doc, projects.find("1")))

    @app.post("/studio/restyle")
    def restyle(doc: Restyle):
        return projects.publish(cards.revised(projects.find(doc.house_id), doc.style, None))

    @app.post("/studio/pin")
    def pin(doc: Locks):
        item = projects.find(doc.house_id)
        changes = dict(
            roof_kind=doc.roof,
            opening=doc.opening,
            pinned_catalog_ids=doc.pinned_catalog_ids,
            pinned_slot_ids=doc.pinned_slot_ids,
        )
        return projects.publish(cards.revised(item, item.style_profile_id, changes))

    @app.exception_handler(ValueError)
    def invalid(_request, exc):
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": str(exc)}, status_code=422)


def _artifacts(app, projects):
    @app.api_route("/studio/mesh/{house_key}")
    def mesh(house_key: str, lighting: Lighting = Lighting.DAY):
        return Response(projects.mesh(house_key, lighting), media_type="model/gltf-binary")

    @app.api_route("/markup/sheet")
    def sheet():
        return cards.measure(projects.find("1"), projects.views("1", Lighting.DAY)["facade.svg"])

    @app.post("/markup/brief")
    def brief(sheet: data.FacadeMarkupSheet):
        return dict(brief=data.synthesize_brief_from_markup(sheet))

    @app.api_route("/artifacts/{house_id}/{artifact_name}")
    def artifact(house_id: str, artifact_name: str, lighting: Lighting = Lighting.DAY):
        if artifact_name not in showcase_ui.DOWNLOADS:
            raise HTTPException(404)
        render = projects.views if artifact_name in showcase_ui.DOWNLOADS[:3] else projects.bundle
        payload = render(house_id, lighting)[artifact_name]
        return Response(
            payload,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{artifact_name}"'},
        )


def _save(store, doc):
    version = store.save(doc)
    if version is None:
        raise HTTPException(409, "version_conflict")
    return {"version": version}


def _documents(app, store, workspace):
    @app.post(Section.STUDIO)
    def edit(doc: House):
        return _save(store, doc)

    @app.post(Section.MARKUP)
    def enqueue(doc: Markup):
        return _save(store, doc)

    @app.post(Section.STUDY)
    def vote(ballot: Vote):
        if workspace.comparison is None:
            raise HTTPException(409, "no_comparison")
        store.record(workspace.comparison.model_dump_json(), ballot.choice)
        return ballot


_EMPTY = Workspace()


def create_app(database: Path, workspace: Workspace = _EMPTY) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(database)
    store.initialize()
    projects = Projects((*workspace.showcase, *workspace.compact))
    screens = Screens(workspace, store, projects)
    app.add_api_route("/openapi.json", build_studio_openapi)
    app.add_api_route("/", lambda: RedirectResponse("/studio"))
    for route in load_interface_registry().studio_routes:
        view = screens.endpoint(route)
        app.add_api_route(route.path, view, name=route.path)
        if route.path == Section.STUDIO:
            app.add_api_route("/gallery", screens.gallery(route))
    _edits(app, projects)
    _documents(app, store, workspace)
    _artifacts(app, projects)
    return app


def create_live_app(
    database: Path,
    profile_ids: tuple[int, ...] | None = None,
    *,
    profiles: tuple[int, ...] | None = None,
) -> FastAPI:
    selection = profile_ids if profile_ids is not None else profiles
    return create_app(database, build_live_workspace(selection))
