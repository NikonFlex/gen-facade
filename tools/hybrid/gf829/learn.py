from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from typing import Any

import torch
import torch.nn.functional as F
from torch import nn

from tools.hybrid.gf825.learn import (
    EPOCHS,
    LR,
    SEED,
    _atomic_write_json,
    _check_no_overwrite,
    _configure_torch,
    _extract_features,
    _load_json_files,
    _validate_house_header,
)

DECOR_REASON = "Изменился состав прежнего декора"
DEFAULT_ROOT = Path("outputs/gf829")
PAIR_WEIGHT = 0.5


def _build_mlp(in_dim: int) -> nn.Module:
    return nn.Sequential(
        nn.Linear(in_dim, 32),
        nn.ReLU(),
        nn.Linear(32, 16),
        nn.ReLU(),
        nn.Linear(16, 2),
    )


def _parse_train_row(
    row: Any,
    schema: list[str] | None,
    label: str,
) -> tuple[list[str], list[float], bool, bool, int]:
    if not isinstance(row, dict):
        raise ValueError(f"Некорректная строка {label}")
    ok = row.get("ok")
    reason = row.get("reason")
    extra = row.get("extra")
    if not isinstance(ok, bool):
        raise ValueError(f"Метка ok должна быть bool: {label}")
    if not isinstance(reason, str):
        raise ValueError(f"Поле reason должно быть str: {label}")
    if not isinstance(extra, int) or isinstance(extra, bool) or extra < 0:
        raise ValueError(f"Поле extra должно быть int >= 0: {label}")
    next_schema, vec = _extract_features(row.get("features"), schema, label)
    return next_schema, vec, ok, reason == DECOR_REASON, extra


def _load_train_data(
    docs: list[dict[str, Any]],
) -> tuple[
    list[str],
    list[list[float]],
    list[float],
    list[float],
    list[tuple[int, int]],
    list[str],
    list[str],
]:
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    schema: list[str] | None = None
    xs: list[list[float]] = []
    y_ok: list[float] = []
    y_decor: list[float] = []
    pairs: list[tuple[int, int]] = []

    for doc in docs:
        doc_id, _, rows = _validate_house_header(doc, seen_ids, seen_keys, "train")
        pos_by_extra: dict[int, list[int]] = {}
        neg_by_extra: dict[int, list[int]] = {}

        for idx, row in enumerate(rows):
            schema, vec, ok, is_decor, extra = _parse_train_row(
                row,
                schema,
                f"{doc_id}[{idx}]",
            )
            global_idx = len(xs)
            xs.append(vec)
            y_ok.append(1.0 if ok else 0.0)
            y_decor.append(1.0 if is_decor else 0.0)
            bucket = pos_by_extra if ok else neg_by_extra
            bucket.setdefault(extra, []).append(global_idx)

        for extra, pos_list in pos_by_extra.items():
            for neg_idx in neg_by_extra.get(extra, []):
                for pos_idx in pos_list:
                    pairs.append((pos_idx, neg_idx))

    if schema is None or not xs:
        raise ValueError("В train нет ни одной строки для обучения")
    return schema, xs, y_ok, y_decor, pairs, sorted(seen_ids), sorted(seen_keys)


def _compute_loss(
    logits: torch.Tensor,
    target_ok: torch.Tensor,
    target_decor: torch.Tensor,
    pos_idx: torch.Tensor | None,
    neg_idx: torch.Tensor | None,
) -> torch.Tensor:
    bce_ok = F.binary_cross_entropy_with_logits(logits[:, 0], target_ok)
    bce_decor = F.binary_cross_entropy_with_logits(logits[:, 1], target_decor)
    loss = bce_ok + bce_decor
    if pos_idx is not None and neg_idx is not None:
        ok_logits = logits[:, 0]
        pair_loss = F.softplus(ok_logits[neg_idx] - ok_logits[pos_idx]).mean()
        loss = loss + PAIR_WEIGHT * pair_loss
    return loss


