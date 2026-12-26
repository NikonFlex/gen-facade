"""Обучение условного CEGAR-Inpainter строго на train-данных (gf#863 Блок 4)."""

import copy
import hashlib
import json
import time
from pathlib import Path
from typing import Any

import numpy
import torch
from torch.nn import functional

from tools.hybrid.gf862.core import drawing, inputs, net, repair, targets, verifier

from .counterexample import CEGAR_DIM, build_counterexample
from .model import CegarNetwork

TRAIN_SEED = 863401
EPOCHS = 16
BATCH_SIZE = 32
LR_BACKBONE = 5e-4
LR_ADAPTER = 2e-3
WEIGHT_DECAY = 1e-2

GF862_ROOT = Path("outputs/gf862")
OUT_DIR = Path("outputs/gf863/cegar")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inject_span_defect(
    toks: list[list[int]],
    span_rows: list[int],
    rng: numpy.random.Generator,
    kind: int,
) -> bool:
    cands = [r for r in span_rows if (toks[r][0] > 0 if kind in (0, 2) else toks[r][0] in (1, 2))]
    if not cands:
        return False
    r = int(rng.choice(cands))
    if kind == 0:
        toks[r] = [0] + [-1] * 11
    elif kind == 2:
        cur = toks[r][10] if toks[r][10] >= 0 else 2
        toks[r][10] = 0 if cur >= 2 else 4
        if toks[r][0] == 2 and toks[r][11] >= 0:
            toks[r][11] = toks[r][10]
    elif kind == 3:
        delta = int(rng.choice([-8, -6, 6, 8]))
        toks[r][2] = max(0, min(20, toks[r][2] + delta))
    elif toks[r][0] == 1:
        toks[r][4] = min(16, toks[r][4] + 6)
    else:
        toks[r][1] = toks[r][2] = toks[r][3] = 0
    return True


def _damage_for_training(
    plan: dict[str, Any],
    clean_tokens: list[list[int]],
    rng: numpy.random.Generator,
    kind: int,
) -> list[list[int]] | None:
    toks = copy.deepcopy(clean_tokens)
    n_headers = len(plan["walls"])
    span_rows = list(range(n_headers, len(toks)))
    if not span_rows:
        return None
    if kind == 1:
        h = int(rng.integers(n_headers))
        delta = int(rng.choice([-4, -3, 3, 4]))
        toks[h][2] = max(0, min(8, toks[h][2] + delta))
    elif not _inject_span_defect(toks, span_rows, rng, kind):
        return None
    walls = drawing.decode(plan, toks, "multi")
    metrics = verifier.verify(plan, walls)
    if metrics["full"] or not repair.causes({"metrics": metrics}):
        return None
    return toks


