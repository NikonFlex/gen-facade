"""Обучение (векторизованный minibatch) и батчевая загрузка Graph2DSL v0.3."""

import argparse
import json
import os
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import torch

from tools.hybrid.gf861.v3 import policy_dsl, policy_graph, policy_model

DEFAULT_TRAIN_DIR = Path("outputs/gf861-v3/train")
DEFAULT_CKPT = Path("outputs/gf861-v3/models/policy.pt")
DEFAULT_STATS = Path("outputs/gf861-v3/models/policy.stats.json")
TEMPERATURES = (0.35, 0.75, 1.0, 1.25)
PORTFOLIO_COUNT = 36


def _sample_weight(row: dict[str, Any]) -> float:
    if not row.get("ok"):
        return 0.0
    if row.get("full") and row.get("eligible"):
        return 3.0
    if row.get("eligible") and float(row.get("score", 0.0)) >= 0.5:
        return 1.5
    if row.get("eligible"):
        return 1.0
    return 0.25


def _load_houses(train_dir: Path, max_houses: int | None) -> list[dict[str, Any]]:
    files = sorted(train_dir.glob("*.json"))
    if max_houses is not None:
        files = files[:max_houses]
    houses = [json.loads(path.read_text(encoding="utf-8")) for path in files]
    if not houses:
        raise ValueError(f"No train house JSON files found in {train_dir}")
    return houses


def _op_to_action_key(op: dict[str, Any]) -> tuple[str, int, int, int, str]:
    kind = op["op"]
    if kind == "shift":
        act = "shift_neg" if float(op.get("dx", 0.0)) < 0 else "shift_pos"
    else:
        act = kind
    return (str(op["room"]), int(op["floor"]), int(op["wall"]), int(op["ordinal"]), act)


def _encode_op_steps(
    graph: dict[str, Any],
    base_windows: list[dict[str, Any]],
    ops: list[dict[str, Any]],
) -> list[tuple[int, list[bool]]]:
    state = policy_dsl.OpState.from_graph(graph)
    n_act = len(policy_dsl.OP_ACTIONS)
    index_by_key = {
        (bw["room"], bw["floor"], bw["wall"], bw["ordinal"], act): 1 + w_i * n_act + a_i
        for w_i, bw in enumerate(base_windows)
        for a_i, act in enumerate(policy_dsl.OP_ACTIONS)
    }
    steps: list[tuple[int, list[bool]]] = []
    for op in ops[: policy_dsl.MAX_OPS]:
        elig = state.eligible_map(base_windows)
        mask = [True] + [False] * (len(base_windows) * n_act)
        for key in elig:
            mask[index_by_key[key]] = True
        target_key = _op_to_action_key(op)
        cand = elig.get(target_key)
        if cand is None:
            break
        steps.append((index_by_key[target_key], mask))
        state.apply(cand)
    if len(steps) < policy_dsl.MAX_OPS:
        elig = state.eligible_map(base_windows)
        stop_mask = [True] + [False] * (len(base_windows) * n_act)
        for key in elig:
            stop_mask[index_by_key[key]] = True
        steps.append((0, stop_mask))
    return steps


