"""Тесты долгоживущего CPU-сервера Qwen3-4B (gf#861): протокол, валидация, offline, токенизация."""

import io
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch
from torch import nn

from tools.hybrid.gf6.qwen import DIGITS, QwenPolicy, _digit_token_ids
from tools.hybrid.gf861.agent import server

VOCAB_SIZE = 40
HIDDEN_SIZE = 16
PAD_ID = 0
DIGIT_OFFSET = 15


class _FakeTokenizer:
    def __init__(self) -> None:
        self.pad_token_id = PAD_ID
        self.eos_token_id = 1
        self.padding_side = "right"

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        if len(text) == 1 and text.isdigit():
            return [DIGIT_OFFSET + int(text)]
        return [2 + (ord(ch) % 10) for ch in text]

    def apply_chat_template(
        self,
        messages: list[dict],
        tokenize: bool = False,
        add_generation_prompt: bool = True,
    ) -> str:
        return f"<user>{messages[0]['content']}<assistant>"

    def __call__(self, texts: list[str], return_tensors: str = "pt", padding: bool = True) -> dict:
        seqs = [[2 + (ord(ch) % 10) for ch in t] for t in texts]
        return {
            "input_ids": torch.tensor(seqs, dtype=torch.long),
            "attention_mask": torch.ones((len(seqs), len(seqs[0])), dtype=torch.long),
        }


class _FakeBackbone(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.embed = nn.Embedding(VOCAB_SIZE, HIDDEN_SIZE, dtype=torch.float32)
        self.proj = nn.Linear(HIDDEN_SIZE, HIDDEN_SIZE, bias=False, dtype=torch.float32)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        return self.proj(self.embed(input_ids)) * attention_mask.unsqueeze(-1)


class _FakeCausalLM(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.base_model = _FakeBackbone()
        self.lm_head = nn.Linear(HIDDEN_SIZE, VOCAB_SIZE, bias=False, dtype=torch.float32)

    def get_input_embeddings(self) -> nn.Module:
        return self.base_model.embed

    def get_output_embeddings(self) -> nn.Module:
        return self.lm_head

    def set_output_embeddings(self, new_head: nn.Module) -> None:
        self.lm_head = new_head

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        use_cache: bool = False,
        logits_to_keep: int = 0,
    ) -> SimpleNamespace:
        hidden = self.base_model(input_ids, attention_mask)
        sliced = hidden[:, -logits_to_keep:, :] if logits_to_keep > 0 else hidden
        return SimpleNamespace(logits=self.lm_head(sliced))


class _StubPolicy:
    def __init__(self, reply: object = None, exc: Exception | None = None) -> None:
        self.tokenizer = _FakeTokenizer()
        self.reply = reply
        self.exc = exc
        self.prompts: list[str] = []

    def _format_prompts(self, prompts: list[str]) -> list[str]:
        return [
            self.tokenizer.apply_chat_template(
                [{"role": "user", "content": p}],
                tokenize=False,
                add_generation_prompt=True,
            )
            for p in prompts
        ]

    def logits(self, prompts: list[str]) -> list:
        self.prompts.extend(prompts)
        if self.exc is not None:
            raise self.exc
        if self.reply is not None:
            return [self.reply]
        return [[float(i) * 0.5 for i in range(10)]]


def _make_snapshot(tmp_path: Path, revision: str = server.PINNED_REVISION) -> Path:
    snap = tmp_path / revision
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}")
    (snap / "tokenizer.json").write_text("{}")
    (snap / "model-00001-of-00001.safetensors").write_bytes(b"stub")
    index = {"weight_map": {"model.embed_tokens.weight": "model-00001-of-00001.safetensors"}}
    (snap / "model.safetensors.index.json").write_text(json.dumps(index))
    return snap


def test_enforce_offline_env_overrides_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in server.OFFLINE_ENV_VARS:
        monkeypatch.setenv(name, "0")
    server.enforce_offline_env()
    for name in server.OFFLINE_ENV_VARS:
        assert server.os.environ[name] == "1"


