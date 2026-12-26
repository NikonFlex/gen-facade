"""Воспроизводимый replay Блока 4 (gf#862) со строгими симметричными метриками без округления."""

import argparse
import hashlib
import json
import time
from enum import StrEnum
from pathlib import Path
from typing import Any

import torch

from .eval import (
    BATCH_SIZE,
    _f1,
    _stack_rows,
    _train_hybrid,
    _train_pure,
    default_nodes,
)
from .models import (
    TRAIN_SEED_HYBRID,
    TRAIN_SEED_PURE,
    count_parameters,
    set_single_thread,
)
from .override import evaluate_pair, make_paired_case
from .parser_data import DATA_SEED, VAL_SEED, build_splits, encode_example, normalize_text
from .rules import parse_text
from .schema import (
    STRUCT_FLAGS,
    NumberKind,
    NumericConstraint,
    OverrideKind,
    RefusalCode,
    RoomNode,
)

TOLERANCE_BY_KIND: dict[str, float] = {
    NumberKind.WIDTH_M.value: 0.01,
    NumberKind.HEIGHT_M.value: 0.01,
    NumberKind.SILL_M.value: 0.01,
    NumberKind.GAP_M.value: 0.01,
    NumberKind.PLINTH_M.value: 0.01,
    NumberKind.SPACING_MM.value: 1.0,
    NumberKind.LUX.value: 1.0,
    NumberKind.RAYS.value: 1.0,
}


class ParserMode(StrEnum):
    PURE = "pure_neural"
    HYBRID = "hybrid_binder"


def tolerance_for_kind(kind: str) -> float:
    if kind not in TOLERANCE_BY_KIND:
        raise ValueError(f"Unknown numeric constraint kind: {kind!r}")
    return TOLERANCE_BY_KIND[kind]


def _bounds_close(
    gold_lo: float | None,
    gold_hi: float | None,
    pred: NumericConstraint,
    tol: float,
) -> bool:
    lo_ok = (gold_lo is None and pred.min_val is None) or (
        gold_lo is not None and pred.min_val is not None and abs(pred.min_val - gold_lo) <= tol
    )
    hi_ok = (gold_hi is None and pred.max_val is None) or (
        gold_hi is not None and pred.max_val is not None and abs(pred.max_val - gold_hi) <= tol
    )
    return lo_ok and hi_ok


def match_typed_numbers(
    gold: list[dict[str, Any]],
    predicted: list[NumericConstraint],
) -> bool:
    """Строгое 1-к-1 совпадение типа, единицы и обеих границ с допуском по виду."""
    if len(predicted) != len(gold):
        return False
    used: set[int] = set()
    for g in gold:
        tol = tolerance_for_kind(str(g["kind"]))
        matched_idx: int | None = None
        for idx, pred in enumerate(predicted):
            if idx in used:
                continue
            if pred.kind.value != g["kind"] or pred.unit.value != g["unit"]:
                continue
            if _bounds_close(g["min"], g["max"], pred, tol):
                matched_idx = idx
                break
        if matched_idx is None:
            return False
        used.add(matched_idx)
    return True


def match_scalar_number(gold: list[dict[str, Any]], value: float) -> bool:
    """Строгая проверка скаляра: только 1 цель, обе заданные границы, допуск по виду."""
    if len(gold) != 1:
        return False
    g = gold[0]
    tol = tolerance_for_kind(str(g["kind"]))
    lo, hi = g["min"], g["max"]
    if lo is None and hi is None:
        return False
    lo_ok = lo is None or abs(value - float(lo)) <= tol
    hi_ok = hi is None or abs(value - float(hi)) <= tol
    return lo_ok and hi_ok


def is_exception_exact(
    flags_ok: bool,
    links_ok: bool,
    num_ok_eff: bool,
    refusal_ok: bool,
) -> bool:
    """Единый строгий критерий исключений: все флаги, связи, числа и отказ."""
    return flags_ok and links_ok and num_ok_eff and refusal_ok


