"""Тесты визуальных метрик соответствия промпту (gf#400), референсу (gf#394) и рендера."""

from __future__ import annotations

import math
import sys
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from genfacade import edit
from genfacade.metrics import prompt_visual, reference
from genfacade.metrics.prompt_visual import (
    PromptVisualRow,
    format_prompt_visual_table,
    spearman_corr,
)
from genfacade.models import step1_reference
from genfacade.render import preview


class _FakeVec:
    def __init__(self, values: list[float]) -> None:
        self._v = values

    def norm(self, dim: int = -1, keepdim: bool = True) -> _FakeVec:
        n = math.sqrt(sum(x * x for x in self._v)) or 1.0
        return _FakeVec([n] * len(self._v))

    def __truediv__(self, other: _FakeVec) -> _FakeVec:
        return _FakeVec([a / b for a, b in zip(self._v, other._v, strict=True)])

    def __mul__(self, other: _FakeVec) -> _FakeVec:
        return _FakeVec([a * b for a, b in zip(self._v, other._v, strict=True)])

    def sum(self) -> _FakeVec:
        return _FakeVec([sum(self._v)])

    def float(self) -> _FakeVec:
        return self

    def to(self, _device: Any) -> _FakeVec:
        return self

    def item(self) -> float:
        return self._v[0]

    def __getitem__(self, idx: Any) -> _FakeVec:
        return _FakeVec([self._v[idx]])


class _FakeInputs(dict[str, Any]):
    def to(self, _device: Any) -> _FakeInputs:
        return self


class _FakeClipModel:
    config = SimpleNamespace(text_config=SimpleNamespace(max_position_embeddings=64))

    def to(self, _device: Any) -> _FakeClipModel:
        return self

    def eval(self) -> None:
        pass

    def __call__(self, **_kw: Any) -> Any:
        return SimpleNamespace(image_embeds=_FakeVec([1.0, 0.0]), text_embeds=_FakeVec([-1.0, 0.0]))


class _FakeLogits:
    def __getitem__(self, _idx: Any) -> _FakeVec:
        return _FakeVec([0.0, 2.0, 0.0, 0.0])


class _FakeVlmModel:
    def eval(self) -> None:
        pass

    def parameters(self) -> Any:
        yield SimpleNamespace(device="cpu")

    def __call__(self, **_kw: Any) -> Any:
        return SimpleNamespace(logits=_FakeLogits())


class _FakeVlmProc:
    tokenizer = SimpleNamespace(
        encode=lambda text, add_special_tokens=False: [1 if text == "Yes" else 2]
    )

    def apply_chat_template(self, _msgs: Any, **_kw: Any) -> str:
        return "prompt"

    def __call__(self, **_kw: Any) -> _FakeInputs:
        return _FakeInputs(input_ids=_FakeVec([1.0, 2.0]))


def _fake_torch_module() -> ModuleType:
    mod = ModuleType("torch")
    mod.bfloat16 = "bf16"  # type: ignore[attr-defined]
    mod.cuda = SimpleNamespace(is_available=lambda: False, empty_cache=lambda: None)  # type: ignore[attr-defined]
    mod.no_grad = nullcontext  # type: ignore[attr-defined]
    mod.stack = lambda items: _FakeVec([x.item() for x in items])  # type: ignore[attr-defined]

    def _softmax(vec: _FakeVec, dim: int = 0) -> _FakeVec:
        exps = [math.exp(x) for x in vec._v]
        tot = sum(exps)
        return _FakeVec([e / tot for e in exps])

    mod.softmax = _softmax  # type: ignore[attr-defined]
    return mod


