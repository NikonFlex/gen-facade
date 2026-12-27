"""Документы редактора и очереди с атомарной проверкой версии в SQLite."""

import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from threading import Lock
from typing import Self

from pydantic import Field, model_validator

from lume import pipeline

from .cards import Snapshot


class House(Snapshot):
    version: int = Field(ge=0)
    house: str


class Markup(Snapshot):
    version: int = Field(ge=0)
    queue: tuple[str, ...]

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(set(self.queue)) != len(self.queue):
            raise ValueError("Повтор дома в очереди")
        return self


class Choice(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    TIE = "tie"


class Vote(Snapshot):
    choice: Choice


@dataclass(frozen=True)
class Store:
    path: Path

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            yield db

    def initialize(self) -> None:
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS documents (kind TEXT PRIMARY KEY, body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS votes (pair TEXT, choice TEXT)")
            for doc in (House(version=0, house=""), Markup(version=0, queue=())):
                db.execute(
                    "INSERT OR IGNORE INTO documents VALUES (?, ?)",
                    (type(doc).__name__, doc.model_dump_json()),
                )

    @contextmanager
    def locked(self) -> Generator[sqlite3.Connection]:
        with self.transaction() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def read[T: (House, Markup)](self, model: type[T]) -> T:
        with self.transaction() as db:
            return _read_document(db, model)

    def save(self, doc: House | Markup) -> int | None:
        with self.locked() as db:
            current = _read_document(db, type(doc))
            if current.version != doc.version:
                return None
            updated = doc.model_copy(update={"version": current.version + 1})
            _write_document(db, updated)
            return updated.version

    def record(self, pair: str, choice: Choice) -> None:
        with self.transaction() as db:
            db.execute("INSERT INTO votes VALUES (?, ?)", (pair, choice.value))

    def votes(self, pair: str) -> tuple[Choice, ...]:
        with self.transaction() as db:
            rows = db.execute("SELECT choice FROM votes WHERE pair=?", (pair,))
            return tuple(Choice(row[0]) for row in rows)


def _read_document[T: House | Markup](db: sqlite3.Connection, model: type[T]) -> T:
    row = db.execute("SELECT body FROM documents WHERE kind=?", (model.__name__,)).fetchone()
    return model.model_validate_json(row[0])


def _write_document(db: sqlite3.Connection, doc: House | Markup) -> None:
    db.execute(
        "UPDATE documents SET body=? WHERE kind=?", (doc.model_dump_json(), type(doc).__name__)
    )


class _LazyProject:
    def __init__(self, slot: pipeline.GallerySlot):
        self.slot = slot
        self.lock = Lock()
        self.certified = None
        self.house = None
        self.previews = {}

    def solution(self):
        if self.certified is None:
            self.certified = self.slot.solve()
        return self.certified

    def project(self):
        with self.lock:
            if self.house is None:
                self.house = self.solution().project()
                self.certified = None
                self.previews.clear()
            return self.house

    def preview(self, mode):
        with self.lock:
            if self.house is None:
                if mode not in self.previews:
                    self.previews[mode] = self.solution().mesh(mode)
                return self.previews[mode]


class Projects:
    """У каждого приложения свои снимки, ключи версий никогда не переиспользуются."""

    def __init__(self, items):
        from functools import lru_cache

        self.items = {}
        for item in items:
            if isinstance(item, pipeline.GallerySlot):
                self.items[item.slot_id] = _LazyProject(item)
            else:
                self.items[str(item.style_profile_id)] = self.items[item.house_id] = item
        self.views = lru_cache(maxsize=12)(self._views)
        self.bundle = lru_cache(maxsize=4)(self._bundle)

    def _entry(self, key):
        from fastapi import HTTPException

        if key not in self.items:
            raise HTTPException(404, "Дом не найден")
        return self.items[key]

    def find(self, key):
        item = self._entry(key)
        return item.project() if isinstance(item, _LazyProject) else item

    def mesh(self, key, mode):
        item = self._entry(key)
        if isinstance(item, _LazyProject):
            payload = item.preview(mode)
            if payload is not None:
                return payload
        return self.views(key, mode)["mesh.glb"]

    def publish(self, item):
        self.items[item.house_id] = item
        return dict(house_id=item.house_id, style=item.style_profile_id)

    def _views(self, key, mode):
        from lume.pipeline import render_showcase_views

        return render_showcase_views(self.find(key), mode)

    def _bundle(self, key, mode):
        from tempfile import TemporaryDirectory

        from lume.pipeline import export_showcase_bundle

        from .showcase_ui import DOWNLOADS

        with TemporaryDirectory() as root:
            out = Path(root) / "bundle"
            export_showcase_bundle(self.find(key), out, mode)
            return {name: (out / name).read_bytes() for name in DOWNLOADS}
