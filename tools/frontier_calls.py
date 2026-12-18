"""Изолированные CLI подписок и OpenCode. Одна строка журнала на оплачиваемую попытку."""

import contextlib
import json
import math
import os
import signal
import sqlite3
import statistics
import subprocess
import tempfile
import time
import tomllib
from collections import Counter
from enum import StrEnum
from pathlib import Path

SETTINGS = tomllib.loads(Path(__file__).with_name("frontier.toml").read_text())


class Channel(StrEnum):
    CODEX = "codex"
    GEMINI = "gemini"
    GLM = "glm"
    DEEPSEEK = "deepseek"


class Stop(Exception):
    """Продолжать с этими параметрами нельзя, в том числе за счёт ретрая модели."""


class State(StrEnum):
    PENDING = "pending"
    OK = "ok"
    FAILED = "failed"


NEXT = {None: (State.PENDING,), State.PENDING: (State.OK, State.FAILED),
        State.OK: (), State.FAILED: ()}


def command(provider, model):
    reasoning = SETTINGS.get("reasoning", {})
    if provider == Channel.CODEX:
        args = ["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                "-s", "read-only", "-m", model]
        if effort := reasoning.get(Channel.CODEX):
            args.extend(["-c", f"model_reasoning_effort={effort}"])
        return [*args, "--json", "-"]
    if provider == Channel.GEMINI:
        args = ["bb", "thread", "spawn", "--provider", BB_PROVIDER, "--model", model]
        if effort := reasoning.get(Channel.GEMINI):
            args.extend(["--reasoning-level", effort])
        return args
    if provider in (Channel.GLM, Channel.DEEPSEEK):
        return ["opencode", "run", "--standalone", "--archived", "--title", "GenFacade",
                "--format", "json", "-m", model]
    raise Stop(f"Неизвестный канал {provider}")


ERROR_EVENTS = {"error", "turn.failed", "tool_use"}


def _events(lines):
    pieces, usage, cost = [], {}, None
    for event in map(json.loads, filter(str.strip, lines.splitlines())):
        kind, item = event.get("type"), event.get("item", {})
        if kind in ERROR_EVENTS:
            raise RuntimeError(f"CLI: {kind}")
        if item.get("type") not in {None, "agent_message", "reasoning"}:
            raise RuntimeError("CLI вызвал инструмент")
        if kind == "text":
            pieces.append(event["part"]["text"])
        if kind == "item.completed" and item["type"] == "agent_message":
            pieces.append(item["text"])
        if kind == "turn.completed":
            usage = event.get("usage")
        if kind == "step_finish":
            usage, cost = event["part"].get("tokens"), event["part"].get("cost")
    return {"text": "".join(pieces).strip(), "usage": usage, "reported_cost": cost}


BB_PROVIDER = "acp-antigravity"
BB_ITEMS = {"agentMessage", "reasoning"}
BB_COMPLETE = "turn/completed"
BB_STATUS_OK = "completed"


def _bb(args, text=None):
    try:
        proc = subprocess.run(  # noqa: S603 — команды BB, данные задания через stdin
            args, input=text, capture_output=True, text=True, timeout=SETTINGS["timeout"],
            check=True)
        return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Ошибка BB {args[1]} {args[2]}: {type(exc).__name__}") from exc


def _bb_location():
    project = os.getenv("BB_PROJECT_ID")
    environment = os.getenv("BB_ENVIRONMENT_ID")
    if not project or not environment:
        raise RuntimeError("Для Gemini запустите стенд из треда BB с проектом и окружением")
    return ["--project", project, "--environment", environment]


def check_gemini(model):
    environment = _bb_location()[-1]
    models = _bb(["bb", "provider", "models", BB_PROVIDER, "--environment", environment, "--json"])
    if model not in {row["id"] for row in models}:
        raise Stop(f"В BB нет модели {model} для этого окружения")


def bb_answer(events, thread):
    answers, finished = [], []
    for event in events:
        kind, data = event["type"], event["data"]
        if kind in {"item/started", "item/completed"}:
            item = data["item"]
            if item["type"] not in BB_ITEMS:
                raise RuntimeError(f"BB {thread}: постороннее действие {item['type']}")
            if kind == "item/completed" and item["type"] == "agentMessage":
                answers.append(item["text"])
        if kind == BB_COMPLETE:
            finished.append(data["status"])
    if finished != [BB_STATUS_OK] or not answers or not answers[-1].strip():
        raise RuntimeError(f"BB {thread}: нет завершённого ответа")
    # contextWindowUsage — занятость контекста, не расход токенов за запрос.
    return {"text": answers[-1].strip(), "thread": thread, "usage": None}


def _gemini(args, prompt):
    # Отдельный скрытый чат в чистом пустом окружении без репозитория, AGENTS.md и истории.
    iso_project = SETTINGS.get("gemini_project")
    if iso_project:
        location = ["--project", iso_project, "--new-environment", "personal"]
    else:
        location = _bb_location()
    spawn = [*args, *location, "--visibility", "hidden",
             "--title", "gf#749 · Gemini isolated", "--prompt-file", "-", "--json"]
    thread = _bb(spawn, prompt)["id"]
    try:
        _bb(["bb", "thread", "wait", thread, "--event", BB_COMPLETE,
             "--timeout", f"{SETTINGS['timeout']}s", "--json"])
        ans = bb_answer(_bb(["bb", "thread", "log", thread, "--all", "--json"]), thread)
        ans["isolated_project"] = iso_project or os.getenv("BB_PROJECT_ID")
        return ans
    finally:
        with contextlib.suppress(RuntimeError):
            _bb(["bb", "thread", "stop", thread, "--json"])


def extract(provider, output):
    result = _events(output)
    if not isinstance(result["text"], str) or not result["text"].strip():
        raise RuntimeError("Нет финального ответа CLI")
    return result


def _execute(args, prompt, folder):
    # OpenCode берёт каталог из PWD, даже когда у subprocess другой cwd.
    env = {k: v for k, v in os.environ.items()
           if k in {"HOME", "PATH", "USER", "LANG", "TERM", "SHELL", "TMPDIR",
                    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE",
                    "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"}}
    env["PWD"] = str(folder)
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {"*": "deny"},
                                                  "share": "disabled"})
    with subprocess.Popen(  # noqa: S603 — фиксированные CLI, пользовательский текст через stdin
        args, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, start_new_session=True,
    ) as proc:
        try:
            stdout, stderr = proc.communicate(prompt, timeout=SETTINGS["timeout"])
        except subprocess.TimeoutExpired as exc:
            os.killpg(proc.pid, signal.SIGKILL)
            raise RuntimeError("Тайм-аут CLI") from exc
    if proc.returncode:
        # В сообщении SDK могут оказаться данные авторизации.
        code = next((s for s in ("403", "401", "429", "502") if s in stderr + stdout), "")
        raise RuntimeError(f"{args[0]} exit={proc.returncode} {code}")
    return stdout


