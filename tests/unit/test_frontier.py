"""Ограничение расходов, неизменность входов и независимый повтор без сети."""

import json

import pytest

from tools import frontier_calls


def test_resume(tmp_path, monkeypatch):
    calls = []

    def fake(*args):
        calls.append(args)
        return {"text": "ok", "usage": {}}

    monkeypatch.setattr(frontier_calls, "invoke", fake)
    for _ in range(2):
        with frontier_calls.Journal(tmp_path, {"deepseek": "test"}, 1) as journal:
            assert journal("deepseek", "1", "same") == "ok"
            with pytest.raises(frontier_calls.Stop):
                journal("deepseek", "1", "changed")
            with pytest.raises(frontier_calls.Stop):
                journal("deepseek", "2", "same")
    assert len(calls) == 1


def test_refusal(tmp_path, monkeypatch):
    def broken(*args):
        raise RuntimeError("timeout")

    monkeypatch.setattr(frontier_calls, "invoke", broken)
    with frontier_calls.Journal(tmp_path, {"glm": "test"}, 1) as journal:
        for _ in range(2):
            with pytest.raises(RuntimeError, match="timeout"):
                journal("glm", "1", "same")
        assert journal.stats()["glm"]["failed"] == 1


def test_no_tools():
    events = [{"type": "text", "part": {"text": "abc"}},
              {"type": "step_finish", "part": {"tokens": {"input": 42}, "cost": 0.1}}]
    assert frontier_calls.extract("glm", "\n".join(map(json.dumps, events)))["text"] == "abc"
    events.append({"type": "tool_use"})
    with pytest.raises(RuntimeError):
        frontier_calls.extract("glm", "\n".join(map(json.dumps, events)))


def test_codex():
    event = {"type": "item.completed", "item": {"type": "agent_message", "text": "abc"}}
    assert frontier_calls.extract("codex", json.dumps(event))["text"] == "abc"


def test_smoke_bad_answer():
    from tools import frontier
    assert not frontier.probe_json("glm", lambda *_: '{"floors": 3}')


def test_wrong_weights():
    from tools import frontier
    with pytest.raises(frontier_calls.Stop):
        frontier.check_words(["a"], ["b"])


def test_unresolved_call_never_rebilled(tmp_path, monkeypatch):
    def interrupted(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(frontier_calls, "invoke", interrupted)
    with frontier_calls.Journal(tmp_path, {"glm": "test"}, 1) as journal:
        with pytest.raises(KeyboardInterrupt):
            journal("glm", "1", "same")
        with pytest.raises(frontier_calls.Stop):
            journal("glm", "1", "same")
        journal.abandon_pending()
        with pytest.raises(RuntimeError, match="прерван"):
            journal("glm", "1", "same")


def test_budget_and_identity(tmp_path, cfg, monkeypatch):
    from tools import frontier
    args = frontier.options(["run", "--providers", "deepseek", "--out", str(tmp_path)])
    with pytest.raises(frontier_calls.Stop):
        frontier._run(args, cfg, {"deepseek": "model"}, 1)
    frontier._bind(tmp_path, {"a": 1})
    frontier._bind(tmp_path, {"a": 1})
    with pytest.raises(frontier_calls.Stop):
        frontier._bind(tmp_path, {"a": 2})


def test_stage_cache(tmp_path, cfg, monkeypatch):
    from tools import frontier
    args = frontier.options(["run", "--steps", "text", "--out", str(tmp_path)])
    monkeypatch.setattr(frontier, "_stage", lambda *_: {"a": 1})
    first = frontier._series(args, cfg, pytest.fail)
    monkeypatch.setattr(frontier, "_stage", pytest.fail)
    assert frontier._series(args, cfg, pytest.fail) == first


def test_cli_isolation(tmp_path, monkeypatch):
    import sys

    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("PWD", "/repo")
    args = [sys.executable, "-c", "import os; print(os.environ['PWD'], "
            "'OPENAI_API_KEY' in os.environ)"]
    assert frontier_calls._execute(args, "", str(tmp_path)).strip() == f"{tmp_path} False"


def test_transport_breaker(tmp_path, monkeypatch):
    def broken(*args):
        raise RuntimeError("timeout")

    monkeypatch.setattr(frontier_calls, "invoke", broken)
    with frontier_calls.Journal(tmp_path, {"glm": "test"}, 10) as journal:
        for i in range(2):
            with pytest.raises(RuntimeError):
                journal("glm", str(i), "test")
        with pytest.raises(frontier_calls.Stop):
            journal("glm", "2", "test")
        assert journal.stats()["glm"]["calls"] == 2


def test_usage_breakdown():
    stats = frontier_calls._stats([{"seconds": 2, "state": "ok",
                                    "result": json.dumps({"usage": {"input": 9, "output": 3,
                                                                  "reasoning": 1}})}])
    assert stats["usage"]["input"] == 9
    assert stats["usage"]["reasoning"] == 1


def test_gemini_bb(monkeypatch):
    commands = []

    def fake(args, **kwargs):
        commands.append(args)
        if "spawn" in args:
            assert kwargs["input"] == "test"
            result = {"id": "thr_probe"}
        elif "log" in args:
            result = [
                {"type": "item/completed", "data": {"item": {"type": "reasoning"}}},
                {"type": "item/completed",
                 "data": {"item": {"type": "agentMessage", "text": "record"}}},
                {"type": "turn/completed", "data": {"status": "completed"}}]
        else:
            result = {"matched": True}
        return frontier_calls.subprocess.CompletedProcess(args, 0, json.dumps(result))

    monkeypatch.setenv("BB_PROJECT_ID", "project")
    monkeypatch.setenv("BB_ENVIRONMENT_ID", "environment")
    monkeypatch.setattr(frontier_calls, "_execute", pytest.fail)
    monkeypatch.setattr(frontier_calls.subprocess, "run", fake)
    answer = frontier_calls.invoke("gemini", "gemini-4-neon", "test")
    assert answer == {
        "text": "record", "thread": "thr_probe", "usage": None,
        "isolated_project": "proj_personal",
    }
    assert "acp-antigravity" in commands[0] and "gemini-4-neon" in commands[0]
    assert "--reasoning-level" in commands[0] and "medium" in commands[0]
    assert "--project" in commands[0] and "proj_personal" in commands[0]
    assert "--new-environment" in commands[0] and "personal" in commands[0]
    assert "environment" not in commands[0]
    assert sum("spawn" in c for c in commands) == 1
    assert "stop" in commands[-1]


def test_gemini_bb_reject_tools_and_partial():
    text = {"type": "item/completed", "data": {"item": {"type": "agentMessage", "text": "ok"}}}
    tool = {"type": "item/started", "data": {"item": {"type": "commandExecution"}}}
    done = {"type": "turn/completed", "data": {"status": "completed"}}
    for events in ([tool, text, done], [text], [done]):
        with pytest.raises(RuntimeError):
            frontier_calls.bb_answer(events, "thr_test")
