"""Локальный IntentEncoder (~0.33M): char n-gram + Tiny BiGRU на 7 бинарных голов (gf#861 v0.3)."""

import argparse
import hashlib
import json
import os
import random
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import torch
from torch import nn

from .intent_data import (
    LABEL_NAMES,
    NGRAM_BUCKETS,
    VOCAB_SIZE,
    Example,
    build_splits,
    encode_batch,
)

TRAIN_SEED = 861033
DEFAULT_MODEL_PATH = Path("outputs/gf861-v3/models/intent.pt")
DEFAULT_LOG_PATH = Path("outputs/gf861-v3/intent/train_log.jsonl")
DEFAULT_STATS_PATH = Path("outputs/gf861-v3/intent/train_stats.json")
THRESHOLD = 0.5


def _set_single_thread() -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    torch.set_num_threads(1)


def _seed_all(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)


class IntentEncoder(nn.Module):
    """Гибрид hashed char n-gram (3..5) и stride-2 Conv1d + BiGRU для RU+EN классификации."""

    def __init__(
        self,
        buckets: int = NGRAM_BUCKETS,
        vocab_size: int = VOCAB_SIZE,
        num_labels: int = len(LABEL_NAMES),
    ) -> None:
        super().__init__()
        self.ngram_proj = nn.Sequential(
            nn.Linear(buckets, 64),
            nn.GELU(),
            nn.Dropout(0.2),
        )
        self.char_embed = nn.Embedding(vocab_size, 32, padding_idx=0)
        self.conv = nn.Conv1d(32, 48, kernel_size=5, stride=2, padding=2)
        self.gru = nn.GRU(48, 48, batch_first=True, bidirectional=True)
        self.attn = nn.Linear(96, 1)
        self.seq_proj = nn.Sequential(
            nn.Linear(192, 64),
            nn.GELU(),
            nn.Dropout(0.15),
        )
        self.head = nn.Sequential(
            nn.Linear(128, 96),
            nn.LayerNorm(96),
            nn.GELU(),
            nn.Dropout(0.15),
            nn.Linear(96, num_labels),
        )

    def _encode_sequence(self, chars: torch.Tensor) -> torch.Tensor:
        emb = self.char_embed(chars).transpose(1, 2)
        conv_out = nn.functional.gelu(self.conv(emb)).transpose(1, 2)
        seq, _ = self.gru(conv_out)
        weights = torch.softmax(self.attn(seq), dim=1)
        attn_pool = (seq * weights).sum(dim=1)
        max_pool = seq.max(dim=1).values
        return self.seq_proj(torch.cat([attn_pool, max_pool], dim=-1))

    def forward(self, ngrams: torch.Tensor, chars: torch.Tensor) -> torch.Tensor:
        ngram_feat = self.ngram_proj(ngrams)
        seq_feat = self._encode_sequence(chars)
        return self.head(torch.cat([ngram_feat, seq_feat], dim=-1))


def count_parameters(model: nn.Module) -> int:
    return sum(param.numel() for param in model.parameters())


def save_checkpoint(model: nn.Module, path: Path, meta: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "state_dict": model.state_dict(),
        "labels": LABEL_NAMES,
        "buckets": NGRAM_BUCKETS,
        "vocab_size": VOCAB_SIZE,
        "meta": meta,
    }
    tmp = path.with_suffix(".pt.part")
    torch.save(payload, tmp)
    tmp.replace(path)


def _tensorize(rows: list[Example]) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    feats = encode_batch([r.text for r in rows])
    targets = torch.tensor([r.target for r in rows], dtype=torch.float32)
    return feats["ngrams"], feats["chars"], targets


