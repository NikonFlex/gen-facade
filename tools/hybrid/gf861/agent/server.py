"""Долгоживущий JSONL CPU-сервер Qwen3-4B-Instruct-2507 поверх gf6.qwen.QwenPolicy (gf#861).

Запуск: python3 -u -m tools.hybrid.gf861.agent.server
Вход (stdin, по одной строке): {"prompt": "текст"}
Выход (stdout, по одной строке): {"logits": [...10 float...], "seconds": float, "tokens": int}
При ошибке запроса возвращает {"error": str, "code": str}; все логи пишутся только в stderr.
"""

import argparse
import json
import math
import os
import sys
import time
from enum import StrEnum
from pathlib import Path
from typing import Any, TextIO

PINNED_REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"
DEFAULT_MODEL_DIR = (
    Path.home()
    / ".cache"
    / "huggingface"
    / "hub"
    / "models--Qwen--Qwen3-4B-Instruct-2507"
    / "snapshots"
    / PINNED_REVISION
)
DEFAULT_THREADS = 3
EXPECTED_LOGITS = 10
OFFLINE_ENV_VARS = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE")
REQUIRED_SNAPSHOT_FILES = ("config.json", "model.safetensors.index.json", "tokenizer.json")
MODEL_EXIT_CODE = 2


class ErrorCode(StrEnum):
    INVALID_JSON = "invalid_json"
    INVALID_REQUEST = "invalid_request"
    EMPTY_PROMPT = "empty_prompt"
    MODEL_UNAVAILABLE = "model_unavailable"
    INVALID_LOGITS = "invalid_logits"
    INFERENCE_FAILED = "inference_failed"


def enforce_offline_env() -> None:
    """Запрещает любые сетевые обращения HuggingFace/Transformers до их импорта."""
    for name in OFFLINE_ENV_VARS:
        os.environ[name] = "1"


def _error_payload(code: ErrorCode, message: str) -> dict[str, str]:
    return {"error": message, "code": code.value}


def _write_json_line(stream: TextIO, payload: dict[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, allow_nan=False) + "\n")
    stream.flush()


def _log(stderr: TextIO, message: str) -> None:
    stderr.write(f"[gf861-agent] {message}\n")
    stderr.flush()


def _validate_shards(model_dir: Path) -> None:
    index_data = json.loads((model_dir / "model.safetensors.index.json").read_text())
    weight_map = index_data.get("weight_map")
    if not isinstance(weight_map, dict) or not weight_map:
        raise ValueError("Snapshot index has no weight_map entries")
    for shard in sorted(set(weight_map.values())):
        if not isinstance(shard, str) or not (model_dir / shard).is_file():
            raise FileNotFoundError(f"Missing snapshot shard: {shard}")


def validate_snapshot_dir(model_dir: Path) -> Path:
    """Проверяет, что локальный каталог соответствует закреплённому снимку без чтения весов."""
    if model_dir.name != PINNED_REVISION:
        raise ValueError(f"Expected pinned revision {PINNED_REVISION}, got {model_dir.name}")
    if not model_dir.is_dir():
        raise FileNotFoundError(f"Snapshot directory not found: {model_dir}")
    for filename in REQUIRED_SNAPSHOT_FILES:
        if not (model_dir / filename).is_file():
            raise FileNotFoundError(f"Missing snapshot file: {filename}")
    _validate_shards(model_dir)
    return model_dir


def parse_request(line: str) -> tuple[str | None, dict[str, str] | None]:
    """Разбирает одну JSON-строку запроса и возвращает (prompt, None) либо (None, error)."""
    try:
        payload = json.loads(line)
    except json.JSONDecodeError as exc:
        return None, _error_payload(ErrorCode.INVALID_JSON, f"Invalid JSON: {exc.msg}")
    if not isinstance(payload, dict) or "prompt" not in payload:
        return None, _error_payload(ErrorCode.INVALID_REQUEST, "Expected JSON object with 'prompt'")
    prompt = payload["prompt"]
    if not isinstance(prompt, str):
        return None, _error_payload(ErrorCode.INVALID_REQUEST, "'prompt' must be a string")
    if not prompt.strip():
        return None, _error_payload(ErrorCode.EMPTY_PROMPT, "'prompt' must not be empty")
    return prompt, None


