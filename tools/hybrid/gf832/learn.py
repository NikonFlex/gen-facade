from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from typing import Any

import torch
import torch.nn.functional as F

from tools.hybrid.gf825.learn import (
    EPOCHS,
    LR,
    SEED,
    _atomic_write_json,
    _check_no_overwrite,
    _configure_torch,
    _is_finite_number,
    _load_json_files,
    _validate_house_header,
)
from tools.hybrid.gf829.learn import (
    _build_mlp,
    _compute_loss,
    _parse_train_row,
)
from tools.hybrid.gf829.learn import (
    predict_dir as _gf829_predict_dir,
)

DEFAULT_ROOT = Path("outputs/gf832")
COST_WEIGHT = 0.5


def _row_cost(row: dict[str, Any], extra: int, label: str) -> tuple[int, float, float]:
    sills = row.get("sills")
    shifts = row.get("shifts")
    sill_sum = 0.0
    if sills is not None:
        if not isinstance(sills, list) or not all(_is_finite_number(v) for v in sills):
            raise ValueError(f"Поле sills должно быть списком чисел: {label}")
        sill_sum = sum(float(v) for v in sills)
    shift_sum = 0.0
    if shifts is not None:
        if not isinstance(shifts, list) or not all(
            _is_finite_number(v) for v in shifts
        ):
            raise ValueError(f"Поле shifts должно быть списком чисел: {label}")
        shift_sum = sum(abs(float(v)) for v in shifts)
    return (extra, sill_sum, shift_sum)


def _load_house_pairs(
    doc_id: str,
    rows: list[Any],
    schema: list[str] | None,
    offset: int,
) -> tuple[
    list[str] | None,
    list[list[float]],
    list[float],
    list[float],
    list[tuple[int, int]],
    list[tuple[int, int]],
]:
    xs: list[list[float]] = []
    y_ok: list[float] = []
    y_decor: list[float] = []
    pos_by_extra: dict[int, list[int]] = {}
    neg_by_extra: dict[int, list[int]] = {}
    ok_costs: list[tuple[int, tuple[int, float, float]]] = []

    for idx, row in enumerate(rows):
        label = f"{doc_id}[{idx}]"
        schema, vec, ok, is_decor, extra = _parse_train_row(row, schema, label)
        global_idx = offset + len(xs)
        xs.append(vec)
        y_ok.append(1.0 if ok else 0.0)
        y_decor.append(1.0 if is_decor else 0.0)
        if ok:
            pos_by_extra.setdefault(extra, []).append(global_idx)
            ok_costs.append((global_idx, _row_cost(row, extra, label)))
        else:
            neg_by_extra.setdefault(extra, []).append(global_idx)

    pairs = [
        (pos_idx, neg_idx)
        for extra, pos_list in pos_by_extra.items()
        for neg_idx in neg_by_extra.get(extra, [])
        for pos_idx in pos_list
    ]
    cost_pairs: list[tuple[int, int]] = []
    for i, (idx_i, cost_i) in enumerate(ok_costs):
        for idx_j, cost_j in ok_costs[i + 1 :]:
            if cost_i < cost_j:
                cost_pairs.append((idx_i, idx_j))
            elif cost_j < cost_i:
                cost_pairs.append((idx_j, idx_i))
    return schema, xs, y_ok, y_decor, pairs, cost_pairs


def _load_train_data(
    docs: list[dict[str, Any]],
) -> tuple[
    list[str],
    list[list[float]],
    list[float],
    list[float],
    list[tuple[int, int]],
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
    cost_pairs: list[tuple[int, int]] = []

    for doc in docs:
        doc_id, _, rows = _validate_house_header(doc, seen_ids, seen_keys, "train")
        schema, hx, hok, hd, hp, hcp = _load_house_pairs(doc_id, rows, schema, len(xs))
        xs.extend(hx)
        y_ok.extend(hok)
        y_decor.extend(hd)
        pairs.extend(hp)
        cost_pairs.extend(hcp)

    if schema is None or not xs:
        raise ValueError("В train нет ни одной строки для обучения")
    return (
        schema,
        xs,
        y_ok,
        y_decor,
        pairs,
        cost_pairs,
        sorted(seen_ids),
        sorted(seen_keys),
    )


def _total_loss(
    logits: torch.Tensor,
    target_ok: torch.Tensor,
    target_decor: torch.Tensor,
    pos_idx: torch.Tensor | None,
    neg_idx: torch.Tensor | None,
    cheap_idx: torch.Tensor | None,
    exp_idx: torch.Tensor | None,
) -> torch.Tensor:
    loss = _compute_loss(logits, target_ok, target_decor, pos_idx, neg_idx)
    if cheap_idx is not None and exp_idx is not None:
        ok_logits = logits[:, 0]
        cost_loss = F.softplus(ok_logits[exp_idx] - ok_logits[cheap_idx]).mean()
        loss = loss + COST_WEIGHT * cost_loss
    return loss


def train_dir(root: Path = DEFAULT_ROOT) -> dict[str, Any]:
    root = Path(root)
    weights_path = root / "weights.pt"
    fit_path = root / "fit.json"
    _check_no_overwrite(weights_path, fit_path)

    docs = _load_json_files(root / "train")
    schema, xs, y_ok, y_decor, pairs, cost_pairs, train_ids, train_keys = (
        _load_train_data(docs)
    )

    _configure_torch()
    x_raw = torch.tensor(xs, dtype=torch.float32)
    target_ok = torch.tensor(y_ok, dtype=torch.float32)
    target_decor = torch.tensor(y_decor, dtype=torch.float32)
    pos_idx = torch.tensor([p[0] for p in pairs], dtype=torch.long) if pairs else None
    neg_idx = torch.tensor([p[1] for p in pairs], dtype=torch.long) if pairs else None
    cheap_idx = (
        torch.tensor([p[0] for p in cost_pairs], dtype=torch.long)
        if cost_pairs
        else None
    )
    exp_idx = (
        torch.tensor([p[1] for p in cost_pairs], dtype=torch.long)
        if cost_pairs
        else None
    )

    mean = x_raw.mean(dim=0)
    std = x_raw.std(dim=0, unbiased=False)
    std = torch.where(std < 1e-8, torch.ones_like(std), std)
    x_norm = (x_raw - mean) / std

    model = _build_mlp(len(schema))
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    model.train()
    for _ in range(EPOCHS):
        optimizer.zero_grad()
        loss = _total_loss(
            model(x_norm), target_ok, target_decor, pos_idx, neg_idx, cheap_idx, exp_idx,
        )
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        logits = model(x_norm)
        final_loss = float(
            _total_loss(
                logits, target_ok, target_decor, pos_idx, neg_idx, cheap_idx, exp_idx,
            ).item(),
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
            "cost_pairs": len(cost_pairs),
        },
        "cost_pairs": len(cost_pairs),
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


def predict_dir(root: Path = DEFAULT_ROOT) -> dict[str, list[dict[str, float]]]:
    return _gf829_predict_dir(Path(root))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GF8.32 cost-aware two-head MLP")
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