def invoke(provider, model, prompt):
    with tempfile.TemporaryDirectory(prefix="facade-") as folder:
        try:
            args = command(provider, model)
            if provider == Channel.GEMINI:
                return _gemini(args, prompt)
            output = _execute(args, prompt, folder)
            return extract(provider, output)
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
            raise RuntimeError(f"Ошибка CLI {provider}: {type(exc).__name__}") from exc


class Journal:
    def __init__(self, out: Path, models: dict, cap: int):
        out.mkdir(parents=True, exist_ok=True)
        self.models, self.cap = models, cap
        self.failures = dict.fromkeys(models, 0)
        self.db = sqlite3.connect(out / "calls.sqlite")
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS calls(
            provider TEXT, id TEXT, model TEXT, prompt TEXT, started REAL, seconds REAL,
            state TEXT CHECK (state IN ('pending','ok','failed')), result TEXT,
            PRIMARY KEY(provider,id))""")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()

    def _write(self, pair, state, data):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self._find(pair)
            old = State(row["state"]) if row else None
            if state not in NEXT[old]:
                raise Stop(f"Повторный вызов {pair} запрещён")
            if not row:
                count = self.db.execute("SELECT COUNT(*) FROM calls WHERE provider=?",
                                        pair[:1]).fetchone()[0]
                if count >= self.cap:
                    raise Stop(f"Исчерпан лимит для {pair[0]}")
                self.db.execute("INSERT INTO calls VALUES (?,?,?,?,?,NULL,?,NULL)",
                                (*pair, self.models[pair[0]], data, time.time(), state))
            else:
                self.db.execute("UPDATE calls SET state=?,seconds=?,result=? "
                                "WHERE provider=? AND id=?",
                                (state, time.time() - row["started"], json.dumps(data), *pair))

    def _find(self, pair):
        return self.db.execute("SELECT * FROM calls WHERE provider=? AND id=?", pair).fetchone()

    def __call__(self, provider, key, prompt):
        pair = provider, key
        prompt = SETTINGS["instruction"] + "\n" + prompt
        row = self._find(pair)
        if row:
            if row["model"] != self.models[provider] or row["prompt"] != prompt:
                raise Stop(f"Условия изменились для {pair}, нужна новая серия")
            if row["state"] == State.PENDING:
                raise Stop(f"Оплата {pair} неизвестна. Сверьте журнал провайдера.")
            result = json.loads(row["result"])
            if row["state"] == State.FAILED:
                raise RuntimeError(result["error"])
            return result["text"]
        if self.failures[provider] >= SETTINGS["transport_failures"]:
            raise Stop(f"Серия транспортных ошибок {provider}. Проверьте доступ и продолжите.")
        self._write(pair, State.PENDING, prompt)
        print(f"{provider} {key}", flush=True)
        try:
            result = invoke(provider, self.models[provider], prompt)
        except RuntimeError as exc:
            self.failures[provider] += 1
            self._write(pair, State.FAILED, {"error": str(exc)})
            raise
        self.failures[provider] = 0
        self._write(pair, State.OK, result)
        return result["text"]

    def abandon_pending(self):
        rows = list(self.db.execute("SELECT provider,id FROM calls WHERE state=?",
                                    (State.PENDING,)))
        for row in rows:
            self._write(tuple(row), State.FAILED, {"error": "Вызов прерван, оплата неизвестна"})

    def record(self, provider: str, key: str) -> dict | None:
        row = self._find((provider, key))
        if not row:
            return None
        return {
            "provider": row["provider"],
            "key": row["id"],
            "model": row["model"],
            "prompt": row["prompt"],
            "seconds": row["seconds"],
            "state": row["state"],
            "result": json.loads(row["result"]) if row["result"] else None,
        }

    def stats(self):
        return {p: _stats(list(self.db.execute("SELECT * FROM calls WHERE provider=?", (p,))))
                for p in self.models}


def _usage(rows):
    # Сохраняем исходные названия. Провайдеры по-разному учитывают кеш и рассуждение.
    totals = Counter()
    for row in rows:
        result = json.loads(row["result"] or "{}")
        usage = result.get("usage")
        if isinstance(usage, dict):
            totals.update({k: v for k, v in usage.items() if isinstance(v, int)})
            if isinstance(usage.get("cache"), dict):
                totals.update({f"cache_{k}": v for k, v in usage["cache"].items()
                               if isinstance(v, int)})
    return dict(totals) or None


def _stats(rows):
    latency = sorted(r["seconds"] for r in rows if r["seconds"] is not None)
    costs = [json.loads(r["result"]).get("reported_cost") for r in rows if r["result"]]
    return {"calls": len(rows), "usage": _usage(rows),
            "failed": sum(r["state"] == State.FAILED for r in rows),
            "pending": sum(r["state"] == State.PENDING for r in rows),
            "p50_seconds": statistics.median(latency) if latency else None,
            "p95_seconds": latency[math.ceil(0.95 * len(latency)) - 1] if latency else None,
            "reported_cost": sum(costs) if costs and None not in costs else None}