def _build_example(
    graph: dict[str, Any],
    enc: dict[str, Any],
    finish_mask: list[bool],
    row: dict[str, Any],
    vocab: policy_dsl.Vocab,
) -> dict[str, Any] | None:
    weight = _sample_weight(row)
    if weight <= 0.0:
        return None
    dsl = row.get("dsl", {})
    if dsl.get("style") not in vocab.styles or dsl.get("roof") not in vocab.roofs:
        return None
    if dsl.get("material") not in vocab.materials or dsl.get("secondary") not in vocab.secondaries:
        return None
    if dsl.get("finish") not in vocab.finishes:
        return None
    intent = [float(x) for x in row.get("intent", [0.0] * 7)]
    niche = int(row.get("niche", 0))
    if len(intent) != 7 or niche < 0 or niche > 8:
        return None
    band_mask = policy_dsl.mask_band_template(vocab, graph, dsl["finish"])
    band_idx = policy_dsl.match_band_index(vocab, dsl.get("bands", []), dsl["secondary"])
    if not band_mask[band_idx]:
        band_idx = 0
    cat_masks = {f: [True] * vocab.field_size(f) for f in policy_dsl.CAT_FIELDS}
    cat_masks["finish"] = finish_mask
    cat_masks["order"] = policy_dsl.mask_order(vocab, dsl["roof"])
    cat_masks["bands"] = band_mask
    cat_targets = {
        "style": vocab.styles.index(dsl["style"]),
        "roof": vocab.roofs.index(dsl["roof"]),
        "material": vocab.materials.index(dsl["material"]),
        "secondary": vocab.secondaries.index(dsl["secondary"]),
        "finish": vocab.finishes.index(dsl["finish"]),
        "bands": band_idx,
        "decor": policy_dsl.match_decor_index(vocab, dsl.get("decor", [])),
        "composition": vocab.compositions.index(dsl["composition"]),
        "rhythm": vocab.rhythms.index(dsl["rhythm"]),
        "profile": vocab.profiles.index(dsl["profile"]),
        "order": vocab.orders.index(dsl["order"]),
    }
    op_steps = _encode_op_steps(graph, enc["windows"], dsl.get("ops", []))
    return {
        "enc": enc,
        "intent": torch.tensor(intent, dtype=torch.float32),
        "niche": niche,
        "weight": weight,
        "cat_targets": cat_targets,
        "cat_masks": cat_masks,
        "op_steps": op_steps,
    }


def _prepare_examples(
    houses: list[dict[str, Any]],
    vocab: policy_dsl.Vocab,
) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    for house in houses:
        graph = house["graph"]
        enc = policy_graph.encode_graph(graph)
        finish_mask = policy_dsl.mask_finish(vocab, graph)
        for row in house.get("rows", []):
            ex = _build_example(graph, enc, finish_mask, row, vocab)
            if ex is not None:
                examples.append(ex)
    if not examples:
        raise ValueError("No usable positive/ok training examples found")
    return examples


