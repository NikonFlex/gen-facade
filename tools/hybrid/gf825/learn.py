from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from typing import Any

import torch
from torch import nn

SEED = 782
EPOCHS = 120
LR = 0.003
DEFAULT_ROOT = Path("outputs/gf825")


def _configure_torch() -> None:
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _extract_features(
    features: Any,
    schema: list[str] | None,
    label: str,
) -> tuple[list[str], list[float]]:
    if not isinstance(features, dict) or not features:
        raise ValueError(f"Схема features пуста или некорректна: {label}")
    keys = sorted(features.keys())
    if any(not isinstance(k, str) for k in keys):
        raise ValueError(f"Схема features содержит нестроковый ключ: {label}")
    if schema is not None and keys != schema:
        raise ValueError(f"Схема features не совпадает: {label}")
    values: list[float] = []
    for k in keys:
        v = features[k]
        if not _is_finite_number(v):
            raise ValueError(f"Неконечное значение признака {k}: {label}")
        values.append(float(v))
    return keys, values


def _load_json_files(folder: Path) -> list[dict[str, Any]]:
    if not folder.is_dir():
        raise FileNotFoundError(f"Каталог не найден: {folder}")
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ValueError(f"Нет JSON файлов в {folder}")
    docs: list[dict[str, Any]] = []
    for path in files:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            raise ValueError(f"Ожидается объект JSON: {path}")
        docs.append(doc)
    return docs


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _build_mlp(in_dim: int) -> nn.Module:
    return nn.Sequential(
        nn.Linear(in_dim, 32),
        nn.ReLU(),
        nn.Linear(32, 16),
        nn.ReLU(),
        nn.Linear(16, 1),
    )


def _check_no_overwrite(*paths: Path) -> None:
    for path in paths:
        if path.exists():
            raise FileExistsError(f"Файл уже существует: {path}")


def _validate_house_header(
    doc: dict[str, Any],
    seen_ids: set[str],
    seen_keys: set[str],
    split: str,
    blocked_ids: set[str] | None = None,
    blocked_keys: set[str] | None = None,
) -> tuple[str, str, list[Any]]:
    doc_id = doc.get("id")
    doc_key = doc.get("key")
    rows = doc.get("rows")
    if not isinstance(doc_id, str) or not doc_id:
        raise ValueError(f"Некорректный id дома в {split}")
    if not isinstance(doc_key, str) or not doc_key:
        raise ValueError(f"Некорректный key дома в {split}: {doc_id}")
    if doc_id in seen_ids:
        raise ValueError(f"Дубль id в {split}: {doc_id}")
    if doc_key in seen_keys:
        raise ValueError(f"Дубль key в {split}: {doc_key}")
    if blocked_ids is not None and doc_id in blocked_ids:
        raise ValueError(f"Пересечение id между train и {split}: {doc_id}")
    if blocked_keys is not None and doc_key in blocked_keys:
        raise ValueError(f"Пересечение key между train и {split}: {doc_key}")
    if not isinstance(rows, list):
        raise ValueError(f"Ожидается список rows: {doc_id}")
    seen_ids.add(doc_id)
    seen_keys.add(doc_key)
    return doc_id, doc_key, rows


def _load_train_data(
    docs: list[dict[str, Any]],
) -> tuple[list[str], list[list[float]], list[float], list[str], list[str]]:
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    schema: list[str] | None = None
    xs: list[list[float]] = []
    ys: list[float] = []
    for doc in docs:
        doc_id, _, rows = _validate_house_header(doc, seen_ids, seen_keys, "train")
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError(f"Некорректная строка {doc_id}[{idx}]")
            ok = row.get("ok")
            if not isinstance(ok, bool):
                raise ValueError(f"Метка ok должна быть bool: {doc_id}[{idx}]")
            schema, vec = _extract_features(
                row.get("features"),
                schema,
                f"{doc_id}[{idx}]",
            )
            xs.append(vec)
            ys.append(1.0 if ok else 0.0)
    if schema is None or not xs:
        raise ValueError("В train нет ни одной строки для обучения")
    return schema, xs, ys, sorted(seen_ids), sorted(seen_keys)


def _score_house(
    model: nn.Module,
    mean: torch.Tensor,
    std: torch.Tensor,
    schema: list[str],
    doc_id: str,
    rows: list[Any],
) -> list[float]:
    if not rows:
        return []
    xs: list[list[float]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Некорректная строка {doc_id}[{idx}]")
        _, vec = _extract_features(row.get("features"), schema, f"{doc_id}[{idx}]")
        xs.append(vec)
    x_norm = (torch.tensor(xs, dtype=torch.float32) - mean) / std
    with torch.no_grad():
        logits = model(x_norm).squeeze(1).tolist()
    if isinstance(logits, float):
        logits = [logits]
    if not all(math.isfinite(v) for v in logits):
        raise ValueError(f"Неконечные логиты для {doc_id}")
    return [float(v) for v in logits]


def train_dir(root: Path = DEFAULT_ROOT) -> dict[str, Any]:
    root = Path(root)
    weights_path = root / "weights.pt"
    fit_path = root / "fit.json"
    _check_no_overwrite(weights_path, fit_path)

    docs = _load_json_files(root / "train")
    schema, xs, ys, train_ids, train_keys = _load_train_data(docs)

    pos = sum(1 for y in ys if y == 1.0)
    neg = len(ys) - pos
    if pos == 0 or neg == 0:
        raise ValueError("В train должны быть оба класса (pos > 0 и neg > 0)")

    _configure_torch()
    x_raw = torch.tensor(xs, dtype=torch.float32)
    y_tensor = torch.tensor(ys, dtype=torch.float32).unsqueeze(1)
    mean = x_raw.mean(dim=0)
    std = x_raw.std(dim=0, unbiased=False)
    std = torch.where(std < 1e-8, torch.ones_like(std), std)
    x_norm = (x_raw - mean) / std

    model = _build_mlp(len(schema))
    criterion = nn.BCEWithLogitsLoss(
        pos_weight=torch.tensor([neg / pos], dtype=torch.float32),
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)

    model.train()
    for _ in range(EPOCHS):
        optimizer.zero_grad()
        loss = criterion(model(x_norm), y_tensor)
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        final_logits = model(x_norm)
        final_loss = float(criterion(final_logits, y_tensor).item())
        preds = (final_logits >= 0.0).to(torch.float32)
        accuracy = float((preds == y_tensor).to(torch.float32).mean().item())

    if not math.isfinite(final_loss) or not math.isfinite(accuracy):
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

    fit = {
        "counts": {"houses": len(docs), "rows": len(xs), "pos": pos, "neg": neg},
        "parameters": sum(p.numel() for p in model.parameters()),
        "accuracy": accuracy,
        "loss": final_loss,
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


def predict_dir(root: Path = DEFAULT_ROOT) -> dict[str, list[float]]:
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
    scores: dict[str, list[float]] = {}
    for doc in _load_json_files(root / "menu"):
        doc_id, _, rows = _validate_house_header(
            doc, seen_ids, seen_keys, "menu", train_ids, train_keys,
        )
        scores[doc_id] = _score_house(model, mean, std, schema, doc_id, rows)

    _atomic_write_json(scores_path, scores)
    return scores


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GF8.25 MLP train/predict")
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
