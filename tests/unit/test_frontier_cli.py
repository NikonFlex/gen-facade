"""Полная репетиция CLI и повторный подсчёт без весов, авторизации и сети."""

import json
from contextlib import nullcontext

from genfacade import baselines, config, llm, pipeline
from genfacade.metrics import visual
from genfacade.train import tokens
from tools import frontier, frontier_calls, frontier_text


class _Qwen(frontier_text.step1_lora.Step1Predictor):
    def __init__(self, path):
        super().__init__(adapter_dir=path)

    def _ensure_loaded(self):
        return self, None

    def disable_adapter(self):
        return nullcontext()

    def _generate_raw(self, messages, attempt):
        return '{"patch":{"floors":1,"style":"modern"}}'


class _Layout:
    def __init__(self, cfg):
        self.path = cfg.models.layout.checkpoint
        self.words = tokens.vocabulary(cfg)

    def prompt(self, sheet, mode, cfg):
        return mode

    def answers(self, mode, sheet, seed, cfg, n):
        return [tokens.Answer([], baselines.genplan(sheet, cfg))]


def test_rehearsal(cfg, tmp_path, monkeypatch, real, house):
    def invoke(provider, model, prompt):
        return {"text": "?" if "<house>" in prompt else _Qwen(tmp_path)._generate_raw([], 0)}

    monkeypatch.setattr(frontier_calls, "invoke", invoke)
    monkeypatch.setattr(config, "load", lambda: cfg)
    monkeypatch.setattr(frontier, "_channels", lambda _: None)
    monkeypatch.setattr(frontier, "_weights", lambda _: None)
    monkeypatch.setattr(frontier, "_identity", lambda args, *_: {"steps": args.steps})
    monkeypatch.setattr(frontier_text, "DATASETS", {"manual": frontier_text.DATASETS["manual"]})
    monkeypatch.setattr(frontier_text.step1_lora, "predictor_from_env", lambda: _Qwen(tmp_path))
    monkeypatch.setattr(pipeline, "trained_model", lambda _: _Layout(cfg))
    monkeypatch.setattr(pipeline, "to_png", lambda *_: False)
    monkeypatch.setattr(visual, "available", lambda: False)
    monkeypatch.setattr(llm.Pool, "load", lambda _: llm.Pool([llm.shot(house)]))
    run = ["run", "--out", str(tmp_path / "run"), "--limit", "1", "--manual-only",
           "--providers", "deepseek", "--max-calls", "40"]
    assert frontier.main(run) == 0
    out = tmp_path / "run"
    report = json.loads((out / "report.json").read_text())
    assert len(report["end"]["rows"]) == 8
    assert 0 < report["calls"]["deepseek"]["calls"] <= 40
    assert report["layout"]["manual"]["blind"]["0"]["deepseek"]["valid"] == 0
    assert report["text"]["manual"]["deepseek"]["n"] == 1
    monkeypatch.setattr(frontier_calls, "invoke", lambda *_: 1 / 0)
    assert frontier.main(["score", "--out", str(out)]) == 0
    assert (out / "summary.md").is_file()


def test_qwen_offline_package(tmp_path, monkeypatch):
    import pytest

    for name in ("adapter_config.json", "adapter_model.safetensors"):
        (tmp_path / name).write_bytes(b"fixture")
    monkeypatch.setattr(frontier_text, "DATASETS", {"manual": frontier_text.DATASETS["manual"]})
    monkeypatch.setattr(frontier_text.step1_lora, "predictor_from_env", lambda: _Qwen(tmp_path))
    monkeypatch.setattr(frontier_calls, "invoke", pytest.fail)
    folder = tmp_path / "offline"
    assert frontier.main(["qwen", "--limit", "1", "--out", str(folder)]) == 0
    args = frontier.options(["run", "--limit", "1", "--qwen-pack", str(folder)])
    monkeypatch.setattr(frontier_text.step1_lora, "predictor_from_env", pytest.fail)
    pack = frontier.load_pack(args)
    assert pack["text"]["manual"]["local"]["n"] == 1
    assert pack["end"]["simple"]["patch"]["floors"] == 1
    args.limit = 2
    with pytest.raises(frontier_calls.Stop):
        frontier.load_pack(args)


def test_resplan_assignments(cfg):
    from pathlib import Path

    from genfacade.metrics import prompt
    from tools import frontier_end

    ids = set()
    for split, count in (("val", 8), ("test", 81)):
        manifest = Path(f"tests/fixtures/frontier_resplan_{split}.json")
        cases = frontier_end._cases(manifest, 0)
        assert len(cases) == count
        for case in cases:
            assert case.id not in ids and case.id == case.svg.stem
            ids.add(case.id)
            claims = prompt.parse_claims(case.text, cfg.models.spec)
            assert len(claims) == 3
            assert all(c.kind != prompt.ClaimKind.UNVERIFIABLE for c in claims)