def _gold_with_tolerances(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**g, "tolerance": tolerance_for_kind(str(g["kind"]))} for g in items]


def _predict_item(
    item: dict[str, Any],
    nodes: list[RoomNode],
    mode: ParserMode,
    model: Any,
) -> dict[str, Any]:
    feats = encode_example(item["text"], nodes)
    if mode is ParserMode.PURE:
        pf, pl, pn = model(feats["ngrams"], feats["chars"], feats["node_feats"])
        flags = [int(float(torch.sigmoid(v)) >= 0.5) for v in pf]
        refusal = RefusalCode.IMPOSSIBLE_SIZE.value if flags[7] else RefusalCode.NONE.value
        raw_val = float(pn.item())
        num_hit = match_scalar_number(item["numbers"], raw_val) if item["numbers"] else None
        num_ok_eff = True if num_hit is None else num_hit
        pred_nums: list[dict[str, Any]] = [
            {"kind": "untyped_scalar", "unit": None, "value": raw_val}
        ]
    else:
        spec = parse_text(item["text"])
        flags = spec.flag_vector()
        pl = model(feats["clause_ngrams"], feats["node_feats"])
        refusal = spec.refusal.value
        num_ok_eff = match_typed_numbers(item["numbers"], spec.numbers)
        num_hit = num_ok_eff if item["numbers"] else None
        pred_nums = [
            {"kind": n.kind.value, "unit": n.unit.value, "min": n.min_val, "max": n.max_val}
            for n in spec.numbers
        ]
    probs = torch.sigmoid(pl).tolist()
    pred_links = [nodes[i].node_id for i, p in enumerate(probs) if p >= 0.5]
    if not pred_links:
        pred_links = [nodes[int(torch.argmax(pl).item())].node_id]
    return {
        "flags": flags,
        "links": sorted(set(pred_links)),
        "refusal": refusal,
        "pred_numbers": pred_nums,
        "num_hit": num_hit,
        "num_ok_eff": num_ok_eff,
    }


