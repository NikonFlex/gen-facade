from __future__ import annotations

import argparse
import json
import math
import os
import re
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
    _is_finite_number,
    _load_json_files,
    _validate_house_header,
)

DECOR_REASON = "Изменился состав прежнего декора"
CATEGORIES: tuple[str, ...] = ("decor", "light", "privacy", "geometry", "other")
_CAT_INDEX = {name: i for i, name in enumerate(CATEGORIES)}
DEFAULT_ROOT = Path("outputs/gf830")
DEFAULT_TRAIN_DIRS: tuple[Path, ...] = (
    Path("outputs/gf829/train"),
    Path("outputs/gf829/test"),
)

_LIGHT_RE = re.compile(r"свет|тен[ьи]", re.IGNORECASE)
_PRIVACY_RE = re.compile(r"обзор|лучи|приват", re.IGNORECASE)
_GEOM_RE = re.compile(r"геометр", re.IGNORECASE)


def classify_reason(reason: str) -> str:
    if reason == DECOR_REASON:
        return "decor"
    if _LIGHT_RE.search(reason):
        return "light"
    if _PRIVACY_RE.search(reason):
        return "privacy"
    if _GEOM_RE.search(reason):
        return "geometry"
    return "other"


def _one_hot(category: str | None) -> list[float]:
    vec = [0.0] * len(CATEGORIES)
    if category is not None:
        vec[_CAT_INDEX[category]] = 1.0
    return vec


def _build_mlp(in_dim: int) -> nn.Module:
    return nn.Sequential(
        nn.Linear(in_dim, 32),
        nn.ReLU(),
        nn.Linear(32, 16),
        nn.ReLU(),
        nn.Linear(16, 1),
    )


