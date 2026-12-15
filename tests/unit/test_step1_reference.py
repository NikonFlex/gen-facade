"""Юнит-тесты растрового референса фасада, CV-пипетки, VLM-фьюжна и метрик (gf#394)."""

import base64
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from genfacade import color_harmony, config, edit, pipeline
from genfacade.datasets.synthetic import build
from genfacade.metrics import reference
from genfacade.models.reference_palette import extract_reference_palette
from genfacade.models.step1_reference import (
    ENV_REF_VLM,
    Step1ReferencePredictor,
    fuse_reference_response,
    reference_predictor_from_env,
)
from genfacade.models.step1_schema import (
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
)
from genfacade.schema import PaletteRole, RoofKind
from genfacade.viewer.studio import create_studio_app


def _make_house_photo(
    *,
    roof: tuple[int, int, int] = (46, 52, 60),
    wall: tuple[int, int, int] = (178, 92, 68),
    trim: tuple[int, int, int] = (242, 238, 230),
    plinth: tuple[int, int, int] = (115, 112, 108),
) -> bytes:
    img = Image.new("RGB", (200, 150), (140, 195, 245))  # небо
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 15, 184, 52], fill=roof)
    draw.rectangle([16, 50, 184, 114], fill=wall)
    # Контрастные белые рамы окон на стене
    for x0 in (40, 90, 140):
        draw.rectangle([x0, 62, x0 + 22, 98], fill=trim)
    draw.rectangle([16, 112, 184, 138], fill=plinth)
    draw.rectangle([0, 138, 200, 150], fill=(70, 145, 65))  # трава
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_extract_reference_palette_zones_and_vivid() -> None:
    photo = _make_house_photo()
    pal = extract_reference_palette(photo)
    assert PaletteRole.MAIN in pal.colors
    assert PaletteRole.ROOF in pal.colors
    assert PaletteRole.PLINTH in pal.colors
    assert PaletteRole.TRIM in pal.colors
    assert color_harmony.delta_e00(
        color_harmony.hex_to_lab(pal.colors[PaletteRole.MAIN]),
        color_harmony.hex_to_lab("#b25c44"),
    ) < 12.0
    assert color_harmony.delta_e00(
        color_harmony.hex_to_lab(pal.colors[PaletteRole.ROOF]),
        color_harmony.hex_to_lab("#2e343c"),
    ) < 12.0
    assert pal.vivid is False

    neon_photo = _make_house_photo(wall=(57, 255, 20), trim=(25, 28, 32))
    neon_pal = extract_reference_palette(neon_photo)
    assert neon_pal.vivid is True


def test_reference_predictor_fallback_vlm_fusion_and_env(monkeypatch) -> None:
    cfg = config.load()
    photo = _make_house_photo()

    # CPU fallback без VLM + текстовое уточнение
    cpu_pred = Step1ReferencePredictor(None)
    assert cpu_pred.is_vlm_ready() is False
    resp, pal = cpu_pred.predict(photo, prompt="с плоской крышей", cfg=cfg)
    assert resp.patch.roof_kind is RoofKind.FLAT
    assert PaletteRole.MAIN in resp.patch.materials
    assert resp.patch.materials[PaletteRole.MAIN].color == pal.colors[PaletteRole.MAIN]

    # Мок VLM: семантика от VLM + точные цвета из CV-пипетки + текстовая правка
    vlm_pred = Step1ReferencePredictor("mock/vlm", max_retries=1)
    calls = {"n": 0}

    def _fake_gen(_image, _prompt=""):
        calls["n"] += 1
        if calls["n"] == 1:
            return "not valid json"
        return Step1Response(
            patch=Step1Patch(
                style="classic",
                floors=2,
                roof_kind=RoofKind.GABLE,
                shutters=True,
                materials={PaletteRole.MAIN: MaterialPatch(kind="brick", color="#111111")},
            ),
            reply="Классический кирпичный дом.",
        ).model_dump_json()

    monkeypatch.setattr(vlm_pred, "generate_raw", _fake_gen)
    vlm_resp, _ = vlm_pred.predict(photo, prompt="убери ставни", cfg=cfg)
    assert calls["n"] == 2
    assert vlm_resp.patch.style == "classic"
    assert vlm_resp.patch.floors == 2
    assert vlm_resp.patch.shutters is False  # текстовая правка перебила фото
    assert vlm_resp.patch.materials[PaletteRole.MAIN].kind == "brick"
    assert vlm_resp.patch.materials[PaletteRole.MAIN].color == pal.colors[PaletteRole.MAIN]

    # Фьюжн на ярком фото выставляет vivid_palette=True
    neon_pal = extract_reference_palette(_make_house_photo(wall=(57, 255, 20)))
    fused_neon = fuse_reference_response(
        Step1Response(patch=Step1Patch(style="modern"), reply="Ок."), neon_pal
    )
    assert fused_neon.patch.vivid_palette is True

    monkeypatch.setenv(ENV_REF_VLM, "Qwen/Qwen2.5-VL-3B-Instruct")
    p1 = reference_predictor_from_env()
    p2 = reference_predictor_from_env()
    assert p1 is p2 and p1.model_name == "Qwen/Qwen2.5-VL-3B-Instruct"
    monkeypatch.delenv(ENV_REF_VLM, raising=False)
    assert reference_predictor_from_env().model_name is None


