"""Запуск обучения/оценки Блока 4 (gf#862). Запускать только после фиксации протокола."""

import argparse
import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any

import torch
from torch import nn

from .models import (
    TRAIN_SEED_HYBRID,
    TRAIN_SEED_PURE,
    HybridBinder,
    PureNeuralParser,
    count_parameters,
    set_single_thread,
)
from .override import evaluate_pair, make_paired_case
from .parser_data import ParserExample, build_splits, encode_example
from .rules import parse_text
from .schema import STRUCT_FLAGS, OverrideKind, RefusalCode, RoomNode, RoomType, WallSide


def default_nodes() -> list[RoomNode]:
    return [
        RoomNode("living_front", RoomType.LIVING, WallSide.FRONT, 10.0),
        RoomNode("bed_back", RoomType.BEDROOM, WallSide.BACK, 8.0),
        RoomNode("kitchen_left", RoomType.KITCHEN, WallSide.LEFT, 6.0),
        RoomNode("bath_right", RoomType.BATH, WallSide.RIGHT, 4.0),
        RoomNode("entry_front", RoomType.ENTRY, WallSide.FRONT, 5.0),
        RoomNode("stair_right", RoomType.STAIR, WallSide.RIGHT, 4.0),
        RoomNode("wall_front", RoomType.ANY, WallSide.FRONT, 10.0),
        RoomNode("wall_back", RoomType.ANY, WallSide.BACK, 10.0),
        RoomNode("wall_left", RoomType.ANY, WallSide.LEFT, 8.0),
        RoomNode("wall_right", RoomType.ANY, WallSide.RIGHT, 8.0),
    ]


def _seed(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)


BATCH_SIZE = 64


def _stack_rows(
    train_rows: list[ParserExample],
    nodes: list[RoomNode],
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    encoded = [encode_example(r.text, nodes) for r in train_rows]
    ngrams = torch.stack([e["ngrams"] for e in encoded])
    chars = torch.stack([e["chars"] for e in encoded])
    node_feats = encoded[0]["node_feats"]
    flags = torch.tensor([r.flags for r in train_rows], dtype=torch.float32)
    links = torch.tensor([r.link_targets for r in train_rows], dtype=torch.float32)
    nums = torch.tensor([[r.primary_number] for r in train_rows], dtype=torch.float32)
    return ngrams, chars, node_feats, flags, links, nums


def _train_pure(
    data: tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor],
    epochs: int,
) -> PureNeuralParser:
    ngrams, chars, node_feats, flags, links, nums = data
    _seed(TRAIN_SEED_PURE)
    model = PureNeuralParser()
    opt = torch.optim.AdamW(model.parameters(), lr=3e-3, weight_decay=1e-2)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    for _ in range(epochs):
        perm = torch.randperm(ngrams.shape[0])
        model.train()
        for start in range(0, ngrams.shape[0], BATCH_SIZE):
            idx = perm[start : start + BATCH_SIZE]
            opt.zero_grad()
            pf, pl, pn = model(ngrams[idx], chars[idx], node_feats)
            lf = nn.functional.binary_cross_entropy_with_logits(pf, flags[idx])
            ll = nn.functional.binary_cross_entropy_with_logits(pl, links[idx])
            ln = nn.functional.smooth_l1_loss(pn, nums[idx])
            (lf + ll + 0.2 * ln).backward()
            opt.step()
        scheduler.step()
    return model


def _train_hybrid(
    data: tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor],
    epochs: int,
) -> HybridBinder:
    ngrams, _, node_feats, _, links, _ = data
    _seed(TRAIN_SEED_HYBRID)
    model = HybridBinder()
    opt = torch.optim.AdamW(model.parameters(), lr=3e-3, weight_decay=1e-2)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    for _ in range(epochs):
        perm = torch.randperm(ngrams.shape[0])
        model.train()
        for start in range(0, ngrams.shape[0], BATCH_SIZE):
            idx = perm[start : start + BATCH_SIZE]
            opt.zero_grad()
            logits = model(ngrams[idx], node_feats)
            loss = nn.functional.binary_cross_entropy_with_logits(logits, links[idx])
            loss.backward()
            opt.step()
        scheduler.step()
    return model