def _parse_house_pairs(
    doc_id: str,
    rows: list[Any],
    schema: list[str] | None,
) -> tuple[
    list[str] | None,
    list[list[float]],
    list[list[float]],
    list[float],
    dict[str, int],
]:
    parsed: list[tuple[list[float], bool, str]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Некорректная строка {doc_id}[{idx}]")
        ok = row.get("ok")
        reason = row.get("reason")
        if not isinstance(ok, bool):
            raise ValueError(f"Метка ok должна быть bool: {doc_id}[{idx}]")
        if not isinstance(reason, str):
            raise ValueError(f"Поле reason должно быть str: {doc_id}[{idx}]")
        schema, vec = _extract_features(row.get("features"), schema, f"{doc_id}[{idx}]")
        parsed.append((vec, ok, reason))

    xs_blind: list[list[float]] = []
    xs_fb: list[list[float]] = []
    ys: list[float] = []
    cat_counts: dict[str, int] = {c: 0 for c in CATEGORIES}
    zeros = _one_hot(None)

    for i, (vec_i, ok_i, reason_i) in enumerate(parsed):
        if ok_i:
            continue
        cat = classify_reason(reason_i)
        oh = _one_hot(cat)
        for j, (vec_j, ok_j, _) in enumerate(parsed):
            if i == j:
                continue
            xs_blind.append(vec_i + vec_j + zeros)
            xs_fb.append(vec_i + vec_j + oh)
            ys.append(1.0 if ok_j else 0.0)
            cat_counts[cat] += 1
    return schema, xs_blind, xs_fb, ys, cat_counts


def _train_single_model(
    xs: list[list[float]],
    ys: list[float],
    weights: list[float],
) -> tuple[dict[str, Any], float, float, int]:
    _configure_torch()
    x_raw = torch.tensor(xs, dtype=torch.float32)
    y_t = torch.tensor(ys, dtype=torch.float32)
    w_t = torch.tensor(weights, dtype=torch.float32)

    mean = x_raw.mean(dim=0)
    std = x_raw.std(dim=0, unbiased=False)
    std = torch.where(std < 1e-8, torch.ones_like(std), std)
    x_norm = (x_raw - mean) / std

    model = _build_mlp(x_raw.shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    model.train()
    for _ in range(EPOCHS):
        optimizer.zero_grad()
        logits = model(x_norm).squeeze(1)
        loss = (F.binary_cross_entropy_with_logits(logits, y_t, reduction="none") * w_t).sum()
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        logits = model(x_norm).squeeze(1)
        final_loss = float(
            (F.binary_cross_entropy_with_logits(logits, y_t, reduction="none") * w_t).sum().item(),
        )
        acc = float((((logits >= 0.0).float() == y_t).float() * w_t).sum().item())
    if not math.isfinite(final_loss) or not math.isfinite(acc):
        raise ValueError("Неконечная метрика обучения")

    bundle = {
        "mean": mean.tolist(),
        "std": std.tolist(),
        "state_dict": model.state_dict(),
    }
    return bundle, final_loss, acc, sum(p.numel() for p in model.parameters())


def train_dir(
    root: Path = DEFAULT_ROOT,
    train_dirs: tuple[Path, ...] | list[Path] = DEFAULT_TRAIN_DIRS,
) -> dict[str, Any]:
    root = Path(root)
    weights_path = root / "weights.pt"
    fit_path = root / "fit.json"
    _check_no_overwrite(weights_path, fit_path)

    docs: list[dict[str, Any]] = []
    for tdir in train_dirs:
        docs.extend(_load_json_files(Path(tdir)))

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    schema: list[str] | None = None
    xs_blind: list[list[float]] = []
    xs_fb: list[list[float]] = []
    ys: list[float] = []
    house_pair_counts: list[int] = []
    cat_counts = {c: 0 for c in CATEGORIES}

    for doc in docs:
        doc_id, _, rows = _validate_house_header(doc, seen_ids, seen_keys, "train")
        schema, hb, hf, hy, hc = _parse_house_pairs(doc_id, rows, schema)
        if hy:
            house_pair_counts.append(len(hy))
            xs_blind.extend(hb)
            xs_fb.extend(hf)
            ys.extend(hy)
            for c, n in hc.items():
                cat_counts[c] += n

    if schema is None or not ys:
        raise ValueError("В train нет ни одной пары для обучения")

    n_houses = len(house_pair_counts)
    sample_weights: list[float] = []
    for m in house_pair_counts:
        sample_weights.extend([1.0 / (n_houses * m)] * m)

    blind_bundle, loss_blind, acc_blind, n_params = _train_single_model(
        xs_blind, ys, sample_weights,
    )
    fb_bundle, loss_fb, acc_fb, _ = _train_single_model(
        xs_fb, ys, sample_weights,
    )

    payload = {
        "schema": schema,
        "categories": list(CATEGORIES),
        "blind": blind_bundle,
        "feedback": fb_bundle,
        "seed": SEED,
        "epochs": EPOCHS,
        "lr": LR,
    }
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_w = weights_path.with_suffix(weights_path.suffix + ".tmp")
    torch.save(payload, tmp_w)
    os.replace(tmp_w, weights_path)

    pos = sum(1 for y in ys if y == 1.0)
    fit = {
        "counts": {
            "houses": len(docs),
            "houses_with_pairs": n_houses,
            "pairs": len(ys),
            "pos": pos,
            "neg": len(ys) - pos,
            "categories": cat_counts,
        },
        "parameters": n_params,
        "loss_blind": loss_blind,
        "loss_feedback": loss_fb,
        "acc_blind": acc_blind,
        "acc_feedback": acc_fb,
        "schema": schema,
        "categories": list(CATEGORIES),
        "train_ids": sorted(seen_ids),
        "train_keys": sorted(seen_keys),
        "seed": SEED,
        "epochs": EPOCHS,
        "lr": LR,
    }
    _atomic_write_json(fit_path, fit)
    return fit


def _restore_model(
    bundle: dict[str, Any],
    in_dim: int,
) -> tuple[nn.Module, torch.Tensor, torch.Tensor]:
    mean = torch.tensor(bundle["mean"], dtype=torch.float32)
    std = torch.tensor(bundle["std"], dtype=torch.float32)
    if mean.shape != (in_dim,) or std.shape != (in_dim,):
        raise ValueError("Некорректная форма нормировки в weights.pt")
    if not torch.isfinite(mean).all() or not torch.isfinite(std).all():
        raise ValueError("Неконечные параметры нормировки в weights.pt")
    model = _build_mlp(in_dim)
    model.load_state_dict(bundle["state_dict"])
    model.eval()
    return model, mean, std


def _run_logits(
    model: nn.Module,
    mean: torch.Tensor,
    std: torch.Tensor,
    xs: list[list[float]],
    label: str,
) -> list[float]:
    x_norm = (torch.tensor(xs, dtype=torch.float32) - mean) / std
    with torch.no_grad():
        logits = model(x_norm).squeeze(1).tolist()
    if isinstance(logits, float):
        logits = [logits]
    if not all(math.isfinite(v) for v in logits):
        raise ValueError(f"Неконечные логиты для {label}")
    return [float(v) for v in logits]


def _score_menu_house(
    doc_id: str,
    rows: list[Any],
    schema: list[str],
    blind: tuple[nn.Module, torch.Tensor, torch.Tensor],
    fb: tuple[nn.Module, torch.Tensor, torch.Tensor],
) -> dict[str, Any]:
    if not rows:
        return {"first": -1, "blind": [], "feedback": {c: [] for c in CATEGORIES}}

    vecs: list[list[float]] = []
    keys: list[tuple[int, float, int]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Некорректная строка {doc_id}[{idx}]")
        if "ok" in row or "reason" in row:
            raise ValueError(f"В menu не должно быть меток ok/reason: {doc_id}[{idx}]")
        _, vec = _extract_features(row.get("features"), schema, f"{doc_id}[{idx}]")
        extra = row.get("extra")
        rule = row.get("rule")
        if not isinstance(extra, int) or isinstance(extra, bool) or extra < 0:
            raise ValueError(f"Поле extra должно быть int >= 0: {doc_id}[{idx}]")
        if not _is_finite_number(rule):
            raise ValueError(f"Неконечное поле rule: {doc_id}[{idx}]")
        vecs.append(vec)
        keys.append((extra, -float(rule), idx))

    first = min(keys)[2]
    first_vec = vecs[first]
    zeros = _one_hot(None)
    xs_blind = [first_vec + v + zeros for v in vecs]
    blind_logits = _run_logits(*blind, xs_blind, f"{doc_id}.blind")

    feedback: dict[str, list[float]] = {}
    for cat in CATEGORIES:
        oh = _one_hot(cat)
        xs_cat = [first_vec + v + oh for v in vecs]
        feedback[cat] = _run_logits(*fb, xs_cat, f"{doc_id}.{cat}")

    return {"first": first, "blind": blind_logits, "feedback": feedback}


def predict_dir(root: Path = DEFAULT_ROOT) -> dict[str, Any]:
    root = Path(root)
    weights_path = root / "weights.pt"
    fit_path = root / "fit.json"
    scores_path = root / "scores.json"
    _check_no_overwrite(scores_path)
    if not weights_path.is_file():
        raise FileNotFoundError(f"Не найден файл весов: {weights_path}")
    if not fit_path.is_file():
        raise FileNotFoundError(f"Не найден файл обучения: {fit_path}")

    _configure_torch()
    payload = torch.load(weights_path, map_location="cpu", weights_only=True)
    fit = json.loads(fit_path.read_text(encoding="utf-8"))
    schema: list[str] = list(payload["schema"])
    in_dim = 2 * len(schema) + len(CATEGORIES)
    blind = _restore_model(payload["blind"], in_dim)
    fb = _restore_model(payload["feedback"], in_dim)
    train_ids = set(fit.get("train_ids", []))
    train_keys = set(fit.get("train_keys", []))

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    scores: dict[str, Any] = {}
    for doc in _load_json_files(root / "menu"):
        doc_id, _, rows = _validate_house_header(
            doc, seen_ids, seen_keys, "menu", train_ids, train_keys,
        )
        scores[doc_id] = _score_menu_house(doc_id, rows, schema, blind, fb)

    _atomic_write_json(scores_path, scores)
    return scores


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GF8.30 pairwise blind/feedback MLP")
    parser.add_argument("mode", choices=("train", "predict"))
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--train-dir", type=Path, action="append", default=None)
    args = parser.parse_args(argv)
    if args.mode == "train":
        tdirs = tuple(args.train_dir) if args.train_dir else DEFAULT_TRAIN_DIRS
        fit = train_dir(args.root, tdirs)
        print(json.dumps({"mode": "train", "counts": fit["counts"]}))
    else:
        scores = predict_dir(args.root)
        print(json.dumps({"mode": "predict", "houses": len(scores)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