def _eval_strict(
    items: list[dict[str, Any]],
    nodes: list[RoomNode],
    mode: ParserMode,
    model: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    counts = {
        "exact": 0,
        "links_exact": 0,
        "exc_ok": 0,
        "exc_tot": 0,
        "all_ok": 0,
        "ref_exact": 0,
        "num_ok": 0,
        "num_tot": 0,
        "tp_l": 0,
        "fp_l": 0,
        "fn_l": 0,
        "tp_r": 0,
        "fp_r": 0,
        "fn_r": 0,
    }
    raw_rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    model.eval()
    with torch.inference_mode():
        for item in items:
            pred = _predict_item(item, nodes, mode, model)
            gold_links = set(item["links"])
            pred_set = set(pred["links"])
            counts["tp_l"] += len(pred_set & gold_links)
            counts["fp_l"] += len(pred_set - gold_links)
            counts["fn_l"] += len(gold_links - pred_set)
            flags_ok = pred["flags"] == item["flags"]
            link_hit = pred_set == gold_links
            ref_hit = pred["refusal"] == item["refusal"]
            row_ok = flags_ok and link_hit and pred["num_ok_eff"] and ref_hit
            counts["exact"] += int(flags_ok)
            counts["links_exact"] += int(link_hit)
            counts["ref_exact"] += int(ref_hit)
            counts["all_ok"] += int(row_ok)
            if item["group"] == "exception_scope":
                counts["exc_tot"] += 1
                counts["exc_ok"] += int(
                    is_exception_exact(flags_ok, link_hit, pred["num_ok_eff"], ref_hit)
                )
            if item["numbers"]:
                counts["num_tot"] += 1
                counts["num_ok"] += int(bool(pred["num_hit"]))
            gold_ref = item["refusal"] != RefusalCode.NONE.value
            pred_ref = pred["refusal"] != RefusalCode.NONE.value
            counts["tp_r"] += int(gold_ref and pred_ref)
            counts["fp_r"] += int((not gold_ref) and pred_ref)
            counts["fn_r"] += int(gold_ref and (not pred_ref))
            raw_rows.append(
                {
                    "id": item["id"],
                    "group": item["group"],
                    "text": item["text"],
                    "flags_ok": flags_ok,
                    "links_ok": link_hit,
                    "num_ok": pred["num_hit"],
                    "num_ok_eff": pred["num_ok_eff"],
                    "refusal_ok": ref_hit,
                    "pred_flags": pred["flags"],
                    "gold_flags": item["flags"],
                    "pred_links": pred["links"],
                    "gold_links": sorted(gold_links),
                    "pred_numbers": pred["pred_numbers"],
                    "gold_numbers": _gold_with_tolerances(item["numbers"]),
                    "refusal": pred["refusal"],
                    "gold_refusal": item["refusal"],
                    "ok": row_ok,
                }
            )
    elapsed_s = time.perf_counter() - started
    n = len(items)
    summary = {
        "structure_exact": round(counts["exact"] / n, 4),
        "all_exact": round(counts["all_ok"] / n, 4),
        "links_f1": _f1(counts["tp_l"], counts["fp_l"], counts["fn_l"]),
        "links_exact": round(counts["links_exact"] / n, 4),
        "numeric_exact_tol": round(counts["num_ok"] / max(counts["num_tot"], 1), 4),
        "numeric_items": counts["num_tot"],
        "exception_exact": round(counts["exc_ok"] / max(counts["exc_tot"], 1), 4),
        "exception_items": counts["exc_tot"],
        "refusal_f1": _f1(counts["tp_r"], counts["fp_r"], counts["fn_r"]),
        "refusal_code_exact": round(counts["ref_exact"] / n, 4),
        "latency_ms_per_phrase": round(elapsed_s * 1000.0 / n, 3),
        "total_eval_seconds": elapsed_s,
        "param_count": count_parameters(model),
    }
    return summary, raw_rows


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _hash_texts(texts: list[str]) -> str:
    blob = json.dumps(texts, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(blob)


def _compare_predictions_with_v1(
    v1_rows: list[dict[str, Any]],
    new_rows: list[dict[str, Any]],
    mode: ParserMode,
) -> dict[str, Any]:
    flags_match = links_match = ref_match = nums_match = 0
    for old, new in zip(v1_rows, new_rows, strict=True):
        flags_match += int(old["pred_flags"] == new["pred_flags"])
        links_match += int(old["pred_links"] == new["pred_links"])
        ref_match += int(old["refusal"] == new["refusal"])
        if mode is ParserMode.PURE:
            old_num = old["pred_numbers"][0]
            new_num = round(float(new["pred_numbers"][0]["value"]), 3)
            nums_match += int(old_num == new_num)
        else:
            nums_match += int(old["pred_numbers"] == new["pred_numbers"])
    total = len(new_rows)
    return {
        "total": total,
        "flags_identical": flags_match,
        "links_identical": links_match,
        "refusal_identical": ref_match,
        "numbers_identical": nums_match,
        "all_identical": (
            flags_match == total
            and links_match == total
            and ref_match == total
            and nums_match == total
        ),
    }


def _write_replay_sha(out_dir: Path) -> Path:
    entries: list[str] = []
    for path in sorted(out_dir.iterdir()):
        if path.is_file() and path.name != "replay.sha256":
            entries.append(f"{_sha256_file(path)}  {path.name}")
    sha_path = out_dir / "replay.sha256"
    sha_path.write_text("\n".join(entries) + "\n", encoding="utf-8")
    return sha_path


def run_replay(
    stress_path: Path,
    v1_dir: Path,
    out_dir: Path,
    epochs: int = 14,
) -> dict[str, Any]:
    """Симметричный replay Блока 4 без смены весов/гиперпараметров в parser/replay."""
    set_single_thread()
    out_dir.mkdir(parents=True, exist_ok=True)
    stress_doc = json.loads(stress_path.read_text(encoding="utf-8"))
    nodes = default_nodes()
    train_rows, val_rows = build_splits(nodes)
    train_texts = [r.text for r in train_rows]
    val_texts = [r.text for r in val_rows]
    overlap = len({normalize_text(t) for t in train_texts} & {normalize_text(t) for t in val_texts})

    splits_payload = {
        "data_seed": DATA_SEED,
        "val_seed": VAL_SEED,
        "train_count": len(train_texts),
        "val_count": len(val_texts),
        "overlap_count": overlap,
        "train_texts_sha256": _hash_texts(train_texts),
        "val_texts_sha256": _hash_texts(val_texts),
        "train_texts": train_texts,
        "val_texts": val_texts,
    }
    (out_dir / "splits.json").write_text(
        json.dumps(splits_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    data = _stack_rows(train_rows, nodes)
    pure = _train_pure(data, epochs)
    hybrid = _train_hybrid(data, epochs)
    pure_ckpt = out_dir / "pure_neural.pt"
    hyb_ckpt = out_dir / "hybrid_binder.pt"
    torch.save(
        {
            "state_dict": pure.state_dict(),
            "seed": TRAIN_SEED_PURE,
            "epochs": epochs,
            "batch_size": BATCH_SIZE,
            "param_count": count_parameters(pure),
        },
        pure_ckpt,
    )
    torch.save(
        {
            "state_dict": hybrid.state_dict(),
            "seed": TRAIN_SEED_HYBRID,
            "epochs": epochs,
            "batch_size": BATCH_SIZE,
            "param_count": count_parameters(hybrid),
        },
        hyb_ckpt,
    )

    pure_sum, pure_raw = _eval_strict(stress_doc["items"], nodes, ParserMode.PURE, pure)
    hyb_sum, hyb_raw = _eval_strict(stress_doc["items"], nodes, ParserMode.HYBRID, hybrid)
    overrides = [evaluate_pair(make_paired_case(k)) for k in OverrideKind]
    v1_raw = json.loads((v1_dir / "raw.json").read_text(encoding="utf-8"))
    identity = {
        "pure_neural": _compare_predictions_with_v1(v1_raw["pure"], pure_raw, ParserMode.PURE),
        "hybrid_binder": _compare_predictions_with_v1(v1_raw["hybrid"], hyb_raw, ParserMode.HYBRID),
    }

    raw_payload = {
        "schema": "gf862-parser-replay-raw-v1",
        "precision": "unrounded_float64",
        "tolerances": TOLERANCE_BY_KIND,
        "pure": pure_raw,
        "hybrid": hyb_raw,
        "overrides": overrides,
    }
    (out_dir / "raw.json").write_text(
        json.dumps(raw_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    summary = {
        "schema": "gf862-parser-replay-summary-v1",
        "stress_sha256": _sha256_file(stress_path),
        "v1_raw_sha256": _sha256_file(v1_dir / "raw.json"),
        "v1_summary_sha256": _sha256_file(v1_dir / "summary.json"),
        "pure_pt_sha256": _sha256_file(pure_ckpt),
        "hybrid_pt_sha256": _sha256_file(hyb_ckpt),
        "train_texts_sha256": splits_payload["train_texts_sha256"],
        "val_texts_sha256": splits_payload["val_texts_sha256"],
        "train_count": splits_payload["train_count"],
        "val_count": splits_payload["val_count"],
        "count": len(stress_doc["items"]),
        "struct_flags": list(STRUCT_FLAGS),
        "tolerances": TOLERANCE_BY_KIND,
        "epochs": epochs,
        "batch_size": BATCH_SIZE,
        "seeds": {"pure": TRAIN_SEED_PURE, "hybrid": TRAIN_SEED_HYBRID},
        "prediction_identity_vs_v1": identity,
        "pure_neural": pure_sum,
        "hybrid_binder": hyb_sum,
        "override_pair_pass": all(bool(x["passed"]) for x in overrides),
        "overrides": overrides,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _write_replay_sha(out_dir)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stress", type=Path, required=True)
    parser.add_argument("--v1-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=14)
    args = parser.parse_args()
    print(
        json.dumps(
            run_replay(args.stress, args.v1_dir, args.out, args.epochs),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
