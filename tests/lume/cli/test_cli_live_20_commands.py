"""Приёмка исполнения по файлам, а не только по коду возврата."""

import json

import pytest
from PIL import Image, ImageDraw

from lume import cli
from lume.contracts.migration_registry import load_interface_registry


def _inputs(folder):
    raster = folder / "test.png"
    image = Image.new("RGB", (800, 600), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((50, 200, 750, 500), "red")
    pen.polygon([(50, 199), (400, 50), (750, 199)], "blue")
    pen.rectangle((100, 300, 180, 499), "black")
    image.save(raster)
    plan = folder / "plan.json"
    corners = [dict(x=x, y=y) for x, y in ((0, 6), (0, 0), (8, 0), (8, 6))]
    walls = [
        dict(wall_id=str(i), wing_id="main", start=corners[i - 1], end=p)
        for i, p in enumerate(corners)
    ]
    door = dict(opening_id="d", wall_id="2", offset_m=1, width_m=1, height_m=2.1, sill_m=0)
    room = dict(
        room_id="r",
        role="living",
        storey_index=1,
        in_attic=False,
        wall_ids=["0", "1", "2", "3"],
        privacy_budget=1,
    )
    plan.write_text(
        json.dumps(
            dict(walls=walls, openings=[door], door_opening_ids=["d"], rooms=dict(rooms=[room]))
        )
    )
    return {"run": plan, "batch": plan, "vectorize": raster}


@pytest.mark.slow
def test_cli_live_commands(tmp_path):
    inputs = _inputs(tmp_path)
    for cmd in load_interface_registry().cli_commands:
        folder = tmp_path / cmd.name
        args = [cmd.name, *cmd.required_flags, "--output", str(folder), "--style", "1"]
        if cmd.name in inputs:
            args.extend(["--input", str(inputs[cmd.name])])
        result = cli.dispatch([*args, "--seed", "1", "--port", "18765", "--brief", "стиль 1"])
        assert result.reason is cli.Outcome.SUCCESS, cmd.name
        report = json.loads((folder / "report.json").read_text())
        assert report["command"] == cmd.name and report["result"]
    assert len(json.loads((tmp_path / "studio/report.json").read_text())["result"]) == 24
    assert (tmp_path / "train/wall.lume").stat().st_size > 100
    assert (tmp_path / "export/mesh.glb").read_bytes().startswith(b"glTF")
    assert len(json.loads((tmp_path / "bench/report.json").read_text())["result"]) >= 4


def test_cli_new_flags_check_and_refusals(tmp_path):
    target = tmp_path / "never"
    assert cli.main(["studio", "--output", str(target), "--dry-run"]) == 0
    assert not target.exists()
    assert cli.main(["run", "--style", "25"]) == 2
    source = tmp_path / "broken.json"
    source.write_text("{}")
    assert cli.main(["run", "--input", str(source)]) == 1
    assert cli.main(["vectorize", "--collect", "--input", str(source)]) == 1
    assert cli.main(["rules"]) == 0
