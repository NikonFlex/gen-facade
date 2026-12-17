"""Тесты слепого пакета и расчёта межразметочного согласия IAA (`tools/iaa_pack.py`, gf#732)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from genfacade import config
from genfacade.datasets import manual
from genfacade.schema import RoofKind
from tools import iaa_pack


def _synthetic_toml(
    house_id: str,
    *,
    roof_kind: RoofKind = RoofKind.GABLE,
    floor_heights: tuple[float, ...] = (3.0,),
    win_box: tuple[float, float, float, float] = (150.0, 200.0, 270.0, 340.0),
    extra_window: bool = False,
) -> str:
    """Собрать минимально валидный TOML разметки для синтетической пары IAA."""
    floors = ", ".join(str(h) for h in floor_heights)
    x0, y0, x1, y1 = win_box
    elems = [
        f'  {{ cls = "window", box = [{x0}, {y0}, {x1}, {y1}] }},',
        '  { cls = "door", box = [450.0, 200.0, 550.0, 400.0] },',
    ]
    if extra_window:
        elems.append('  { cls = "window", box = [650.0, 200.0, 770.0, 340.0] },')
    block = "\n".join(elems)
    return "\n".join([
        f'id = "{house_id}"',
        f'pdf = "{house_id}.pdf"',
        'roof = "двускатная"',
        f'roof_kind = "{roof_kind.value}"',
        "pitch_deg = 30.0",
        "overhang_m = 0.4",
        'unit = "m"',
        "pt_per_unit = 100.0",
        'material = "plaster"',
        "plinth = 0.5",
        f"floor_heights = [{floors}]",
        "",
        "[[sides]]",
        'view = "SOUTH"',
        "page = 1",
        "wall = [100.0, 900.0]",
        "floor = 400.0",
        "elements = [",
        block,
        "]",
        "",
        "[[sides]]",
        'view = "WEST"',
        "page = 1",
        "wall = [100.0, 700.0]",
        "floor = 400.0",
        "elements = []",
        "",
        "[[sides]]",
        'view = "NORTH"',
        "page = 1",
        "wall = [100.0, 900.0]",
        "floor = 400.0",
        "elements = []",
        "",
        "[[sides]]",
        'view = "EAST"',
        "page = 1",
        "wall = [100.0, 700.0]",
        "floor = 400.0",
        "elements = []",
    ])


def test_cohen_kappa_known_cases() -> None:
    """Точные значения каппы Коэна: идеальное, случайное, частичное и вырожденное согласие."""
    assert iaa_pack.cohen_kappa([1, 2, 1, 2], [1, 2, 1, 2]) == pytest.approx(1.0)
    assert iaa_pack.cohen_kappa([1, 1, 2, 2], [1, 2, 1, 2]) == pytest.approx(0.0)
    # 3 из 4 совпадений, p_o=0.75, p_e=(0.5*0.75 + 0.5*0.25)=0.5 -> kappa=0.5
    assert iaa_pack.cohen_kappa(["a", "a", "b", "b"], ["a", "a", "a", "b"]) == pytest.approx(0.5)
    # Вырожденный случай одного класса у обоих разметчиков: p_e=1, p_o=1 -> 1.0
    assert iaa_pack.cohen_kappa(["gable", "gable"], ["gable", "gable"]) == pytest.approx(1.0)


def test_stratified_selection_covers_all_test_sources() -> None:
    """Стратифицированный отбор из manual/test детерминирован и покрывает все 3 источника."""
    cfg = config.load()
    selected = iaa_pack.select_houses(cfg.data.manual.paths.markup_dir, cfg.data.manual, count=18)
    assert len(selected) == 18
    assert selected == iaa_pack.select_houses(
        cfg.data.manual.paths.markup_dir, cfg.data.manual, count=18
    )
    by_source = {item.source for item in selected}
    assert by_source == {"stroim", "freefarmhouse", "solar-decathlon"}
    counts = {src: sum(1 for item in selected if item.source == src) for src in by_source}
    assert counts["stroim"] >= 4
    assert counts["freefarmhouse"] >= 6
    assert counts["solar-decathlon"] >= 5


def test_export_blind_pack_has_no_reference_leaks(tmp_path: Path) -> None:
    """Слепой пакет копирует PDF (если есть), не кладёт эталонные TOML и комментарии Sonnet."""
    ref_dir = tmp_path / "markup"
    pdf_root = tmp_path / "pdfs"
    (ref_dir / "stroim").mkdir(parents=True)
    (pdf_root / "stroim").mkdir(parents=True)
    sonnet_comment = "# ЧЕРНОВОЙ КОММЕНТАРИЙ SONNET 99999\n"
    (ref_dir / "stroim" / "st-demo.toml").write_text(
        sonnet_comment + _synthetic_toml("st-demo", floor_heights=(2.8, 2.7)),
        encoding="utf-8",
    )
    (pdf_root / "stroim" / "st-demo.pdf").write_bytes(b"%PDF-1.4\n%fake\n")

    item = iaa_pack.SelectedHouse(
        house_id="st-demo",
        source="stroim",
        toml_path=ref_dir / "stroim" / "st-demo.toml",
        pdf_rel="st-demo.pdf",
        unit="m",
        floors=2,
        roof_kind=RoofKind.GABLE,
    )
    out_dir = tmp_path / "pack"
    manifest = iaa_pack.export_pack([item], out_dir, pdf_dirs={"stroim": pdf_root / "stroim"})

    assert manifest["count"] == 1
    assert (out_dir / "drawings" / "IAA-01_st-demo.pdf").is_file()
    template_text = (out_dir / "templates" / "st-demo.toml").read_text(encoding="utf-8")
    assert "ЧЕРНОВОЙ" not in template_text
    assert "2.8" not in template_text
    assert 'roof_kind = ""' in template_text
    assert 'roof_kind = "gable"' not in template_text
    assert "elements = []" in template_text
    assert (out_dir / "README.md").is_file()
    saved = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert "floors" not in saved["houses"][0]
    assert "roof_kind" not in saved["houses"][0]


def test_score_pair_synthetic_identical_and_shifted(tmp_path: Path) -> None:
    """На синтетической паре точно считаются IoU/F1 проёмов и каппа Коэна."""
    ref_dir = tmp_path / "ref"
    ann_dir = tmp_path / "ann"
    ref_dir.mkdir()
    ann_dir.mkdir()

    # Дом 1: полное совпадение (2 проёма, 1 этаж, gable)
    (ref_dir / "h1.toml").write_text(_synthetic_toml("h1"), encoding="utf-8")
    (ann_dir / "h1.toml").write_text(_synthetic_toml("h1"), encoding="utf-8")

    # Дом 2: окно сдвинуто на 20 pt по x (ширина 120, высота 140 -> IoU = 100/140 = 5/7),
    # плюс лишнее окно у второго разметчика, и расхождение по крыше (hip vs gable)
    (ref_dir / "h2.toml").write_text(
        _synthetic_toml("h2", roof_kind=RoofKind.GABLE, floor_heights=(3.0, 3.0)),
        encoding="utf-8",
    )
    (ann_dir / "h2.toml").write_text(
        _synthetic_toml(
            "h2",
            roof_kind=RoofKind.HIP,
            floor_heights=(3.0, 3.0),
            win_box=(170.0, 200.0, 290.0, 340.0),
            extra_window=True,
        ),
        encoding="utf-8",
    )

    report = iaa_pack.score_directories(ref_dir, ann_dir, iou_min=0.5)
    assert report.houses_compared == 2
    # Всего ref проёмов: 2 + 2 = 4; ann проёмов: 2 + 3 = 5; совпало: 4 (2 в h1 + 2 в h2)
    assert report.openings_ref == 4
    assert report.openings_ann == 5
    assert report.openings_matched == 4
    assert report.precision == pytest.approx(4 / 5)
    assert report.recall == pytest.approx(1.0)
    assert report.f1 == pytest.approx(2 * (4 / 5) * 1.0 / (4 / 5 + 1.0))
    expected_mean_iou = (1.0 + 1.0 + (100.0 / 140.0) + 1.0) / 4.0
    assert report.mean_iou == pytest.approx(expected_mean_iou, abs=1e-3)
    assert report.floors_kappa == pytest.approx(1.0)
    assert report.roof_kind_agreement == pytest.approx(0.5)
    assert manual.read(ref_dir / "h1.toml").id == "h1"
