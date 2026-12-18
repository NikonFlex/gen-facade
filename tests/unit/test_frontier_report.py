"""gf#162 — общие годные дома, парные интервалы и слепое сравнение."""

from genfacade import llm
from genfacade.metrics import human_study
from genfacade.schema import Mode, Source
from genfacade.train import tokens
from tools import frontier_layout, frontier_report, frontier_text


def test_common_only(tmp_path, cfg, real, house, monkeypatch):
    pool = llm.Pool([llm.shot(house)])
    monkeypatch.setattr(llm.Pool, "load", lambda _: pool)
    answers = llm.stub_replies(tokens.bare(house), Mode.WITH_OPENINGS, cfg)

    def call(provider, key, prompt):
        condition = llm.condition_of(prompt, cfg.baselines.llm.prompt.condition)
        return "?" if "h1" in key else answers.get(condition, "?")

    layout = tmp_path / "layout"
    data = frontier_layout.run(cfg, layout, ["mock"], call, 0, local=False)
    scores = frontier_layout.score(cfg, layout, data)
    frontier_report.write(tmp_path, {"layout": data, "scores": scores}, cfg)
    summary = (tmp_path / "summary.md").read_text()
    assert "3/4" in summary and "Нет общих" in summary
    root = tmp_path / "study" / Source.MANUAL
    assert not (root / Mode.BLIND).exists()
    study = human_study.load_manifest(root / Mode.WITH_OPENINGS)
    assert study["houses"] == ["h0", "h2", "h3"] and study["pairs"]


def test_report_includes_failures_and_uncertainty(tmp_path, cfg, monkeypatch):
    monkeypatch.setattr(frontier_text, "DATASETS", {"manual": frontier_text.DATASETS["manual"]})
    def forbidden(*args):
        raise AssertionError("Нет внешних поставщиков")

    data = frontier_text.run(cfg, tmp_path / "text", [], forbidden, 1, local=False, multi_turn=True)
    layout = {"n": 1, "valid": 0.0, "valid@1": 0.0, "raw_valid@1": 0.0, "parsed@1": 1.0,
              "empty_houses": 0, "windows_per_wall": None, "delta_valid": -1.0,
              "delta_valid_ci95": [-1.0, -0.5], "delta_valid@1": -1.0,
              "delta_valid@1_ci95": None}
    end = {"mode": Mode.BLIND, "step1": "a", "step4": "b", "n": 2, "successes": 1}
    calls = {"calls": 15, "failed": 7, "pending": 1, "reported_cost": None,
             "p50_seconds": 1.2, "p95_seconds": 2.8}
    report = {"layout": {"manual": {"blind": {"0": {"x": layout}}}}, "text": data,
              "end": {"summary": [end]}, "calls": {"x": calls}}
    frontier_report.write(tmp_path, report, cfg)
    summary = (tmp_path / "summary.md").read_text()
    assert "95 %" in summary and "-0.500" in summary
    assert "1/2" in summary and "проверка стенда" in summary
    assert "15 | 7 | 1" in summary and "Диалоги" in summary