def collate_batch(examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Собирает padded-батч для одного векторизованного forward."""
    bsz = len(examples)
    r_max = max(ex["enc"]["room_feats"].shape[0] for ex in examples)
    w_max = max(ex["enc"]["win_feats"].shape[0] for ex in examples)
    s_max = max(len(ex["op_steps"]) for ex in examples)
    n_act = len(policy_dsl.OP_ACTIONS)
    op_dim = 1 + w_max * n_act

    room_feats = torch.zeros((bsz, r_max, policy_graph.ROOM_FEAT_DIM), dtype=torch.float32)
    room_pad = torch.ones((bsz, r_max), dtype=torch.bool)
    rel_bias = torch.zeros((bsz, r_max, r_max, policy_graph.REL_DIM), dtype=torch.float32)
    win_feats = torch.zeros((bsz, w_max, policy_graph.WIN_FEAT_DIM), dtype=torch.float32)
    win_room_idx = torch.zeros((bsz, w_max), dtype=torch.long)
    op_targets = torch.zeros((bsz, s_max), dtype=torch.long)
    op_masks = torch.zeros((bsz, s_max, op_dim), dtype=torch.bool)
    op_masks[:, :, 0] = True
    op_valid = torch.zeros((bsz, s_max), dtype=torch.bool)

    for b, ex in enumerate(examples):
        enc = ex["enc"]
        n_r = enc["room_feats"].shape[0]
        n_w = enc["win_feats"].shape[0]
        room_feats[b, :n_r] = enc["room_feats"]
        room_pad[b, :n_r] = False
        rel_bias[b, :n_r, :n_r] = enc["rel_bias"]
        if n_w > 0:
            win_feats[b, :n_w] = enc["win_feats"]
            win_room_idx[b, :n_w] = enc["win_room_idx"]
        for s, (target_idx, mask_list) in enumerate(ex["op_steps"]):
            op_targets[b, s] = target_idx
            op_masks[b, s, : len(mask_list)] = torch.tensor(mask_list, dtype=torch.bool)
            op_valid[b, s] = True

    return {
        "room_feats": room_feats,
        "room_pad": room_pad,
        "rel_bias": rel_bias,
        "global_feats": torch.stack([ex["enc"]["global_feats"] for ex in examples], dim=0),
        "intent": torch.stack([ex["intent"] for ex in examples], dim=0),
        "niche": torch.tensor([ex["niche"] for ex in examples], dtype=torch.long),
        "win_feats": win_feats,
        "win_room_idx": win_room_idx,
        "cat_targets": {
            f: torch.tensor([ex["cat_targets"][f] for ex in examples], dtype=torch.long)
            for f in policy_dsl.CAT_FIELDS
        },
        "cat_masks": {
            f: torch.tensor([ex["cat_masks"][f] for ex in examples], dtype=torch.bool)
            for f in policy_dsl.CAT_FIELDS
        },
        "op_targets": op_targets,
        "op_masks": op_masks,
        "op_valid": op_valid,
        "weights": torch.tensor([ex["weight"] for ex in examples], dtype=torch.float32),
    }


def _save_atomic_checkpoint(
    path: Path,
    model: policy_model.Graph2DSL,
    vocab: policy_dsl.Vocab,
    meta: dict[str, Any],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".pt.tmp")
    torch.save({"state_dict": model.state_dict(), "vocab": vocab.to_dict(), "meta": meta}, tmp)
    os.replace(tmp, path)


def _write_stats(path: Path, stats: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _shuffle_indices(n: int, generator: torch.Generator) -> list[int]:
    return torch.randperm(n, generator=generator).tolist()


def train_policy(args: argparse.Namespace) -> dict[str, Any]:
    torch.set_num_threads(max(1, int(args.threads)))
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    houses = _load_houses(Path(args.train_dir), args.max_houses)
    all_rows = [row for h in houses for row in h.get("rows", [])]
    vocab = policy_dsl.Vocab.from_rows(all_rows)
    examples = _prepare_examples(houses, vocab)
    model = policy_model.Graph2DSL(vocab)
    param_count = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.epochs))
    perm_rng = torch.Generator(device="cpu").manual_seed(int(args.seed))

    losses: list[float] = []
    start = time.perf_counter()
    ckpt_path = Path(args.out)
    stats_path = Path(args.stats)
    max_seconds = float(args.max_seconds) if args.max_seconds is not None else None
    batch_size = max(1, int(args.batch_size))
    full_eligible = sum(1 for r in all_rows if r.get("full") and r.get("eligible"))

    for epoch in range(1, args.epochs + 1):
        model.train()
        order = _shuffle_indices(len(examples), perm_rng)
        weighted_sum = 0.0
        weight_total = 0.0
        for offset in range(0, len(order), batch_size):
            batch_ex = [examples[i] for i in order[offset : offset + batch_size]]
            batch = collate_batch(batch_ex)
            optimizer.zero_grad()
            step_loss, scalar_loss = model.forward_batch(batch)
            step_loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            b_w = float(batch["weights"].sum().item())
            weighted_sum += scalar_loss * b_w
            weight_total += b_w
        scheduler.step()
        losses.append(round(weighted_sum / max(1e-8, weight_total), 6))
        elapsed = time.perf_counter() - start
        stats = {
            "seed": int(args.seed),
            "epochs_done": epoch,
            "epochs_target": int(args.epochs),
            "houses": len(houses),
            "examples": len(examples),
            "full_eligible": full_eligible,
            "params": param_count,
            "batch_size": batch_size,
            "decor_templates": len(vocab.decor_templates),
            "band_templates": len(vocab.band_templates),
            "losses": losses,
            "elapsed_seconds": round(elapsed, 3),
            "seconds_per_epoch": round(elapsed / epoch, 3),
            "threads": int(args.threads),
            "intent_masks": policy_dsl.EXPLICIT_INTENT_MASKS,
        }
        over_time = max_seconds is not None and elapsed >= max_seconds
        if epoch % max(1, int(args.checkpoint_every)) == 0 or epoch == args.epochs or over_time:
            _save_atomic_checkpoint(ckpt_path, model, vocab, stats)
            _write_stats(stats_path, stats)
        if over_time:
            break
    return json.loads(stats_path.read_text(encoding="utf-8"))


def _canonical_key(dsl: dict[str, Any]) -> str:
    return json.dumps(dsl, sort_keys=True, ensure_ascii=False)


def _dedup_fallback(
    model: policy_model.Graph2DSL,
    dsl: dict[str, Any],
    seen: set[str],
) -> dict[str, Any]:
    for style in model.vocab.styles:
        for profile in model.vocab.profiles:
            cand = {**dsl, "style": int(style), "profile": str(profile)}
            key = _canonical_key(cand)
            if key not in seen:
                seen.add(key)
                return cand
    return dsl


def load_policy(
    path: str | Path = DEFAULT_CKPT,
    *,
    max_ops: int = 1,
) -> Callable[[dict[str, Any], list[float], int], list[dict[str, Any]]]:
    """Загружает Graph2DSL и возвращает батчевую функцию (graph, intent, seed) -> list[36 DSL]."""
    torch.set_num_threads(1)
    payload = torch.load(Path(path), map_location="cpu", weights_only=True)
    vocab = policy_dsl.Vocab.from_dict(payload["vocab"])
    model = policy_model.Graph2DSL(vocab)
    model.load_state_dict(payload["state_dict"])
    model.eval()

    def predict(graph: dict[str, Any], intent: list[float], seed: int) -> list[dict[str, Any]]:
        torch.set_num_threads(1)
        if len(intent) != 7:
            raise ValueError(f"intent must have length 7, got {len(intent)}")
        intent_vec = [float(x) for x in intent]
        enc = policy_graph.encode_graph(graph)
        rng = torch.Generator(device="cpu").manual_seed(int(seed) & 0x7FFFFFFFFFFFFFFF)
        niches = [n for _ in range(4) for n in range(9)]
        temps = [TEMPERATURES[r] for r in range(4) for _ in range(9)]
        with torch.inference_mode():
            batch_out = model.sample_batch(
                graph,
                enc,
                intent_vec,
                niches,
                temps,
                rng,
                apply_intent_masks=True,
                max_ops=max_ops,
            )
            seen: set[str] = set()
            results: list[dict[str, Any]] = []
            for idx, dsl in enumerate(batch_out):
                key = _canonical_key(dsl)
                if key not in seen:
                    seen.add(key)
                    results.append(dsl)
                    continue
                chosen = None
                for attempt in range(8):
                    retry_t = min(2.0, temps[idx] + 0.2 * (attempt + 1))
                    alt = model.sample_batch(
                        graph,
                        enc,
                        intent_vec,
                        [niches[idx]],
                        [retry_t],
                        rng,
                        apply_intent_masks=True,
                        max_ops=max_ops,
                    )[0]
                    alt_key = _canonical_key(alt)
                    if alt_key not in seen:
                        seen.add(alt_key)
                        chosen = alt
                        break
                results.append(chosen if chosen is not None else _dedup_fallback(model, dsl, seen))
        if len(results) != PORTFOLIO_COUNT:
            raise RuntimeError(f"Expected {PORTFOLIO_COUNT} DSLs, got {len(results)}")
        return results

    return predict


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train Graph2DSL v0.3 policy on CPU")
    parser.add_argument("--train-dir", default=str(DEFAULT_TRAIN_DIR))
    parser.add_argument("--out", default=str(DEFAULT_CKPT))
    parser.add_argument("--stats", default=str(DEFAULT_STATS))
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-houses", type=int, default=None)
    parser.add_argument("--checkpoint-every", type=int, default=2)
    parser.add_argument("--max-seconds", type=float, default=None)
    parser.add_argument("--threads", type=int, default=1)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    stats = train_policy(args)
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
