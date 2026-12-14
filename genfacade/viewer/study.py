"""Опыт с оценками людей в смотрелке (gf#389): пара слепых листов и голос 2AFC.

Страница и API получают только непрозрачные имена листов: какой лист чьей строки — знает
manifest.json на сервере (metrics/human_study.py). Голос пишется строкой в votes/<оценщик>.jsonl
под файловым замком папки: на страницу смотрят несколько человек сразу, и две записи не должны
перемешаться. Отметка пары идемпотентна: повторный голос той же пары файл не дописывает.
"""

from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse

from genfacade.metrics import human_study
from genfacade.schema import Refusal, refusal_record
from genfacade.viewer import responses, review

STATIC = files(__package__).joinpath("static")


def _refuse(status: int, code: Refusal, detail: str) -> HTTPException:
    return HTTPException(status, refusal_record(code, detail))


def _root(root: Path | None) -> Path:
    """Папка собранного опыта; None или пустая папка — отказ с понятным текстом."""
    if root is None or not (root / human_study.MANIFEST).is_file():
        raise _refuse(404, Refusal.NO_STUDY, str(root) if root else "outputs/study")
    return root


def _rater(rater: str) -> str:
    """Безопасное имя файла голосов; чужое имя — 422, а не файл вне папки."""
    try:
        return human_study.rater_file(rater)
    except human_study.StudyError as error:
        raise _refuse(422, Refusal.INVALID_REQUEST, f"rater: {error}") from error


def _url(name: str) -> str:
    return f"/api/study/sheet/{name}"


def answered(study: Path, rater: str) -> set[str]:
    """Пары, за которые этот оценщик уже голосовал."""
    return {vote.pair_id for vote in human_study.read_votes(study, rater)}


def next_pair(study: Path, rater: str) -> dict:
    """Первая невыполненная пара: без названий строк, только непрозрачные ссылки."""
    found = human_study.load_manifest(study)["pairs"]
    seen = answered(study, rater)
    for index, pair in enumerate(found):
        if pair["id"] not in seen:
            return {"pair_id": pair["id"], "index": index, "total": len(found),
                    "left_url": _url(pair["left"]), "right_url": _url(pair["right"])}
    return {"done": True, "total": len(found)}


def _done(study: Path, rater: str, total: int) -> bool:
    return len(answered(study, rater)) >= total


def api(app: FastAPI, root: Path | None) -> None:
    """Страница и три эндпоинта опыта; каждый — отдельной функцией."""
    _page(app)
    _sheet_api(app, root)
    _vote_api(app, root)


def _page(app: FastAPI) -> None:
    @app.get("/study", response_class=FileResponse)
    def page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("study.html")))


def _sheet_api(app: FastAPI, root: Path | None) -> None:
    @app.get("/api/study/next",
             response_model=responses.StudyResponse, response_model_exclude_unset=True)
    def pair_for(rater: str = ""):
        study = _root(root)
        safe = _rater(rater)
        try:
            return next_pair(study, safe)
        except human_study.StudyError as error:
            raise _refuse(409, Refusal.BAD_STUDY, str(error)) from error

    @app.get("/api/study/sheet/{name}", response_class=Response)
    def sheet(name: str) -> Response:
        study = _root(root)
        try:
            path = human_study.sheet_path(study, name)
        except human_study.StudyError as error:
            raise _refuse(404, Refusal.NO_STUDY_ITEM, str(error)) from error
        return FileResponse(str(path), media_type="image/svg+xml")


def _vote_api(app: FastAPI, root: Path | None) -> None:
    @app.post("/api/study/vote",
              response_model=responses.VoteResponse, response_model_exclude_unset=True)
    def save(record: human_study.Vote):
        study = _root(root)
        safe = _rater(record.rater)
        pairs = {pair["id"] for pair in human_study.load_manifest(study)["pairs"]}
        if record.pair_id not in pairs:
            raise _refuse(404, Refusal.NO_STUDY_ITEM, record.pair_id)
        try:
            return _save(study, safe, record, len(pairs))
        except human_study.StudyError as error:
            raise _refuse(409, Refusal.BAD_STUDY, str(error)) from error


def _save(study: Path, rater: str, record: human_study.Vote, total: int) -> dict:
    """Запись голоса под замком: пара уже оценена — файл не растёт."""
    with review.locked(study, human_study.VOTE_LOCK):
        if record.pair_id in answered(study, rater):
            return {"saved": True, "duplicate": True, "done": _done(study, rater, total)}
        path = human_study.votes_path(study, rater)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as out:
            out.write(record.model_dump_json() + "\n")
        return {"saved": True, "duplicate": False, "done": _done(study, rater, total)}