def test_spearman_corr_monotonic_and_ties() -> None:
    assert spearman_corr([1.0, 2.0, 3.0, 4.0], [10.0, 20.0, 30.0, 40.0]) == 1.0
    assert spearman_corr([1.0, 2.0, 3.0, 4.0], [40.0, 30.0, 20.0, 10.0]) == -1.0
    assert spearman_corr([1.0, 1.0, 2.0, 3.0], [1.0, 1.0, 2.0, 3.0]) == 1.0
    assert spearman_corr([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) is None
    assert spearman_corr([1.0, 2.0], [1.0, 2.0]) is None


def test_format_prompt_visual_table() -> None:
    rows = [
        PromptVisualRow("stub", 30, 0.45, 0.24, 0.52),
        PromptVisualRow("qlora", 30, 0.78, 0.29, 0.81),
    ]
    md = format_prompt_visual_table(rows, 0.642, 0.415)
    assert "| stub | 30 | 0.450 | 0.240 | 0.520 |" in md
    assert "| qlora | 30 | 0.780 | 0.290 | 0.810 |" in md
    assert "vs VQAScore = 0.642" in md
    assert "vs CLIP-T = 0.415" in md


def test_preview_to_png_rsvg_and_cairosvg_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svg = tmp_path / "a.svg"
    png = tmp_path / "a.png"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")

    ran: list[list[str]] = []
    monkeypatch.setattr(preview.shutil, "which", lambda _cmd: "/usr/bin/rsvg-convert")
    monkeypatch.setattr(preview.subprocess, "run", lambda cmd, check=True: ran.append(cmd))
    assert preview.to_png(svg, png, 320) is True
    assert ran and ran[0][0] == "/usr/bin/rsvg-convert"

    monkeypatch.setattr(preview.shutil, "which", lambda _cmd: None)
    called: dict[str, Any] = {}
    fake_cairo = SimpleNamespace(
        svg2png=lambda **kw: (called.update(kw), Path(kw["write_to"]).write_bytes(b"png"))
    )
    monkeypatch.setattr(preview.importlib, "import_module", lambda _name: fake_cairo)
    assert preview.to_png(svg, png, 320) is True
    assert called["output_width"] == 320
    assert png.exists()

    def _raise(_name: str) -> Any:
        raise ImportError("no cairosvg")

    monkeypatch.setattr(preview.importlib, "import_module", _raise)
    assert preview.to_png(svg, tmp_path / "b.png", 320) is False


@pytest.mark.slow
def test_score_clip_and_vqa_pairs_with_fake_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    img = tmp_path / "facade.png"
    Image.new("RGB", (8, 8), (180, 170, 160)).save(img)

    fake_tf = ModuleType("transformers")
    fake_tf.AutoModel = SimpleNamespace(from_pretrained=lambda _m: _FakeClipModel())  # type: ignore[attr-defined]
    fake_tf.AutoProcessor = SimpleNamespace(from_pretrained=lambda _m: _FakeVlmProc())  # type: ignore[attr-defined]
    fake_tf.AutoModelForImageTextToText = SimpleNamespace(  # type: ignore[attr-defined]
        from_pretrained=lambda _m, **_kw: _FakeVlmModel()
    )
    fake_tf.BitsAndBytesConfig = lambda **_kw: SimpleNamespace(**_kw)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "torch", _fake_torch_module())
    monkeypatch.setitem(sys.modules, "transformers", fake_tf)

    clip_scores = prompt_visual._score_clip_text_pairs([(img, "дом с двускатной крышей")])
    assert clip_scores == [-1.0]

    vqa_scores = prompt_visual._score_vqa_yes_no_pairs([(img, "дом с двускатной крышей")])
    assert len(vqa_scores) == 1
    assert 0.85 < vqa_scores[0] < 0.90

    proc, mdl = step1_reference.load_vlm_4bit("fake-vlm")
    assert proc is not None and mdl is not None


@pytest.mark.slow
def test_prompt_visual_main_and_run_eval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _FakePredictor:
        def __init__(self, adapter_dir: Path | None, base_model: str) -> None:
            self.adapter_dir = adapter_dir
            self.base_model = base_model
            self.invalid_json = False

        def unload(self):
            pass

        def predict(self, text: str, state: Any, cfg: Any) -> Any:
            assert self.allow_base_only == (self.adapter_dir is None)
            assert not self.fallback_to_stub
            return edit.stub_edit(text, state, cfg)

    def _fake_to_png(_svg: Path, png: Path, _width: int) -> bool:
        Image.new("RGB", (8, 8), (120, 130, 140)).save(png)
        return True

    monkeypatch.setitem(sys.modules, "torch", _fake_torch_module())
    monkeypatch.setattr(prompt_visual, "Step1Predictor", _FakePredictor)
    monkeypatch.setattr(prompt_visual, "to_png", _fake_to_png)
    def score(pairs, model_name):
        assert model_name == "google/siglip2-base-patch16-224"
        return [0.25] * len(pairs)

    monkeypatch.setattr(prompt_visual, "_score_clip_text_pairs", score)
    monkeypatch.setattr(
        prompt_visual,
        "_score_vqa_yes_no_pairs",
        lambda pairs: [0.5 + 0.01 * i for i in range(len(pairs))],
    )

    out_dir = tmp_path / "vis_out"
    rc = prompt_visual.main(
        ["--adapter", str(tmp_path / "adapter"), "--out", str(out_dir), "--n", "1"]
    )
    assert rc == 0
    summary = (out_dir / "prompt_visual_summary.md").read_text(encoding="utf-8")
    assert "| stub | 1 |" in summary
    assert "| qlora | 1 |" in summary
    assert (out_dir / "prompt_visual_details.json").exists()


@pytest.mark.slow
def test_reference_visual_cli_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    photos_dir = tmp_path / "photos"
    photos: list[Path] = []
    for idx, color in enumerate([(180, 120, 90), (90, 140, 180)]):
        sub = photos_dir / f"house_{idx}"
        sub.mkdir(parents=True)
        p = sub / "photo.jpg"
        Image.new("RGB", (16, 16), color).save(p)
        photos.append(p)

    class _FakeScorer:
        def __init__(self, _model_name: str) -> None:
            pass

        def score_pair(self, _a: Path, _b: Path) -> float:
            return 0.75

        def similarity_matrix(self, a: list[Path], b: list[Path]) -> list[list[float]]:
            return [[0.9 if i == j else 0.5 for j in range(len(b))] for i in range(len(a))]

    def _fake_to_png(_svg: Path, png: Path, _width: int) -> bool:
        Image.new("RGB", (8, 8), (150, 150, 150)).save(png)
        return True

    monkeypatch.setattr(reference, "VisualSimilarityScorer", _FakeScorer)
    monkeypatch.setattr(preview, "to_png", _fake_to_png)
    out_dir = tmp_path / "ref_out"
    rc = reference._run_cli(photos, out_dir, vlm_model=None, visual=True)
    assert rc == 0
    md = (out_dir / "reference_summary.md").read_text(encoding="utf-8")
    assert "CLIP-I до=0.750 → после=0.900" in md
    assert "Top-1=1.00" in md
