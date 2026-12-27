"""HTML-представления реестра и локальные операции редактирования."""

from collections import Counter
from collections.abc import Callable
from enum import StrEnum
from html import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from lume.contracts.migration_registry import StudioRouteSpec, load_interface_registry
from lume.contracts.openapi import build_studio_openapi
from lume.contracts.style_registry import load_style_registry

from .cards import Run, Snapshot, render_run
from .storage import Choice, House, Markup, Store, Vote


class Variant(Snapshot):
    model: str
    output: str


class Comparison(Snapshot):
    input_id: str
    left: Variant
    right: Variant


class Workspace(Snapshot):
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


def _lines(values: tuple[str, ...]) -> str:
    return "<ol>" + "".join(f"<li>{escape(value)}</li>" for value in values) + "</ol>"


def _compare(pair: Comparison | None, section: Section, store: Store) -> str:
    if pair is None:
        return "<p>Нет пары для сравнения</p>"
    lab = section is Section.LAB
    content = f"<h2>{escape(pair.input_id)}</h2>" if lab else ""
    for label, variant in (("A", pair.left), ("B", pair.right)):
        title = escape(variant.model) if lab else label
        content += f"<article><h3>{title}</h3><pre>{escape(variant.output)}</pre></article>"
    if section is Section.STUDY:
        counts = Counter(store.votes(pair.model_dump_json()))
        content += _lines(tuple(f"{key} = {counts[key]}" for key in Choice))
    return content


def _content(section: Section, space: Workspace, store: Store) -> str:
    match section:
        case Section.STUDIO:
            house = store.read(House)
            runs = "".join(render_run(run) for run in space.runs)
            return f"<p>Версия {house.version}</p><pre>{escape(house.house)}</pre>{runs}"
        case Section.MARKUP:
            markup = store.read(Markup)
            return f"<p>Версия {markup.version}</p>" + _lines(markup.queue)
        case Section.DATA:
            return _lines(space.manifest)
        case Section.RULES:
            return _lines(space.rules)
        case Section.CATALOG:
            return _catalog()
    return _compare(space.comparison, section, store)


_STYLE = """<style>
body{font:1rem/1.5 system-ui;margin:2rem auto;max-width:72rem;padding:0 1rem;color:#173042}
nav{display:flex;flex-wrap:wrap;gap:1rem}a{color:#00635d}h1{font-size:1.5rem}
article{border-left:4px solid #00635d;padding:1rem;background:#f1f7f6;margin:1rem 0}
h2,h3{margin:0}pre,article{overflow-wrap:anywhere;white-space:pre-wrap}
main{overflow:auto}table{border-collapse:collapse}th,td{border:1px solid #b5cace;padding:.5rem}
td{text-align:center}th{background:#edf5fa}
</style>"""


def _page(route: StudioRouteSpec, space: Workspace, store: Store) -> Callable[[], HTMLResponse]:
    section = Section(route.path)
    nav = " ".join(f'<a href="{s}">{s.name}</a>' for s in Section)

    def show() -> HTMLResponse:
        return HTMLResponse(
            '<!doctype html><html lang="ru"><meta charset="utf-8">'
            f"{_STYLE}<title>LUME · {section.name}</title><nav>{nav}</nav>"
            f"<main><h1>{escape(route.summary)}</h1>{_content(section, space, store)}</main></html>"
        )

    return show


class ConflictCode(StrEnum):
    VERSION = "version_conflict"
    NO_PAIR = "no_comparison"


def _save(store: Store, doc: House | Markup) -> dict[str, int]:
    version = store.save(doc)
    if version is None:
        raise HTTPException(409, ConflictCode.VERSION)
    return {"version": version}


_EMPTY = Workspace()


def create_app(database: Path, workspace: Workspace = _EMPTY) -> FastAPI:
    """Подключить файл проекта и входные снимки. Публичная схема фиксирует GET."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(database)
    store.initialize()
    app.add_api_route("/openapi.json", build_studio_openapi)
    for route in load_interface_registry().studio_routes:
        app.add_api_route(route.path, _page(route, workspace, store), name=route.path)

    @app.post(Section.STUDIO)
    def edit(doc: House) -> dict[str, int]:
        return _save(store, doc)

    @app.post(Section.MARKUP)
    def enqueue(doc: Markup) -> dict[str, int]:
        return _save(store, doc)

    @app.post(Section.STUDY)
    def vote(ballot: Vote) -> Vote:
        if workspace.comparison is None:
            raise HTTPException(409, ConflictCode.NO_PAIR)
        store.record(workspace.comparison.model_dump_json(), ballot.choice)
        return ballot

    return app