def _binary_metrics(preds: torch.Tensor, targets: torch.Tensor) -> dict[str, Any]:
    exact = float((preds == targets).all(dim=1).float().mean().item())
    per_head: dict[str, dict[str, float]] = {}
    f1s: list[float] = []
    for idx, name in enumerate(LABEL_NAMES):
        p = preds[:, idx]
        t = targets[:, idx]
        tp = float(((p == 1) & (t == 1)).sum().item())
        fp = float(((p == 1) & (t == 0)).sum().item())
        fn = float(((p == 0) & (t == 1)).sum().item())
        acc = float((p == t).float().mean().item())
        f1 = (2.0 * tp / (2.0 * tp + fp + fn)) if (2.0 * tp + fp + fn) > 0 else 1.0
        f1s.append(f1)
        per_head[name] = {"acc": round(acc, 4), "f1": round(f1, 4)}
    macro_f1 = sum(f1s) / len(f1s)
    return {
        "exact_match": round(exact, 4),
        "macro_f1": round(macro_f1, 4),
        "per_head": per_head,
    }


def _eval_tensors(
    model: nn.Module,
    ngrams: torch.Tensor,
    chars: torch.Tensor,
    targets: torch.Tensor,
) -> tuple[float, dict[str, Any]]:
    model.eval()
    with torch.inference_mode():
        logits = model(ngrams, chars)
        loss = float(nn.functional.binary_cross_entropy_with_logits(logits, targets).item())
        preds = (torch.sigmoid(logits) >= THRESHOLD).float()
    return loss, _binary_metrics(preds, targets)


def _train_epoch(
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    data: tuple[torch.Tensor, torch.Tensor, torch.Tensor],
    pos_weight: torch.Tensor,
) -> float:
    ngrams, chars, targets = data
    model.train()
    perm = torch.randperm(targets.shape[0])
    total_loss = 0.0
    steps = 0
    batch_size = 128
    for start in range(0, targets.shape[0], batch_size):
        idx = perm[start : start + batch_size]
        optimizer.zero_grad()
        logits = model(ngrams[idx], chars[idx])
        loss = nn.functional.binary_cross_entropy_with_logits(
            logits,
            targets[idx],
            pos_weight=pos_weight,
        )
        loss.backward()
        optimizer.step()
        total_loss += float(loss.item())
        steps += 1
    return total_loss / max(steps, 1)