def _collect_adapt_pairs(
    adapt_plans: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    items: list[dict[str, Any]] = []
    manifest_rows: list[dict[str, Any]] = []
    for i, plan in enumerate(adapt_plans):
        if plan.get("split") != inputs.TRAIN:
            raise ValueError(f"Refusing non-train adapt plan: {plan.get('id')}")
        raw_path = GF862_ROOT / "raw" / "adapt" / f"{i:03}.json"
        rec = json.loads(raw_path.read_text(encoding="utf-8"))
        samples = rec["samples"]
        fulls = [j for j, s in enumerate(samples) if s["metrics"]["full"]]
        if not fulls:
            continue
        for j, failed in enumerate(samples):
            if failed["metrics"]["full"]:
                continue
            cause = repair.causes(failed)
            if not cause:
                continue
            # Pick valid target draft from the SAME plan minimizing Hamming diff outside cause.
            best_t = min(
                fulls,
                key=lambda k: sum(
                    failed["tokens"][r] != samples[k]["tokens"][r]
                    for r in range(len(failed["tokens"]))
                    if r not in cause
                ),
            )
            cvec = build_counterexample(plan, failed["walls"], failed["metrics"], cause)
            items.append(
                {
                    "plan": plan,
                    "niche": j,
                    "input_tokens": failed["tokens"],
                    "target_tokens": samples[best_t]["tokens"],
                    "mask": cause,
                    "cegar": cvec,
                }
            )
            manifest_rows.append(
                {
                    "source": "resplan_adapt_train",
                    "plan_id": plan["id"],
                    "raw_file": str(raw_path),
                    "raw_sha256": _sha256_file(raw_path),
                    "failed_idx": j,
                    "target_idx": best_t,
                    "cause_len": len(cause),
                    "codes": sorted({e["code"] for e in failed["metrics"]["errors"]}),
                }
            )
    return items, manifest_rows


def _collect_base_pairs(
    base_plans: list[dict[str, Any]],
    rng: numpy.random.Generator,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    items: list[dict[str, Any]] = []
    manifest_rows: list[dict[str, Any]] = []
    for plan in base_plans:
        is_fresh = plan.get("source") == "fresh" and plan.get("split") is None
        if plan.get("split") != inputs.TRAIN and not is_fresh:
            raise ValueError(f"Refusing non-train base plan: {plan.get('id')}")
    corpus, _ = targets.corpus(base_plans, False)
    for idx, (plan, niche, clean_tokens) in enumerate(corpus):
        clean_walls = drawing.decode(plan, clean_tokens, "multi")
        if not verifier.verify(plan, clean_walls)["full"]:
            continue
        for kind in range(5):
            if plan["source"] == "fresh" and idx % 3 != 0 and kind >= 2:
                continue
            damaged = _damage_for_training(plan, clean_tokens, rng, kind)
            if damaged is None:
                continue
            walls = drawing.decode(plan, damaged, "multi")
            metrics = verifier.verify(plan, walls)
            cause = repair.causes({"metrics": metrics})
            cvec = build_counterexample(plan, walls, metrics, cause)
            items.append(
                {
                    "plan": plan,
                    "niche": niche,
                    "input_tokens": damaged,
                    "target_tokens": clean_tokens,
                    "mask": cause,
                    "cegar": cvec,
                }
            )
            manifest_rows.append(
                {
                    "source": f"base_synth_{plan['source']}",
                    "plan_id": plan["id"],
                    "niche": niche,
                    "inject_kind": kind,
                    "cause_len": len(cause),
                    "codes": sorted({e["code"] for e in metrics["errors"]}),
                }
            )
    return items, manifest_rows


def _batch_loss(model: CegarNetwork, batch_items: list[dict[str, Any]]) -> torch.Tensor:
    packed = net.pack([(it["plan"], it["niche"]) for it in batch_items])
    bsz, n_rows = packed.wall.shape
    x = torch.full((bsz, n_rows, net.FIELDS), -1)
    y = torch.full((bsz, n_rows, net.FIELDS), -1)
    mask = torch.zeros((bsz, n_rows, net.FIELDS), dtype=torch.bool)
    cegar = torch.zeros((bsz, n_rows, CEGAR_DIM), dtype=torch.float32)
    for k, it in enumerate(batch_items):
        rows_n = len(it["input_tokens"])
        x[k, :rows_n] = torch.tensor(it["input_tokens"], dtype=torch.long)
        y[k, :rows_n] = torch.tensor(it["target_tokens"], dtype=torch.long)
        x[k, it["mask"]] = -2
        mask[k, it["mask"]] = True
        cegar[k, :rows_n] = torch.tensor(it["cegar"], dtype=torch.float32)
    limits = net.limits(packed, False)
    logits = model(packed, x, cegar).masked_fill(
        torch.arange(net.VOCAB) > limits.unsqueeze(-1), -1.0e5
    )
    scored = mask & (y >= 0) & (y <= limits)
    if not scored.any():
        return logits.sum() * 0.0
    return functional.cross_entropy(logits[scored], y[scored])


def train_cegar(out_dir: Path = OUT_DIR, epochs: int = EPOCHS) -> dict[str, Any]:
    """Обучает CegarNetwork строго на ResPlan/train + base/train и фиксирует веса до val."""
    torch.set_num_threads(1)
    torch.manual_seed(TRAIN_SEED)
    rng = numpy.random.default_rng(TRAIN_SEED)
    out_dir.mkdir(parents=True, exist_ok=True)

    adapt_path = GF862_ROOT / "data" / "adapt.json"
    base_path = GF862_ROOT / "data" / "base.json"
    multi_path = GF862_ROOT / "models" / "multi.pt"
    adapt_plans = json.loads(adapt_path.read_text(encoding="utf-8"))
    base_plans = json.loads(base_path.read_text(encoding="utf-8"))

    adapt_items, adapt_meta = _collect_adapt_pairs(adapt_plans)
    base_items, base_meta = _collect_base_pairs(base_plans, rng)
    all_items = adapt_items + base_items
    if not all_items:
        raise ValueError("Empty CEGAR training pool")

    manifest = {
        "schema": "gf863-cegar-train-manifest-v1",
        "seed": TRAIN_SEED,
        "epochs": epochs,
        "batch_size": BATCH_SIZE,
        "lr_backbone": LR_BACKBONE,
        "lr_adapter": LR_ADAPTER,
        "multi_pt_sha256": _sha256_file(multi_path),
        "adapt_json_sha256": _sha256_file(adapt_path),
        "base_json_sha256": _sha256_file(base_path),
        "adapt_plan_ids": sorted({p["id"] for p in adapt_plans}),
        "base_plan_ids": sorted({p["id"] for p in base_plans}),
        "natural_adapt_pairs": len(adapt_items),
        "base_synthetic_pairs": len(base_items),
        "total_pairs": len(all_items),
        "pairs": adapt_meta + base_meta,
    }
    manifest_path = out_dir / "train_manifest.json"
    inputs.store(manifest_path, manifest)
    (out_dir / "train_manifest.sha256").write_text(
        f"{_sha256_file(manifest_path)}  {manifest_path.name}\n", encoding="utf-8"
    )

    model = CegarNetwork(CEGAR_DIM)
    model.load_multi_backbone(multi_path)
    opt = torch.optim.AdamW(
        [
            {"params": model.base.parameters(), "lr": LR_BACKBONE},
            {"params": model.cegar_proj.parameters(), "lr": LR_ADAPTER},
        ],
        weight_decay=WEIGHT_DECAY,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs, eta_min=5e-5)

    started = time.monotonic()
    logs: list[dict[str, Any]] = []
    for ep in range(1, epochs + 1):
        ep_start = time.monotonic()
        model.train()
        order = rng.permutation(len(all_items))
        total_loss = 0.0
        for s in range(0, len(order), BATCH_SIZE):
            batch = [all_items[int(i)] for i in order[s : s + BATCH_SIZE]]
            opt.zero_grad(set_to_none=True)
            loss = _batch_loss(model, batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total_loss += float(loss.item()) * len(batch)
        sched.step()
        row = {
            "epoch": ep,
            "loss": round(total_loss / len(all_items), 5),
            "elapsed": round(time.monotonic() - ep_start, 3),
        }
        logs.append(row)
        print("cegar-train", row, flush=True)

    train_seconds = time.monotonic() - started
    ckpt_path = out_dir / "cegar_model.pt"
    torch.save(
        {
            "state_dict": model.state_dict(),
            "seed": TRAIN_SEED,
            "epochs": epochs,
            "train_seconds": train_seconds,
            "logs": logs,
            "train_manifest_sha256": _sha256_file(manifest_path),
        },
        ckpt_path,
    )
    ckpt_sha = _sha256_file(ckpt_path)
    (out_dir / "cegar_model.sha256").write_text(f"{ckpt_sha}  {ckpt_path.name}\n", encoding="utf-8")
    return {
        "model_sha256": ckpt_sha,
        "train_manifest_sha256": _sha256_file(manifest_path),
        "train_seconds": round(train_seconds, 3),
        "total_pairs": len(all_items),
        "natural_adapt_pairs": len(adapt_items),
        "base_synthetic_pairs": len(base_items),
        "last_epoch": logs[-1],
    }


if __name__ == "__main__":
    print(json.dumps(train_cegar(), ensure_ascii=False, indent=2))