def train_dir(root: Path = DEFAULT_ROOT) -> dict[str, Any]:
    root = Path(root)
    weights_path = root / "weights.pt"
    fit_path = root / "fit.json"
    _check_no_overwrite(weights_path, fit_path)

    docs = _load_json_files(root / "train")
    schema, xs, y_ok, y_decor, pairs, train_ids, train_keys = _load_train_data(docs)

    _configure_torch()
    x_raw = torch.tensor(xs, dtype=torch.float32)
    target_ok = torch.tensor(y_ok, dtype=torch.float32)
    target_decor = torch.tensor(y_decor, dtype=torch.float32)
    pos_idx = torch.tensor([p[0] for p in pairs], dtype=torch.long) if pairs else None
    neg_idx = torch.tensor([p[1] for p in pairs], dtype=torch.long) if pairs else None

    mean = x_raw.mean(dim=0)
    std = x_raw.std(dim=0, unbiased=False)
    std = torch.where(std < 1e-8, torch.ones_like(std), std)
    x_norm = (x_raw - mean) / std

    model = _build_mlp(len(schema))
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    model.train()
    for _ in range(EPOCHS):
        optimizer.zero_grad()
        loss = _compute_loss(model(x_norm), target_ok, target_decor, pos_idx, neg_idx)
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        logits = model(x_norm)
        final_loss = float(
            _compute_loss(logits, target_ok, target_decor, pos_idx, neg_idx).item(),
        )
        acc_ok = float(((logits[:, 0] >= 0.0).float() == target_ok).float().mean())
        acc_decor = float(
            ((logits[:, 1] >= 0.0).float() == target_decor).float().mean(),
        )

    if not all(math.isfinite(v) for v in (final_loss, acc_ok, acc_decor)):
        raise ValueError("Неконечная метрика обучения")

    payload = {
        "schema": schema,
        "mean": mean.tolist(),
        "std": std.tolist(),
        "state_dict": model.state_dict(),
        "seed": SEED,
        "epochs": EPOCHS,
        "lr": LR,
    }
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_w = weights_path.with_suffix(weights_path.suffix + ".tmp")
    torch.save(payload, tmp_w)
    os.replace(tmp_w, weights_path)

    pos = sum(1 for y in y_ok if y == 1.0)
    decor = sum(1 for y in y_decor if y == 1.0)
    fit = {
        "counts": {
            "houses": len(docs),
            "rows": len(xs),
            "pos": pos,
            "neg": len(xs) - pos,
            "decor": decor,
            "pairs": len(pairs),
        },
        "parameters": sum(p.numel() for p in model.parameters()),
        "loss": final_loss,
        "accuracy_ok": acc_ok,
        "accuracy_decor": acc_decor,
        "schema": schema,
        "train_ids": train_ids,
        "train_keys": train_keys,
        "seed": SEED,
        "epochs": EPOCHS,
        "lr": LR,
    }
    _atomic_write_json(fit_path, fit)
    return fit


def _load_model(
    weights_path: Path,
) -> tuple[nn.Module, list[str], torch.Tensor, torch.Tensor]:
    if not weights_path.is_file():
        raise FileNotFoundError(f"Не найден файл весов: {weights_path}")
    payload = torch.load(weights_path, map_location="cpu", weights_only=True)
    schema = list(payload["schema"])
    mean = torch.tensor(payload["mean"], dtype=torch.float32)
    std = torch.tensor(payload["std"], dtype=torch.float32)
    if mean.shape != (len(schema),) or std.shape != (len(schema),):
        raise ValueError("Некорректная форма нормировки в weights.pt")
    if not torch.isfinite(mean).all() or not torch.isfinite(std).all():
        raise ValueError("Неконечные параметры нормировки в weights.pt")
    model = _build_mlp(len(schema))
    model.load_state_dict(payload["state_dict"])
    model.eval()
    return model, schema, mean, std


def _score_house(
    model: nn.Module,
    mean: torch.Tensor,
    std: torch.Tensor,
    schema: list[str],
    doc_id: str,
    rows: list[Any],
) -> list[dict[str, float]]:
    if not rows:
        return []
    xs: list[list[float]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Некорректная строка {doc_id}[{idx}]")
        if "ok" in row or "reason" in row:
            raise ValueError(f"В menu не должно быть меток ok/reason: {doc_id}[{idx}]")
        _, vec = _extract_features(row.get("features"), schema, f"{doc_id}[{idx}]")
        xs.append(vec)
    x_norm = (torch.tensor(xs, dtype=torch.float32) - mean) / std
    with torch.no_grad():
        probs = torch.sigmoid(model(x_norm)).tolist()
    out: list[dict[str, float]] = []
    for p_ok, p_decor in probs:
        if not math.isfinite(p_ok) or not math.isfinite(p_decor):
            raise ValueError(f"Неконечные вероятности для {doc_id}")
        out.append({"ok": float(p_ok), "decor": float(p_decor)})
    return out


def predict_dir(root: Path = DEFAULT_ROOT) -> dict[str, list[dict[str, float]]]:
    root = Path(root)
    fit_path = root / "fit.json"
    scores_path = root / "scores.json"
    _check_no_overwrite(scores_path)
    if not fit_path.is_file():
        raise FileNotFoundError(f"Не найден файл обучения: {fit_path}")

    _configure_torch()
    model, schema, mean, std = _load_model(root / "weights.pt")
    fit = json.loads(fit_path.read_text(encoding="utf-8"))
    train_ids = set(fit.get("train_ids", []))
    train_keys = set(fit.get("train_keys", []))

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    scores: dict[str, list[dict[str, float]]] = {}
    for doc in _load_json_files(root / "menu"):
        doc_id, _, rows = _validate_house_header(
            doc, seen_ids, seen_keys, "menu", train_ids, train_keys,
        )
        scores[doc_id] = _score_house(model, mean, std, schema, doc_id, rows)

    _atomic_write_json(scores_path, scores)
    return scores


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GF8.29 two-head MLP train/predict")
    parser.add_argument("mode", choices=("train", "predict"))
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = parser.parse_args(argv)
    if args.mode == "train":
        fit = train_dir(args.root)
        print(json.dumps({"mode": "train", "counts": fit["counts"], "loss": fit["loss"]}))
    else:
        scores = predict_dir(args.root)
        print(json.dumps({"mode": "predict", "houses": len(scores)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