def _log_epoch(log_path: Path, entry: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _compute_pos_weight(targets: torch.Tensor) -> torch.Tensor:
    pos = targets.sum(dim=0).clamp(min=1.0)
    neg = (targets.shape[0] - pos).clamp(min=1.0)
    return (neg / pos).clamp(min=1.0, max=3.0)


def train_intent(
    model_path: Path = DEFAULT_MODEL_PATH,
    epochs: int = 12,
    log_path: Path = DEFAULT_LOG_PATH,
) -> dict[str, Any]:
    """Обучает IntentEncoder на 1 потоке CPU и сохраняет лучший чекпойнт по val exact_match."""
    _set_single_thread()
    _seed_all(TRAIN_SEED)
    started = time.perf_counter()
    train_rows, val_rows = build_splits()
    train_data = _tensorize(train_rows)
    val_data = _tensorize(val_rows)
    pos_weight = _compute_pos_weight(train_data[2])
    encode_s = round(time.perf_counter() - started, 2)
    msg = f"encoded train={len(train_rows)} val={len(val_rows)} in {encode_s}s"
    print(msg, file=sys.stderr, flush=True)
    model = IntentEncoder()
    optimizer = torch.optim.AdamW(model.parameters(), lr=4e-3, weight_decay=1e-2)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    if log_path.exists():
        log_path.unlink()
    best_score = (-1.0, -1.0)
    best_val: dict[str, Any] = {}
    history: list[dict[str, Any]] = []
    for epoch in range(1, epochs + 1):
        tr_loss = _train_epoch(model, optimizer, train_data, pos_weight)
        scheduler.step()
        va_loss, va_metrics = _eval_tensors(model, *val_data)
        entry = {
            "epoch": epoch,
            "train_loss": round(tr_loss, 5),
            "val_loss": round(va_loss, 5),
            "val_exact": va_metrics["exact_match"],
            "val_macro_f1": va_metrics["macro_f1"],
        }
        history.append(entry)
        _log_epoch(log_path, entry)
        score = (va_metrics["exact_match"], va_metrics["macro_f1"])
        if score >= best_score:
            best_score = score
            best_val = va_metrics
            meta = {"seed": TRAIN_SEED, "epoch": epoch, "val": best_val}
            save_checkpoint(model, model_path, meta)
    elapsed = round(time.perf_counter() - started, 3)
    return {
        "train_count": len(train_rows),
        "val_count": len(val_rows),
        "epochs": epochs,
        "train_seconds": elapsed,
        "param_count": count_parameters(model),
        "checkpoint_bytes": model_path.stat().st_size,
        "val_best": best_val,
        "history": history,
    }


def load_intent(model_path: Path = DEFAULT_MODEL_PATH) -> Callable[[str], list[float]]:
    """Загружает замороженный чекпойнт и возвращает callable(text) -> list[float] (0.0/1.0)."""
    _set_single_thread()
    payload = torch.load(model_path, map_location="cpu", weights_only=True)
    if payload["labels"] != LABEL_NAMES:
        raise ValueError(f"Unexpected checkpoint labels: {payload['labels']}")
    model = IntentEncoder(
        buckets=int(payload["buckets"]),
        vocab_size=int(payload["vocab_size"]),
        num_labels=len(LABEL_NAMES),
    )
    model.load_state_dict(payload["state_dict"])
    model.eval()

    def predict(text: str) -> list[float]:
        if not isinstance(text, str):
            raise TypeError(f"text must be str, got {type(text).__name__}")
        feats = encode_batch([text])
        with torch.inference_mode():
            logits = model(feats["ngrams"], feats["chars"])[0]
            probs = torch.sigmoid(logits)
        return [1.0 if float(v) >= THRESHOLD else 0.0 for v in probs]

    return predict


def evaluate_file(model_path: Path, eval_path: Path) -> dict[str, Any]:
    """Отдельная оценка замороженного файла перефразировок без доступа тренера."""
    doc = json.loads(eval_path.read_text(encoding="utf-8"))
    predictor = load_intent(model_path)
    started = time.perf_counter()
    preds_rows = [predictor(item["text"]) for item in doc["items"]]
    latency_ms = round((time.perf_counter() - started) * 1000.0 / len(doc["items"]), 3)
    preds = torch.tensor(preds_rows, dtype=torch.float32)
    targets = torch.tensor([item["target"] for item in doc["items"]], dtype=torch.float32)
    metrics = _binary_metrics(preds, targets)
    errors = [
        {"id": item["id"], "group": item["group"], "pred": pred, "target": item["target"]}
        for item, pred in zip(doc["items"], preds_rows, strict=True)
        if pred != [float(v) for v in item["target"]]
    ]
    return {
        "eval_path": str(eval_path),
        "eval_sha256": hashlib.sha256(eval_path.read_bytes()).hexdigest(),
        "count": len(doc["items"]),
        "latency_ms_per_text": latency_ms,
        **metrics,
        "errors": errors,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    tr = sub.add_parser("train")
    tr.set_defaults(training=True)
    tr.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH)
    tr.add_argument("--epochs", type=int, default=12)
    tr.add_argument("--log", type=Path, default=DEFAULT_LOG_PATH)
    ev = sub.add_parser("eval")
    ev.set_defaults(training=False)
    ev.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH)
    ev.add_argument("--eval-file", type=Path, required=True)
    ev.add_argument("--stats", type=Path, default=DEFAULT_STATS_PATH)
    ev.add_argument("--train-meta", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.training:
        report = train_intent(model_path=args.model, epochs=args.epochs, log_path=args.log)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    eval_report = evaluate_file(args.model, args.eval_file)
    if args.train_meta is not None and args.train_meta.exists():
        merged = json.loads(args.train_meta.read_text(encoding="utf-8"))
    else:
        merged = {}
    merged["eval"] = eval_report
    merged["eval_sha256"] = eval_report["eval_sha256"]
    args.stats.parent.mkdir(parents=True, exist_ok=True)
    args.stats.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(eval_report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
