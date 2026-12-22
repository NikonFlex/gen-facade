"""Эталонный CPU-инференс Qwen3-4B (streaming FP32 с весами bfloat16, без INT8)."""

import argparse
import gc
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional

from tools.hybrid.gf6 import qwen
from tools.hybrid.gf7 import policy, run

DEFAULT_OUT = Path("outputs/gf7/reference/choices")
DEFAULT_FIRST = Path("outputs/gf7/reference/first")
DEFAULT_THREADS = 3


class StreamingFP32Linear(nn.Module):
    """Inference-only линейный слой: вес хранится в bfloat16, каст в FP32 по одному слою."""

    def __init__(self, source: nn.Linear) -> None:
        super().__init__()
        self.register_buffer("weight", source.weight.detach().to(dtype=torch.bfloat16))
        if source.bias is not None:
            self.register_buffer("bias", source.bias.detach().to(dtype=torch.bfloat16))
        else:
            self.register_buffer("bias", None)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        bias = None if self.bias is None else self.bias.float()
        return functional.linear(x.float(), self.weight.float(), bias)


def _convert_to_streaming_fp32(backbone: nn.Module) -> None:
    for name, child in list(backbone.named_children()):
        if isinstance(child, nn.Embedding):
            continue
        if isinstance(child, nn.Linear):
            setattr(backbone, name, StreamingFP32Linear(child))
            del child
        elif len(list(child.children())) > 0:
            _convert_to_streaming_fp32(child)
        else:
            child.to(dtype=torch.float32)


def _prepare_reference_model(model: nn.Module, digit_ids: list[int]) -> nn.Module:
    model.eval()
    qwen._install_digit_head(model, digit_ids)
    in_emb = model.get_input_embeddings()
    if in_emb is None:
        raise ValueError("Model has no input embeddings")
    in_emb.register_forward_hook(qwen._cast_embed_to_float32)
    _convert_to_streaming_fp32(model.base_model)
    gc.collect()
    return model


class ReferenceQwenPolicy:
    """CPU-инференс Qwen3-4B без INT8: streaming FP32 поверх bfloat16-весов."""

    def __init__(
        self,
        threads: int = DEFAULT_THREADS,
        model_id: str = qwen.DEFAULT_MODEL_ID,
        *,
        tokenizer=None,
        model: nn.Module | None = None,
    ) -> None:
        if threads < 1:
            raise ValueError(f"threads must be >= 1, got {threads}")
        self.threads = int(threads)
        torch.set_num_threads(self.threads)
        if tokenizer is None or model is None:
            tokenizer, model = qwen._load_local_components(model_id)
        else:
            tokenizer.padding_side = "left"
        self.tokenizer = tokenizer
        self.digit_ids = qwen._digit_token_ids(self.tokenizer)
        self.model = _prepare_reference_model(model, self.digit_ids)

    def _format_prompts(self, prompts: list[str]) -> list[str]:
        rendered = []
        for prompt in prompts:
            if not isinstance(prompt, str):
                raise TypeError(f"Prompt must be str, got {type(prompt).__name__}")
            messages = [{"role": "user", "content": prompt}]
            rendered.append(
                self.tokenizer.apply_chat_template(
                    messages,
                    tokenize=False,
                    add_generation_prompt=True,
                )
            )
        return rendered

    def logits(self, prompts: list[str]) -> list[list[float]]:
        """Возвращает сырые логиты последнего токена для цифр 0..9 по порядку prompts."""
        if not prompts:
            return []
        torch.set_num_threads(self.threads)
        texts = self._format_prompts(prompts)
        batch = self.tokenizer(texts, return_tensors="pt", padding=True)
        with torch.inference_mode():
            out = self.model(
                input_ids=batch["input_ids"],
                attention_mask=batch["attention_mask"],
                use_cache=False,
                logits_to_keep=1,
            )
            last = out.logits[:, -1, :].to(dtype=torch.float32).cpu()
        rows = last.tolist()
        for row in rows:
            if len(row) != len(qwen.DIGITS) or not all(math.isfinite(v) for v in row):
                raise ValueError("Invalid or non-finite digit logits")
        return rows


@dataclass(frozen=True)
class ReferencePaths:
    jobs: Path = run.DEFAULT_JOBS
    rows: Path = run.DEFAULT_ROWS
    out: Path = DEFAULT_OUT
    first_dir: Path = DEFAULT_FIRST