def _f1(tp: int, fp: int, fn: int) -> float:
    denom = 2 * tp + fp + fn
    return round((2 * tp / denom) if denom else 1.0, 4)


def _match_number(gold: dict[str, Any], numbers: list[Any]) -> bool:
    for n in numbers:
        if n.kind.value != gold["kind"]:
            continue
        lo_ok = (gold["min"] is None and n.min_val is None) or (
            gold["min"] is not None
            and n.min_val is not None
            and abs(n.min_val - gold["min"]) <= 0.011
        )
        hi_ok = (gold["max"] is None and n.max_val is None) or (
            gold["max"] is not None
            and n.max_val is not None
            and abs(n.max_val - gold["max"]) <= 0.011
        )
        if lo_ok and hi_ok:
            return True
    return False


def _render_cards_svg(title: str, rows: list[dict[str, Any]]) -> str:
    height = 70 + 78 * max(len(rows), 1)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="980" height="{height}" '
        f'viewBox="0 0 980 {height}">',
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
        f'<text x="20" y="34" font-family="sans-serif" font-size="18" '
        f'font-weight="700" fill="#0f172a">{title}</text>',
    ]
    for idx, row in enumerate(rows):
        y = 54 + idx * 78
        color = "#dcfce7" if row["ok"] else "#fee2e2"
        lines.append(
            f'<rect x="20" y="{y}" width="940" height="66" rx="8" fill="{color}" stroke="#cbd5e1"/>'
        )
        text = row["text"].replace("&", "&amp;").replace("<", "&lt;")[:95]
        lines.append(
            f'<text x="34" y="{y + 26}" font-family="sans-serif" font-size="13" fill="#0f172a">'
            f"{row['id']} [{row['group']}]: {text}</text>"
        )
        lines.append(
            f'<text x="34" y="{y + 50}" font-family="monospace" font-size="12" fill="#334155">'
            f"flags_ok={row['flags_ok']} links={row['pred_links']} gold={row['gold_links']} "
            f"refusal={row['refusal']}</text>"
        )
    lines.append("</svg>")
    return "\n".join(lines)


