"""evaluation: Метрики одной командой, раздельная диагностика."""

import json

from facadebench.cli import main


def test_cli(tmp_path):
    a, b, tasks = (tmp_path / d for d in ("a", "b", "tasks"))
    for d in (a, b, tasks):
        d.mkdir()
    for key in ["one", "two"]:
        (tasks / f"{key}.json").write_text('{"min_windows":1}')
    source = a / "one.json"
    source.write_text('{"width": 5, "height": 2, "elements":[]}')
    (b / "two.json").write_text("null")
    dst, page = tmp_path / "out.json", tmp_path / "out.html"
    main(
        [
            "evaluate",
            str(source),
            "--task",
            str(tasks / "one.json"),
            "--json",
            str(dst),
            "--html",
            str(page),
        ]
    )
    assert json.loads(dst.read_text())["status"] == "FAIL"
    assert "<svg" in page.read_text()
    main(["compare", str(a), str(b), "--tasks", str(tasks), "--json", str(dst)])
    data = json.loads(dst.read_text())
    assert data["total"] == 2
    assert data["methods"]["a"]["counts"] == {"FAIL": 1, "MISSING": 1}
    assert data["methods"]["b"]["counts"] == {"INVALID": 1, "MISSING": 1}


def test_refusal_is_distinct(tmp_path):
    from facadebench.cli import compare

    for name in ("tasks", "answers"):
        (tmp_path / name).mkdir()
    (tmp_path / "tasks" / "one.json").write_text("{}")
    (tmp_path / "answers" / "one.json").write_text('{"refusal":{"code":"none"}}')
    report = compare([tmp_path / "answers"], tmp_path / "tasks")
    assert report["methods"]["answers"]["counts"] == {"REFUSED": 1}
