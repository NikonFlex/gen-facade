"""Локальный резюмируемый CLI-прогон решений Qwen для пилота GF7."""

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from tools.hybrid.gf7 import policy

DEFAULT_JOBS = Path("outputs/gf7/jobs.json")
DEFAULT_ROWS = Path("outputs/gf7/rows")
DEFAULT_OUT = Path("outputs/gf7/choices")
DEFAULT_THREADS = 3
FORBIDDEN_JOB_KEYS = frozenset({"goal", "gold"})


class PolicyModel(Protocol):
    def logits(self, prompts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class RunPaths:
    jobs: Path
    rows: Path
    out: Path


def _write_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _validate_job(job: object) -> dict:
    if not isinstance(job, dict):
        raise ValueError("Each job must be a JSON object")
    leaked = FORBIDDEN_JOB_KEYS.intersection(job.keys())
    if leaked:
        raise ValueError(f"Job contains forbidden key(s): {sorted(leaked)}")
    for key in ("id", "house", "text"):
        val = job.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Job field {key!r} must be a non-empty string")
    return job


def _load_row(rows_dir: Path, house_id: str) -> dict:
    row_path = rows_dir / f"{house_id}.json"
    if not row_path.is_file():
        raise FileNotFoundError(f"Missing house row file: {row_path}")
    row = json.loads(row_path.read_text(encoding="utf-8"))
    trials = row.get("trials")
    if not isinstance(trials, list) or len(trials) != 9:
        raise ValueError(f"House {house_id!r} must have exactly 9 trials")
    for expected_id, trial in enumerate(trials):
        if trial.get("id") != expected_id:
            raise ValueError(f"House {house_id!r} trial index mismatch at {expected_id}")
    return row


def _ask_once(model: PolicyModel, prompt: str) -> tuple[list[float], float]:
    start = time.perf_counter()
    batch = model.logits([prompt])
    elapsed = time.perf_counter() - start
    if len(batch) != 1:
        raise ValueError(f"Expected single logits vector, got {len(batch)}")
    return [float(v) for v in batch[0]], elapsed


def run_job(job: dict, row: dict, model: PolicyModel) -> dict:
    """Выполняет два последовательных запроса к Qwen и возвращает запись выбора."""
    text = job["text"]
    p1 = policy.first_prompt(text)
    logits1, sec1 = _ask_once(model, p1)
    goal = policy.choose(logits1)
    first_trial = row["trials"][3 * goal]
    p2 = policy.second_prompt(text, goal, row["base"]["result"], first_trial)
    logits2, sec2 = _ask_once(model, p2)
    second = policy.choose(logits2)
    return {
        "id": job["id"],
        "goal": goal,
        "second": second,
        "keyword": policy.keyword(text),
        "prompts": [p1, p2],
        "logits": [logits1, logits2],
        "seconds": [sec1, sec2],
    }


def run_jobs(paths: RunPaths, model: PolicyModel) -> int:
    """Прогоняет все незавершённые задания и сохраняет решения атомарно."""
    jobs_raw = json.loads(paths.jobs.read_text(encoding="utf-8"))
    if not isinstance(jobs_raw, list):
        raise ValueError("jobs.json must contain a list")
    jobs = [_validate_job(item) for item in jobs_raw]
    processed = 0
    for idx, job in enumerate(jobs, start=1):
        out_path = paths.out / f"{job['id']}.json"
        if out_path.is_file():
            print(f"[{idx}/{len(jobs)}] skip {job['id']}", flush=True)
            continue
        row = _load_row(paths.rows, job["house"])
        choice = run_job(job, row, model)
        _write_atomic(out_path, choice)
        processed += 1
        print(
            f"[{idx}/{len(jobs)}] {job['id']} house={job['house']} "
            f"goal={choice['goal']} second={choice['second']} kw={choice['keyword']} "
            f"t={choice['seconds'][0]:.2f}+{choice['seconds'][1]:.2f}s",
            flush=True,
        )
    return processed


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GF7 Qwen policy runner")
    parser.add_argument("--jobs", type=Path, default=DEFAULT_JOBS)
    parser.add_argument("--rows", type=Path, default=DEFAULT_ROWS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    from tools.hybrid.gf6.qwen import QwenPolicy

    args = _parse_args(argv)
    start = time.perf_counter()
    model = QwenPolicy(threads=args.threads)
    elapsed = time.perf_counter() - start
    print(f"Loaded QwenPolicy(threads={args.threads}) in {elapsed:.2f}s", flush=True)
    paths = RunPaths(jobs=args.jobs, rows=args.rows, out=args.out)
    count = run_jobs(paths, model)
    print(f"Done: {count} processed", flush=True)


if __name__ == "__main__":
    main()