def _eval_method(
    items: list[dict[str, Any]],
    nodes: list[RoomNode],
    mode: str,
    model: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    exact = links_exact = exc_ok = exc_tot = all_ok = ref_exact = 0
    num_ok = num_tot = tp_l = fp_l = fn_l = tp_r = fp_r = fn_r = 0
    raw_rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    model.eval()
    with torch.inference_mode():
        for item in items:
            feats = encode_example(item["text"], nodes)
            if mode == "pure":
                pf, pl, pn = model(feats["ngrams"], feats["chars"], feats["node_feats"])
                flags = [int(float(torch.sigmoid(v)) >= 0.5) for v in pf]
                refusal_pred = (
                    RefusalCode.IMPOSSIBLE_SIZE.value if flags[7] else RefusalCode.NONE.value
                )
                num_hit = any(
                    abs(float(pn.item()) - float(g["min"] or g["max"] or 0.0)) <= 0.05
                    for g in item["numbers"]
                )
                pred_nums = [round(float(pn.item()), 3)]
            else:
                spec = parse_text(item["text"])
                flags = spec.flag_vector()
                pl = model(feats["clause_ngrams"], feats["node_feats"])
                refusal_pred = spec.refusal.value
                num_hit = all(_match_number(g, spec.numbers) for g in item["numbers"])
                pred_nums = [
                    {"kind": n.kind.value, "unit": n.unit.value, "min": n.min_val, "max": n.max_val}
                    for n in spec.numbers
                ]
            probs = torch.sigmoid(pl).tolist()
            pred_links = [nodes[i].node_id for i, p in enumerate(probs) if p >= 0.5]
            if not pred_links:
                pred_links = [nodes[int(torch.argmax(pl).item())].node_id]
            gold_links = set(item["links"])
            pred_set = set(pred_links)
            tp_l += len(pred_set & gold_links)
            fp_l += len(pred_set - gold_links)
            fn_l += len(gold_links - pred_set)
            flags_ok = flags == item["flags"]
            link_hit = pred_set == gold_links
            ref_hit = refusal_pred == item["refusal"]
            exact += int(flags_ok)
            links_exact += int(link_hit)
            ref_exact += int(ref_hit)
            if item["group"] == "exception_scope":
                exc_tot += 1
                exc_ok += int(flags[0] == 1 and flags[1] == 1 and link_hit)
            if item["numbers"]:
                num_tot += 1
                num_ok += int(num_hit)
            gold_ref = item["refusal"] != RefusalCode.NONE.value
            pred_ref = refusal_pred != RefusalCode.NONE.value
            tp_r += int(gold_ref and pred_ref)
            fp_r += int((not gold_ref) and pred_ref)
            fn_r += int(gold_ref and (not pred_ref))
            row_ok = flags_ok and link_hit and (not item["numbers"] or num_hit) and ref_hit
            all_ok += int(row_ok)
            raw_rows.append(
                {
                    "id": item["id"],
                    "group": item["group"],
                    "text": item["text"],
                    "flags_ok": flags_ok,
                    "links_ok": link_hit,
                    "num_ok": (num_hit if item["numbers"] else None),
                    "refusal_ok": ref_hit,
                    "pred_flags": flags,
                    "gold_flags": item["flags"],
                    "pred_links": sorted(pred_set),
                    "gold_links": sorted(gold_links),
                    "pred_numbers": pred_nums,
                    "gold_numbers": item["numbers"],
                    "refusal": refusal_pred,
                    "gold_refusal": item["refusal"],
                    "ok": row_ok,
                }
            )
    ms = round((time.perf_counter() - started) * 1000.0 / len(items), 3)
    summary = {
        "structure_exact": round(exact / len(items), 4),
        "all_exact": round(all_ok / len(items), 4),
        "links_f1": _f1(tp_l, fp_l, fn_l),
        "links_exact": round(links_exact / len(items), 4),
        "numeric_exact_tol": round(num_ok / max(num_tot, 1), 4),
        "numeric_items": num_tot,
        "exception_exact": round(exc_ok / max(exc_tot, 1), 4),
        "refusal_f1": _f1(tp_r, fp_r, fn_r),
        "refusal_code_exact": round(ref_exact / len(items), 4),
        "latency_ms_per_phrase": ms,
        "param_count": count_parameters(model),
    }
    return summary, raw_rows


def run(stress_path: Path, out_dir: Path, epochs: int = 14) -> dict[str, Any]:
    set_single_thread()
    out_dir.mkdir(parents=True, exist_ok=True)
    stress_doc = json.loads(stress_path.read_text(encoding="utf-8"))
    nodes = default_nodes()
    train_rows, _ = build_splits(nodes)
    data = _stack_rows(train_rows, nodes)
    pure = _train_pure(data, epochs)
    hybrid = _train_hybrid(data, epochs)
    pure_sum, pure_raw = _eval_method(stress_doc["items"], nodes, "pure", pure)
    hyb_sum, hyb_raw = _eval_method(stress_doc["items"], nodes, "hybrid", hybrid)
    overrides = [evaluate_pair(make_paired_case(k)) for k in OverrideKind]
    summary = {
        "stress_sha256": hashlib.sha256(stress_path.read_bytes()).hexdigest(),
        "count": len(stress_doc["items"]),
        "struct_flags": list(STRUCT_FLAGS),
        "seeds": {"pure": TRAIN_SEED_PURE, "hybrid": TRAIN_SEED_HYBRID},
        "pure_neural": pure_sum,
        "hybrid_binder": hyb_sum,
        "override_pair_pass": all(bool(x["passed"]) for x in overrides),
        "overrides": overrides,
    }
    (out_dir / "raw.json").write_text(
        json.dumps(
            {"pure": pure_raw, "hybrid": hyb_raw, "overrides": overrides},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    best_rows = [r for r in hyb_raw if r["ok"]][:6]
    fail_rows = [r for r in hyb_raw if not r["ok"]][:6]
    (out_dir / "best.svg").write_text(
        _render_cards_svg("gf#862 Parser Best (Hybrid)", best_rows), encoding="utf-8"
    )
    (out_dir / "failures.svg").write_text(
        _render_cards_svg("gf#862 Parser Failures (Hybrid)", fail_rows), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stress", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=14)
    args = parser.parse_args()
    print(json.dumps(run(args.stress, args.out, args.epochs), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