def _load_jobs(jobs_path: Path, limit: int | None) -> list[dict]:
    jobs_raw = json.loads(jobs_path.read_text(encoding="utf-8"))
    if not isinstance(jobs_raw, list):
        raise ValueError("jobs.json must contain a list")
    jobs = [run._validate_job(item) for item in jobs_raw]
    if limit is not None:
        if limit < 1:
            raise ValueError(f"limit must be >= 1, got {limit}")
        return jobs[:limit]
    return jobs


def run_first_only(
    paths: ReferencePaths,
    model: run.PolicyModel,
    limit: int | None = None,
) -> int:
    """Считает и сохраняет только первый шаг для проверки совпадения целей."""
    jobs = _load_jobs(paths.jobs, limit)
    processed = 0
    for idx, job in enumerate(jobs, start=1):
        out_path = paths.first_dir / f"{job['id']}.json"
        if out_path.is_file():
            print(f"[{idx}/{len(jobs)}] skip first {job['id']}", flush=True)
            continue
        prompt = policy.first_prompt(job["text"])
        logits, elapsed = run._ask_once(model, prompt)
        goal = policy.choose(logits)
        payload = {
            "id": job["id"],
            "goal": goal,
            "prompt": prompt,
            "logits": logits,
            "seconds": elapsed,
        }
        run._write_atomic(out_path, payload)
        processed += 1
        print(f"[{idx}/{len(jobs)}] first {job['id']} goal={goal} t={elapsed:.2f}s", flush=True)
    return processed


class _CachedFirstModel:
    """Переиспользует первый шаг из first_dir при точном совпадении prompt."""

    def __init__(self, inner: run.PolicyModel, cache: dict[str, dict]) -> None:
        self.inner = inner
        self.cache = cache
        self.last_seconds: float | None = None

    def logits(self, prompts: list[str]) -> list[list[float]]:
        if len(prompts) == 1 and prompts[0] in self.cache:
            entry = self.cache[prompts[0]]
            self.last_seconds = float(entry["seconds"])
            return [list(entry["logits"])]
        self.last_seconds = None
        return self.inner.logits(prompts)


def run_with_cache(
    paths: ReferencePaths,
    model: run.PolicyModel,
    limit: int | None = None,
) -> int:
    """Запускает полный прогон через gf7.run.run_jobs с переиспользованием first_dir."""
    jobs = _load_jobs(paths.jobs, limit)
    cache_by_prompt: dict[str, dict] = {}
    for job in jobs:
        first_path = paths.first_dir / f"{job['id']}.json"
        if not first_path.is_file():
            continue
        entry = json.loads(first_path.read_text(encoding="utf-8"))
        expected = policy.first_prompt(job["text"])
        if entry.get("prompt") != expected:
            raise ValueError(f"Cached first prompt mismatch for {job['id']}")
        cache_by_prompt[expected] = entry

    if limit is not None:
        tmp_jobs = paths.out.parent / ".jobs-limit.json"
        tmp_jobs.parent.mkdir(parents=True, exist_ok=True)
        tmp_jobs.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        run_paths = run.RunPaths(jobs=tmp_jobs, rows=paths.rows, out=paths.out)
    else:
        tmp_jobs = None
        run_paths = run.RunPaths(jobs=paths.jobs, rows=paths.rows, out=paths.out)

    try:
        adapter = _CachedFirstModel(model, cache_by_prompt)
        return run.run_jobs(run_paths, adapter)
    finally:
        if tmp_jobs is not None and tmp_jobs.exists():
            tmp_jobs.unlink()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GF7 streaming-FP32 reference Qwen runner")
    parser.add_argument("--jobs", type=Path, default=run.DEFAULT_JOBS)
    parser.add_argument("--rows", type=Path, default=run.DEFAULT_ROWS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--first-dir", type=Path, default=DEFAULT_FIRST)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    parser.add_argument("--first-only", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    start = time.perf_counter()
    model = ReferenceQwenPolicy(threads=args.threads)
    elapsed = time.perf_counter() - start
    print(f"Loaded ReferenceQwenPolicy(threads={args.threads}) in {elapsed:.2f}s", flush=True)
    paths = ReferencePaths(
        jobs=args.jobs,
        rows=args.rows,
        out=args.out,
        first_dir=args.first_dir,
    )
    if args.first_only:
        count = run_first_only(paths, model, limit=args.limit)
    else:
        count = run_with_cache(paths, model, limit=args.limit)
    print(f"Done: {count} processed", flush=True)


if __name__ == "__main__":
    main()
