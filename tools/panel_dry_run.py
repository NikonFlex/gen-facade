"""Пройти HTTP-опрос на копии карточек без записи в папку участников (gf#729)."""

import argparse
import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from genfacade.metrics.human_study import Choice, PairKind
from genfacade.viewer import web_panel


def _require(condition, detail):
    if not condition:
        raise ValueError(detail)


def _answer(show, slot):
    control = show.kind is PairKind.ATTENTION
    anchor = control or show.sheets[1][2] == "raster" or (show.index + slot) % 3 == 0
    left_good = (control or show.index % 2 == 0) == show.anchor_left
    choice = Choice.LEFT if anchor == show.anchor_left else Choice.RIGHT
    return dict(left_good=left_good, right_good=not left_good, choice=choice)


def _complete(client, study, slot):
    client.headers["X-Panel-Key"] = study.keys[slot]
    total = 0
    for _ in range(len(study.schedule[slot]) + 2):
        page = client.get("/current").raise_for_status().json()
        stage = web_panel.Stage(page["stage"])
        if stage is web_panel.Stage.DONE:
            _require(page["index"] == page["total"], "Преждевременное завершение")
            return total
        if stage is web_panel.Stage.BREAK:
            client.post("/resume").raise_for_status()
            continue
        i = page["index"]
        show = study.schedule[slot][i]
        for field in ("left", "right", "plan"):
            _require(page[field].startswith("data:image/png;base64,"), field)
        client.post(f"/answer/{i}", json=_answer(show, slot)).raise_for_status()
        total += show.kind is PairKind.BASE
    raise RuntimeError(f"Место {slot} не дошло до конца опроса")


def run(source, folder):
    for path in [source / "manifest.json", *source.glob("*.png")]:
        (folder / path.name).symlink_to(path.resolve())
    study = web_panel.Study(folder)
    with TestClient(web_panel.create_app(study)) as client:
        votes = sum(_complete(client, study, slot) for slot in study.schedule)
    size = len(study.keys)
    _require(votes == {9: 426, 12: 561}[size], f"Получено {votes} основных голосов")
    report = study.analyze()
    _require(report["accepted"] == size, "Ошибка допуска")
    for table in report["modes"].values():
        ranks = table["method_ranks"]
        valid = all(r["strength_ranks"] and r["holm"] is None for r in ranks.values())
        _require(len(ranks) == 47 and valid, "Ошибка рангов")
        _require(table["strengths"]["raster"]["estimate"] > 0, "Ошибка Davidson")
        _require(sum(table["itt"]["gpt"].values()) == size * 8, "Ошибка ITT")
    return dict(synthetic=True, base_votes=votes, **report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(run(args.source, Path(folder)), allow_nan=False))


if __name__ == "__main__":
    main()
