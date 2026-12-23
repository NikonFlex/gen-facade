from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import torch

from tools.hybrid.gf825.learn import (
    _atomic_write_json,
    _check_no_overwrite,
    _configure_torch,
    _extract_features,
    _load_json_files,
    _validate_house_header,
)
from tools.hybrid.gf830.learn import (
    CATEGORIES,
    DEFAULT_ROOT,
    _one_hot,
    _restore_model,
)

TOL = 1e-4


def _forward_grid(
    model: torch.nn.Module,
    mean: torch.Tensor,
    std: torch.Tensor,
    pairs: torch.Tensor,
    one_hot_vec: list[float],
    label: str,
) -> list[list[float]]:
    n = pairs.shape[0]
    oh = torch.tensor(one_hot_vec, dtype=torch.float32).view(1, 1, -1).expand(n, n, -1)
    x = torch.cat([pairs, oh], dim=-1).reshape(n * n, -1)
    x_norm = (x - mean) / std
    with torch.no_grad():
        logits = model(x_norm).squeeze(1).reshape(n, n)
    if not torch.isfinite(logits).all():
        raise ValueError(f"Неконечные логиты для {label}")
    return logits.tolist()


def _verify_against_scores(
    doc_id: str,
    entries: list[dict[str, Any]],
    expected: dict[str, Any],
) -> None:
    first = expected.get("first")
    if first == -1 and not entries:
        return
    if not isinstance(first, int) or first < 0 or first >= len(entries):
        raise ValueError(f"Некорректный first в scores.json для {doc_id}: {first}")
    actual = entries[first]
    for a, b in zip(actual["blind"], expected["blind"], strict=True):
        if not math.isfinite(a) or abs(a - b) > TOL:
            raise ValueError(f"Несовпадение blind для {doc_id} при first={first}")
    for cat in CATEGORIES:
        for a, b in zip(actual["feedback"][cat], expected["feedback"][cat], strict=True):
            if not math.isfinite(a) or abs(a - b) > TOL:
                raise ValueError(f"Несовпадение {cat} для {doc_id} при first={first}")


def _compute_house(
    doc_id: str,
    rows: list[Any],
    schema: list[str],
    blind: tuple[torch.nn.Module, torch.Tensor, torch.Tensor],
    fb: tuple[torch.nn.Module, torch.Tensor, torch.Tensor],
) -> list[dict[str, Any]]:
    if not rows:
        return []
    vecs: list[list[float]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Некорректная строка {doc_id}[{idx}]")
        if "ok" in row or "reason" in row:
            raise ValueError(f"В menu не должно быть меток ok/reason: {doc_id}[{idx}]")
        _, vec = _extract_features(row.get("features"), schema, f"{doc_id}[{idx}]")
        vecs.append(vec)

    v = torch.tensor(vecs, dtype=torch.float32)
    n, d = v.shape
    pairs = torch.cat(
        [
            v.unsqueeze(1).expand(n, n, d),
            v.unsqueeze(0).expand(n, n, d),
        ],
        dim=-1,
    )
    blind_grid = _forward_grid(*blind, pairs, _one_hot(None), f"{doc_id}.blind")
    fb_grids = {
        cat: _forward_grid(*fb, pairs, _one_hot(cat), f"{doc_id}.{cat}")
        for cat in CATEGORIES
    }
    return [
        {
            "first": i,
            "blind": blind_grid[i],
            "feedback": {cat: fb_grids[cat][i] for cat in CATEGORIES},
        }
        for i in range(n)
    ]


def compute_alternate(root: Path = DEFAULT_ROOT) -> dict[str, list[dict[str, Any]]]:
    root = Path(root)
    weights_path = root / "weights.pt"
    fit_path = root / "fit.json"
    scores_path = root / "scores.json"
    out_path = root / "alternate.json"
    _check_no_overwrite(out_path)
    for req in (weights_path, fit_path, scores_path):
        if not req.is_file():
            raise FileNotFoundError(f"Не найден файл: {req}")

    _configure_torch()
    payload = torch.load(weights_path, map_location="cpu", weights_only=True)
    fit = json.loads(fit_path.read_text(encoding="utf-8"))
    scores = json.loads(scores_path.read_text(encoding="utf-8"))
    schema: list[str] = list(payload["schema"])
    in_dim = 2 * len(schema) + len(CATEGORIES)
    blind = _restore_model(payload["blind"], in_dim)
    fb = _restore_model(payload["feedback"], in_dim)
    train_ids = set(fit.get("train_ids", []))
    train_keys = set(fit.get("train_keys", []))

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    alternate: dict[str, list[dict[str, Any]]] = {}
    for doc in _load_json_files(root / "menu"):
        doc_id, _, rows = _validate_house_header(
            doc, seen_ids, seen_keys, "menu", train_ids, train_keys,
        )
        if doc_id not in scores:
            raise ValueError(f"В scores.json отсутствует дом {doc_id}")
        entries = _compute_house(doc_id, rows, schema, blind, fb)
        _verify_against_scores(doc_id, entries, scores[doc_id])
        alternate[doc_id] = entries

    _atomic_write_json(out_path, alternate)
    return alternate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GF8.30 alternate first-action logits")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = parser.parse_args(argv)
    alternate = compute_alternate(args.root)
    print(json.dumps({"houses": len(alternate)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
