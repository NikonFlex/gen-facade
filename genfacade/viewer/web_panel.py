"""Изолированный сервер 2AFC. Запуск python3 -m genfacade.viewer.web_panel --help."""

import argparse
import json
import secrets
from enum import StrEnum
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from genfacade.metrics import human_study
from genfacade.schema import Refusal, refusal_record
from genfacade.viewer import panel_demo, panel_material, review

STATIC = Path(__file__).with_name("static")


class Stage(StrEnum):
    SHOW = "show"
    BREAK = "break"
    DONE = "done"


TRANSITIONS = {Stage.SHOW: {Stage.SHOW, Stage.BREAK, Stage.DONE},
               Stage.BREAK: {Stage.SHOW}, Stage.DONE: set()}


class Progress(BaseModel):
    stage: Stage = Stage.SHOW
    index: int = 0
    votes: list[human_study.Response | human_study.Skip] = Field(default_factory=list)


def _write(path, content):
    temp = path.with_suffix(".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def _require(condition):
    if not condition:
        raise HTTPException(409, refusal_record(Refusal.INVALID_REQUEST, "Обновите страницу"))


def _advance(progress, index, answer):
    if answer is None:
        _require(progress.stage is Stage.BREAK)
        target = Stage.SHOW
    else:
        _require(progress.stage is Stage.SHOW and index == progress.index)
        progress.votes.append(answer)
        progress.index += 1
        target = {human_study.BLOCK: Stage.BREAK,
                  2 * human_study.BLOCK: Stage.DONE}.get(progress.index, Stage.SHOW)
    _require(target in TRANSITIONS[progress.stage])
    progress.stage = target


class Study(panel_material.Material):
    def __init__(self, root: Path):
        super().__init__(root)
        self.root = root
        with review.locked(root, human_study.VOTE_LOCK):
            path = root / "links.json"
            if not path.exists():
                keys = [secrets.token_urlsafe(24) for _ in self.schedule]
                for slot in self.schedule:
                    initial = Progress()
                    self._skip(slot, initial)
                    if self._path(slot).exists():
                        if self._read(slot) != initial:
                            raise ValueError("Есть ответы без файла ссылок")
                    else:
                        _write(self._path(slot), initial.model_dump_json())
                _write(path, json.dumps(dict(signature=self.signature, keys=keys)))
            data = json.loads(path.read_text())
            if data["signature"] != self.signature:
                raise ValueError("Материалы или расписание изменились. Нужна отдельная папка.")
            self.keys = data["keys"]
            if len(self.keys) != len(self.schedule) or len(set(self.keys)) != len(self.keys):
                raise ValueError("Нужно по одной уникальной ссылке на место")

    def _skip(self, slot, progress):
        while progress.stage is Stage.SHOW:
            show = self.schedule[slot][progress.index]
            reason = self.skips.get((show.house, show.condition))
            if reason is None:
                break
            _advance(progress, progress.index, reason)

    def _path(self, slot):
        return self.root / f"slot-{slot}.json"

    def _read(self, slot):
        try:
            progress = Progress.model_validate_json(self._path(slot).read_bytes())
            if progress.index != len(progress.votes):
                raise ValueError("Номер показа расходится с ответами")
            return progress
        except ValueError as error:
            detail = refusal_record(Refusal.BAD_STUDY, "Повреждён файл ответов")
            raise HTTPException(503, detail) from error

    def slot(self, key):
        if key not in self.keys:
            raise HTTPException(404, refusal_record(Refusal.NO_STUDY_ITEM, "Проверьте ссылку"))
        return self.keys.index(key)

    def current(self, key):
        slot = self.slot(key)
        progress = self._read(slot)
        shows = self.schedule[slot]
        page = dict(stage=progress.stage, index=progress.index,
                    block=human_study.BLOCK, total=len(shows))
        if progress.stage is Stage.SHOW:
            page.update(self.display(shows[progress.index]))
        return page

    def save(self, key, index=None, answer=None):
        slot = self.slot(key)
        with review.locked(self.root, human_study.VOTE_LOCK):
            progress = self._read(slot)
            _advance(progress, index, answer)
            self._skip(slot, progress)
            _write(self._path(slot), progress.model_dump_json())

    def analyze(self, iterations=human_study.ITERATIONS):
        with review.locked(self.root, human_study.VOTE_LOCK):
            votes = {slot: self._read(slot).votes for slot in self.schedule}
        return human_study.analyze_panel(self.schedule, votes, self.reports, iterations,
                                         unavailable=self.unavailable)


def create_app(study):
    app = FastAPI(openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def page():
        template = (STATIC / "panel.html").read_text(encoding="utf-8")
        choices = [(human_study.Choice.LEFT, "Левый"), (human_study.Choice.TIE, "Равны"),
                   (human_study.Choice.RIGHT, "Правый")]
        html = template.replace("/* choices */ []", json.dumps(choices))
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @app.get("/current")
    def current(x_panel_key: str = Header("")):
        return JSONResponse(study.current(x_panel_key), headers={"Cache-Control": "no-store"})

    @app.post("/answer/{index}")
    def answer(index: int, record: human_study.Response, x_panel_key: str = Header("")):
        study.save(x_panel_key, index, record)

    @app.post("/resume")
    def resume(x_panel_key: str = Header("")):
        study.save(x_panel_key)

    @app.exception_handler(OSError)
    async def disk_error(request, error):
        detail = refusal_record(Refusal.BAD_STUDY, "Проверьте сохранение, обновив страницу")
        return JSONResponse({"detail": detail}, status_code=503)

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Закрытая папка опыта с manifest.json")
    parser.add_argument("--demo", type=int, choices=human_study.DESIGNS, help="Создать синтетику")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--analyze", action="store_true", help="Отчёт JSON в stdout")
    parser.add_argument("--iterations", type=int, default=human_study.ITERATIONS)
    args = parser.parse_args()
    if args.demo:
        args.root.mkdir(parents=True, exist_ok=False)
        panel_demo.build(args.root, args.demo)
    study = Study(args.root)
    if args.analyze:
        print(json.dumps(study.analyze(args.iterations), allow_nan=False, ensure_ascii=False))
        return
    for slot, key in enumerate(study.keys):
        url = f"http://127.0.0.1:{args.port}/#{key}"
        print(slot, study.schedule[slot][0].role, url, flush=True)
    uvicorn.run(create_app(study), host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