def test_validate_snapshot_accepts_pinned_and_rejects_bad(tmp_path: Path) -> None:
    good = _make_snapshot(tmp_path)
    assert server.validate_snapshot_dir(good) == good

    wrong_rev = _make_snapshot(tmp_path, revision="deadbeef")
    with pytest.raises(ValueError, match="revision"):
        server.validate_snapshot_dir(wrong_rev)

    missing_dir = tmp_path / "absent" / server.PINNED_REVISION
    with pytest.raises(FileNotFoundError):
        server.validate_snapshot_dir(missing_dir)

    missing_cfg = _make_snapshot(tmp_path / "nocfg")
    (missing_cfg / "config.json").unlink()
    with pytest.raises(FileNotFoundError, match="config.json"):
        server.validate_snapshot_dir(missing_cfg)

    missing_shard = _make_snapshot(tmp_path / "noshard")
    (missing_shard / "model-00001-of-00001.safetensors").unlink()
    with pytest.raises(FileNotFoundError, match="model-00001-of-00001.safetensors"):
        server.validate_snapshot_dir(missing_shard)


def test_real_pinned_snapshot_layout_is_complete() -> None:
    assert server.DEFAULT_MODEL_DIR.name == "cdbee75f17c01a7cc42f958dc650907174af0554"
    assert server.validate_snapshot_dir(server.DEFAULT_MODEL_DIR) == server.DEFAULT_MODEL_DIR


def test_load_policy_enforces_offline_and_threads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snap = _make_snapshot(tmp_path)
    captured: dict[str, object] = {}
    offline_env: dict[str, str | None] = {}

    class _FakeQwen:
        def __init__(self, threads: int, model_id: str) -> None:
            captured["threads"] = threads
            captured["model_id"] = model_id
            offline_env.update({k: server.os.environ.get(k) for k in server.OFFLINE_ENV_VARS})

    monkeypatch.setattr("tools.hybrid.gf6.qwen.QwenPolicy", _FakeQwen)
    for name in server.OFFLINE_ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    err = io.StringIO()
    server.load_policy(snap, threads=3, stderr=err)
    assert captured["threads"] == 3
    assert captured["model_id"] == str(snap)
    assert all(val == "1" for val in offline_env.values())
    assert "loaded" in err.getvalue().lower()

    with pytest.raises(ValueError, match="threads"):
        server.load_policy(snap, threads=0, stderr=err)


def test_serve_stream_happy_path_blank_lines_and_stderr_logs() -> None:
    policy = _StubPolicy()
    stdin = io.StringIO('\n{"prompt":"Дом с южным окном"}\n   \n{"prompt":"Приватная спальня"}\n')
    stdout = io.StringIO()
    stderr = io.StringIO()

    code = server.serve_stream(stdin, stdout, stderr, policy)
    assert code == 0
    assert policy.prompts == ["Дом с южным окном", "Приватная спальня"]

    lines = stdout.getvalue().splitlines()
    assert len(lines) == 2
    for prompt, line in zip(policy.prompts, lines, strict=True):
        row = json.loads(line)
        assert set(row.keys()) == {"logits", "seconds", "tokens"}
        assert len(row["logits"]) == 10
        assert all(isinstance(v, float) and math.isfinite(v) for v in row["logits"])
        assert isinstance(row["seconds"], float) and row["seconds"] >= 0.0
        expected_tokens = len(f"<user>{prompt}<assistant>")
        assert row["tokens"] == expected_tokens
    assert "ok" in stderr.getvalue().lower()


@pytest.mark.parametrize(
    ("raw_line", "expected_code"),
    [
        ("{bad json", server.ErrorCode.INVALID_JSON),
        ("[]", server.ErrorCode.INVALID_REQUEST),
        ('"just a string"', server.ErrorCode.INVALID_REQUEST),
        ("{}", server.ErrorCode.INVALID_REQUEST),
        ('{"prompt": 42}', server.ErrorCode.INVALID_REQUEST),
        ('{"prompt": null}', server.ErrorCode.INVALID_REQUEST),
        ('{"prompt": "   "}', server.ErrorCode.EMPTY_PROMPT),
    ],
)
def test_handle_request_rejects_bad_inputs_with_codes(
    raw_line: str,
    expected_code: server.ErrorCode,
) -> None:
    policy = _StubPolicy()
    row = server.handle_request(raw_line, policy)
    assert row["code"] == expected_code.value
    assert isinstance(row["error"], str) and row["error"]
    assert policy.prompts == []


@pytest.mark.parametrize(
    "bad_logits",
    [
        [0.1] * 9,
        [0.1] * 11,
        [0.1] * 9 + [float("nan")],
        [0.1] * 9 + [float("inf")],
        [0.1] * 9 + [True],
        [0.1] * 9 + ["0.5"],
        "not-a-list",
    ],
)
def test_handle_request_rejects_invalid_logits(bad_logits: object) -> None:
    policy = _StubPolicy(reply=bad_logits)
    row = server.handle_request('{"prompt":"ok"}', policy)
    assert row["code"] == server.ErrorCode.INVALID_LOGITS.value