def test_reference_metrics_and_cli(tmp_path: Path) -> None:
    cfg = config.load()
    sheet = build.sample(0, cfg).sheet
    photo_bytes = _make_house_photo()
    photo_path = tmp_path / "house_01" / "facade0.jpg"
    photo_path.parent.mkdir(parents=True)
    photo_path.write_bytes(photo_bytes)

    pal = extract_reference_palette(photo_path)
    resp = Step1Response(
        patch=Step1Patch(
            materials={r: MaterialPatch(color=c) for r, c in pal.colors.items()},
            vivid_palette=True,
        ),
        reply="ok",
    )
    applied = edit.apply_edit(sheet, resp, cfg)
    sim_match = reference.palette_similarity(pal.colors, applied.sheet)
    sim_bad = reference.palette_similarity({PaletteRole.MAIN: "#00ff00"}, sheet)
    assert sim_match > 0.85
    assert sim_match > sim_bad

    patch = Step1Patch(
        style="chalet",
        floors=2,
        roof_kind=RoofKind.GABLE,
        shutters=True,
        porch_roof=PorchPatch(enabled=True),
        materials={PaletteRole.MAIN: MaterialPatch(kind="wood")},
    )
    acc = reference.field_accuracy(
        patch,
        {
            "style": "chalet",
            "floors": 2,
            "roof_kind": "gable",
            "shutters": True,
            "porch_roof": True,
            "materials.main.kind": "wood",
            "casing": True,  # промах
        },
    )
    assert acc == pytest.approx(6 / 7, abs=1e-3)

    # VisualSimilarityScorer + retrieval_top_k с мок-эмбеддером
    vecs = {
        "a": [1.0, 0.0, 0.0],
        "b": [0.0, 1.0, 0.0],
        "c": [0.0, 0.0, 1.0],
    }
    scorer = reference.VisualSimilarityScorer(embed_fn=lambda p: vecs[p.stem])
    paths = [Path("a.png"), Path("b.png"), Path("c.png")]
    mat = scorer.similarity_matrix(paths, paths)
    assert scorer.score_pair(Path("a.png"), Path("a.png")) == 1.0
    assert reference.retrieval_top_k(mat, k=1) == 1.0

    # CLI прогон на синтетическом фото
    out_dir = tmp_path / "ref_out"
    rc = reference.main(["--photos", str(photo_path), "--out", str(out_dir)])
    assert rc == 0
    summary = (out_dir / "reference_summary.md").read_text(encoding="utf-8")
    assert "house_01/facade0.jpg" in summary
    assert (out_dir / "reference_details.json").is_file()


def test_studio_edit_reference_endpoint(tmp_path: Path, monkeypatch) -> None:
    cfg = config.load()
    monkeypatch.delenv(ENV_REF_VLM, raising=False)
    runs_dir = tmp_path / "runs"
    run_id = "20261213-190000-ref001"
    run_dir = runs_dir / run_id
    run_dir.mkdir(parents=True)
    sheet = build.sample(0, cfg).sheet
    (run_dir / pipeline.META).write_text(
        f'{{"date": "2026-12-13", "sheet_json": "{pipeline.SHEET_JSON}", "steps": []}}',
        encoding="utf-8",
    )
    (run_dir / pipeline.SHEET_JSON).write_text(sheet.model_dump_json(), encoding="utf-8")
    viewer_cfg = cfg.viewer.model_copy(
        update={"paths": cfg.viewer.paths.model_copy(update={"runs_dir": runs_dir})}
    )
    client = TestClient(create_studio_app(cfg.model_copy(update={"viewer": viewer_cfg})))
    photo_b64 = base64.b64encode(_make_house_photo()).decode("ascii")
    res = client.post(
        f"/api/runs/{run_id}/edit-reference",
        json={"photo_b64": f"data:image/png;base64,{photo_b64}", "filename": "ref.png",
              "prompt": "с плоской крышей"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["changed"] is True
    assert body["version"] == 2
    assert body["palette_similarity"] > 0.7
    assert "📷 ref.png" in body["versions"][-1]["prompt"]
    ref_file = body["versions"][-1].get("reference_file")
    assert ref_file == "reference_v002.png"

    # История версий возвращает reference_file, а файл отдаётся по /files/
    versions = client.get(f"/api/runs/{run_id}/versions").json()
    assert versions["versions"][-1]["reference_file"] == ref_file
    fetched = client.get(f"/files/{run_id}/{ref_file}")
    assert fetched.status_code == 200
    assert fetched.content.startswith(b"\x89PNG")

    # Повторное фото сохраняется под другим именем версии, не затирая прошлое
    res2 = client.post(
        f"/api/runs/{run_id}/edit-reference",
        json={"photo_b64": f"data:image/png;base64,{photo_b64}", "filename": "ref2.png",
              "prompt": "с двускатной крышей"},
    )
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["versions"][-1]["reference_file"] == "reference_v003.png"
    assert (run_dir / "reference_v002.png").is_file()
    assert (run_dir / "reference_v003.png").is_file()


def test_parse_vlm_reference_json_tolerant() -> None:
    from genfacade.models.step1_reference import parse_vlm_reference_json
    from genfacade.schema import PaletteRole, RoofKind

    messy = (
        '```json\n'
        '{"style": "chalet", "floors": 2, "roof": "gabled", "extra_noise": 123,\n'
        ' "materials": {"roof": {"kind": "shingle", "color": "#443322"}, "main": "#eeddcc"},\n'
        ' "porch_roof": true, "reply": "Шале с двускатной крышей"}\n'
        '```'
    )
    parsed = parse_vlm_reference_json(messy)
    assert parsed is not None
    assert parsed.patch.style == "chalet"
    assert parsed.patch.floors == 2
    assert parsed.patch.roof_kind == RoofKind.GABLE
    assert parsed.patch.materials[PaletteRole.ROOF].kind == "tile_roof"
    assert parsed.patch.materials[PaletteRole.MAIN].color == "#eeddcc"
    assert parsed.patch.porch_roof is not None and parsed.patch.porch_roof.enabled is True

