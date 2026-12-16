"""Проверка скрипта сборки 9 демонстрационных домов (gf#660)."""

from __future__ import annotations

import json
from pathlib import Path

from tools import build_demo_pack


def test_demo_pack_has_nine_cases_and_dry_run(capsys) -> None:
    rc = build_demo_pack.main(["--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Всего: 9" in out
    assert len(build_demo_pack.DEMO_CASES) == 9
    kinds = [c.kind for c in build_demo_pack.DEMO_CASES]
    assert kinds.count(build_demo_pack.DemoKind.STYLE) == 7
    assert kinds.count(build_demo_pack.DemoKind.OBJ3D) == 1
    assert kinds.count(build_demo_pack.DemoKind.PHOTO_REF) == 1


def test_demo_pack_select_cases() -> None:
    selected = build_demo_pack.select_cases(["obj3d", "photo"])
    assert [c.run_id for c in selected] == [
        "demo-08-obj3d-gable-american",
        "demo-09-photo-reference",
    ]


def test_demo_pack_builds_obj3d(tmp_path: Path) -> None:
    rc = build_demo_pack.main([
        "--stub",
        "--out-dir", str(tmp_path / "runs"),
        "--only", "obj3d",
    ])
    assert rc == 0
    obj_dir = tmp_path / "runs" / "demo-08-obj3d-gable-american"
    assert (obj_dir / "sheet.json").is_file()
    assert (obj_dir / "input_model.obj").is_file()


def test_demo_pack_builds_photo_ref(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(build_demo_pack, "DEFAULT_REF_PHOTO", tmp_path / "missing.jpg")
    # В CI нет весов GPT-10.8M (conftest подставляет стаб шага 4, знающий simple_house.svg).
    simple = Path(__file__).resolve().parents[1] / "fixtures" / "simple_house.svg"
    presets_dir = tmp_path / "presets"
    presets_dir.mkdir()
    (presets_dir / "01_compact_8x7.svg").write_text(simple.read_text(encoding="utf-8"),
                                                    encoding="utf-8")
    monkeypatch.setattr(build_demo_pack, "PRESETS", presets_dir)

    rc = build_demo_pack.main([
        "--stub",
        "--out-dir", str(tmp_path / "runs"),
        "--only", "photo",
    ])
    assert rc == 0
    photo_dir = tmp_path / "runs" / "demo-09-photo-reference"
    assert (photo_dir / "sheet.json").is_file()
    history = json.loads((photo_dir / "versions" / "history.json").read_text(encoding="utf-8"))
    ref_file = history["versions"][-1]["reference_file"]
    assert ref_file == "reference_v002.jpg"
    assert (photo_dir / ref_file).is_file()
    assert (photo_dir / "reference.jpg").is_file()


def test_demo_pack_api_url_dispatches_all_kinds(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(build_demo_pack, "DEFAULT_REF_PHOTO", tmp_path / "missing.jpg")
    calls: list[tuple[str, dict]] = []

    def fake_post(url: str, payload: dict, auth_header: str | None = None) -> dict:
        calls.append((url, payload))
        return {"id": f"run-{len(calls)}"}

    monkeypatch.setattr(build_demo_pack, "_post_json", fake_post)
    rc = build_demo_pack.main([
        "--api-url", "http://127.0.0.1:18015",
        "--only", "classic", "obj3d", "photo",
    ])
    assert rc == 0
    assert [u for u, _ in calls] == [
        "http://127.0.0.1:18015/api/runs",
        "http://127.0.0.1:18015/api/runs/upload",
        "http://127.0.0.1:18015/api/runs",
        "http://127.0.0.1:18015/api/runs/run-3/edit-reference",
    ]
    assert "plan_run" in calls[0][1] and "<svg" in calls[0][1]["svg"]
    assert calls[1][1]["filename"] == "demo_house_gable.obj"
    assert calls[3][1]["photo_b64"] and calls[3][1]["filename"] == "demo_reference.jpg"