def validate_logits(raw: object) -> list[float]:
    """Проверяет, что ответ модели — ровно 10 конечных чисел (без bool и NaN/Inf)."""
    if not isinstance(raw, list) or len(raw) != EXPECTED_LOGITS:
        raise ValueError(f"Expected list of {EXPECTED_LOGITS} logits")
    result: list[float] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int | float):
            raise ValueError(f"Logit must be float, got {type(item).__name__}")
        value = float(item)
        if not math.isfinite(value):
            raise ValueError("Logit must be finite")
        result.append(value)
    return result


def count_prompt_tokens(policy: Any, prompt: str) -> int:
    """Считает точное число входных токенов тем же шаблоном и токенизатором, что и QwenPolicy."""
    texts = policy._format_prompts([prompt])
    batch = policy.tokenizer(texts, return_tensors="pt", padding=True)
    return int(batch["input_ids"].shape[1])


def handle_request(line: str, policy: Any) -> dict[str, Any]:
    """Выполняет один запрос к политике и возвращает валидированный JSON-ответ."""
    prompt, error = parse_request(line)
    if error is not None or prompt is None:
        return error or _error_payload(ErrorCode.INVALID_REQUEST, "Invalid request")
    started = time.perf_counter()
    try:
        rows = policy.logits([prompt])
        if not isinstance(rows, list) or len(rows) != 1:
            raise ValueError("Expected single-row logits batch")
        logits = validate_logits(rows[0])
        tokens = count_prompt_tokens(policy, prompt)
    except ValueError as exc:
        return _error_payload(ErrorCode.INVALID_LOGITS, str(exc))
    except Exception as exc:  # noqa: BLE001 — долгоживущий сервер обязан вернуть отказ вместо падения
        return _error_payload(ErrorCode.INFERENCE_FAILED, f"{type(exc).__name__}: {exc}")
    elapsed = round(time.perf_counter() - started, 6)
    return {"logits": logits, "seconds": elapsed, "tokens": tokens}


def load_policy(
    model_dir: Path,
    threads: int = DEFAULT_THREADS,
    stderr: TextIO = sys.stderr,
) -> Any:
    """Включает HF offline, проверяет снимок и загружает INT8 CPU QwenPolicy."""
    enforce_offline_env()
    if threads < 1:
        raise ValueError(f"threads must be >= 1, got {threads}")
    validated = validate_snapshot_dir(model_dir)
    started = time.perf_counter()
    from tools.hybrid.gf6.qwen import QwenPolicy

    policy = QwenPolicy(threads=threads, model_id=str(validated))
    elapsed = time.perf_counter() - started
    _log(stderr, f"loaded {PINNED_REVISION} threads={threads} in {elapsed:.2f}s")
    return policy


def serve_stream(stdin: TextIO, stdout: TextIO, stderr: TextIO, policy: Any) -> int:
    """Обслуживает поток JSONL-запросов до EOF, не останавливаясь на ошибках отдельных строк."""
    for line in stdin:
        if not line.strip():
            continue
        response = handle_request(line, policy)
        _write_json_line(stdout, response)
        if "code" in response:
            _log(stderr, f"error code={response['code']} msg={response['error']}")
        else:
            _log(stderr, f"ok tokens={response['tokens']} seconds={response['seconds']:.3f}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    return parser


def main(argv: list[str] | None = None) -> int:
    enforce_offline_env()
    args = _build_parser().parse_args(argv)
    try:
        policy = load_policy(args.model_dir, threads=args.threads, stderr=sys.stderr)
    except Exception as exc:  # noqa: BLE001 — явный код отказа в stderr без мусора в stdout
        _log(sys.stderr, f"{ErrorCode.MODEL_UNAVAILABLE.value}: {type(exc).__name__}: {exc}")
        return MODEL_EXIT_CODE
    _log(sys.stderr, f"ready revision={PINNED_REVISION} threads={args.threads}")
    return serve_stream(sys.stdin, sys.stdout, sys.stderr, policy)


if __name__ == "__main__":
    raise SystemExit(main())