def test_handle_request_rejects_wrong_batch_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    for bad_rows in ([0.1] * 10, [[0.1] * 10, [0.2] * 10], []):
        policy = _StubPolicy()
        monkeypatch.setattr(policy, "logits", lambda _p, value=bad_rows: value)
        row = server.handle_request('{"prompt":"ok"}', policy)
        assert row["code"] == server.ErrorCode.INVALID_LOGITS.value


def test_serve_stream_survives_errors_and_handles_following_request() -> None:
    policy = _StubPolicy()
    stdin = io.StringIO('{bad\n{"prompt":"живой"}\n')
    stdout = io.StringIO()
    stderr = io.StringIO()
    assert server.serve_stream(stdin, stdout, stderr, policy) == 0
    rows = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert rows[0]["code"] == server.ErrorCode.INVALID_JSON.value
    assert len(rows[1]["logits"]) == 10
    assert "error" in stderr.getvalue().lower()


def test_handle_request_maps_runtime_failure_to_code() -> None:
    policy = _StubPolicy(exc=RuntimeError("boom"))
    row = server.handle_request('{"prompt":"test"}', policy)
    assert row["code"] == server.ErrorCode.INFERENCE_FAILED.value
    assert "boom" in row["error"]


def test_real_qwen_policy_with_fake_model_matches_direct_logits() -> None:
    torch.manual_seed(861)
    tok = _FakeTokenizer()
    lm = _FakeCausalLM()
    policy = QwenPolicy(threads=3, tokenizer=tok, model=lm)
    prompt = "Выбери одно из 9 направлений."
    direct = policy.logits([prompt])[0]

    stdout = io.StringIO()
    stderr = io.StringIO()
    stdin = io.StringIO(json.dumps({"prompt": prompt}, ensure_ascii=False) + "\n")
    assert server.serve_stream(stdin, stdout, stderr, policy) == 0

    row = json.loads(stdout.getvalue().strip())
    assert row["logits"] == pytest.approx(direct, abs=1e-5)
    assert row["tokens"] == len(f"<user>{prompt}<assistant>")


def test_cli_exits_nonzero_on_missing_snapshot_without_stdout(tmp_path: Path) -> None:
    bad_dir = tmp_path / "missing" / server.PINNED_REVISION
    cmd = [
        sys.executable,
        "-u",
        "-m",
        "tools.hybrid.gf861.agent.server",
        "--model-dir",
        str(bad_dir),
    ]
    proc = subprocess.run(  # noqa: S603 — фиксированный локальный вызов pytest
        cmd,
        input='{"prompt":"hello"}\n',
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "model_unavailable" in proc.stderr


def test_main_logs_ready_to_stderr_only(monkeypatch: pytest.MonkeyPatch) -> None:
    policy = _StubPolicy()
    stdin = io.StringIO('{"prompt":"главный тест"}\n')
    stdout = io.StringIO()
    stderr = io.StringIO()
    monkeypatch.setattr(server, "load_policy", lambda _d, threads, stderr: policy)
    monkeypatch.setattr(server.sys, "stdin", stdin)
    monkeypatch.setattr(server.sys, "stdout", stdout)
    monkeypatch.setattr(server.sys, "stderr", stderr)
    assert server.main(["--threads", "3"]) == 0
    rows = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert len(rows) == 1
    assert len(rows[0]["logits"]) == 10
    assert "ready revision=" in stderr.getvalue()


def test_pinned_real_tokenizer_offline_digits_and_token_count() -> None:
    from transformers import AutoTokenizer

    server.enforce_offline_env()
    tok = AutoTokenizer.from_pretrained(str(server.DEFAULT_MODEL_DIR), local_files_only=True)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "left"

    ids = _digit_token_ids(tok)
    assert len(ids) == len(DIGITS) == 10
    assert len(set(ids)) == 10

    prompt = "Светлая гостиная, приватная спальня, выбери 0..8."
    stub = SimpleNamespace(
        tokenizer=tok,
        _format_prompts=lambda ps: [
            tok.apply_chat_template(
                [{"role": "user", "content": p}],
                tokenize=False,
                add_generation_prompt=True,
            )
            for p in ps
        ],
    )
    formatted = stub._format_prompts([prompt])[0]
    assert "<think>" not in formatted
    expected = tok([formatted], return_tensors="pt", padding=True)["input_ids"].shape[1]
    assert server.count_prompt_tokens(stub, prompt) == expected
