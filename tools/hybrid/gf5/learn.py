"""Обучение (dev) и формирование порядков (dev/test) моделей mlp1 и mlp2 для gf#782."""

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

import torch

from tools.hybrid.gf5.features import (
    CONFIG_PATH,
    GOALS,
    METHOD_FEATURES,
    METHODS,
    FeatureSet,
    Method,
    Split,
    extract_features,
    load_config,
    load_house_context,
)
from tools.hybrid.gf5.model import (
    DatasetTensors,
    TrainSplit,
    predict_ensemble,
    save_checkpoint,
    train_one_seed,
)

DEFAULT_INDEX = Path("outputs/index.json")
DEFAULT_ROWS = Path("outputs/rows")
DEFAULT_ACTIONS = Path("tools/hybrid/gf5/actions.json")
DEFAULT_OUT = Path("outputs")
EVAL_BUDGETS = (1, 3, 5)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def trial_gains(base: dict, trial: dict) -> tuple[float, tuple[float, float, float]]:
    if not trial["ok"]:
        return 0.0, (0.0, 0.0, 0.0)
    result = trial["result"]
    base_living = float(base["living"])
    trial_living = float(result["living"])
    if not (math.isfinite(base_living) and base_living > 0.0 and math.isfinite(trial_living)):
        raise ValueError(f"Invalid living lux values: base={base_living}, trial={trial_living}")
    l_cap = min(1.0, (trial_living - base_living) / base_living)
    base_rays = float(base["privateRays"])
    trial_rays = float(result["privateRays"])
    if not (math.isfinite(base_rays) and math.isfinite(trial_rays)):
        raise ValueError(f"Invalid privateRays values: base={base_rays}, trial={trial_rays}")
    p_val = 0.0 if base_rays <= 0.0 else (base_rays - trial_rays) / base_rays
    light = max(0.0, l_cap)
    privacy = max(0.0, p_val)
    balance = max(0.0, (l_cap + p_val) * 0.5)
    return 1.0, (light, privacy, balance)


def rank_actions(scores: list[float], action_ids: list[int]) -> list[int]:
    if len(scores) != len(action_ids):
        raise ValueError("Scores and action_ids length mismatch")
    pairs = []
    for score, aid in zip(scores, action_ids, strict=True):
        val = float(score)
        if not math.isfinite(val):
            raise ValueError(f"Non-finite predicted score: {val}")
        useful = val if val > 0.0 else 0.0
        pairs.append((-useful, int(aid)))
    pairs.sort()
    return [aid for _, aid in pairs]


def _filter_entries(index: list[dict], split: Split) -> list[dict]:
    return [entry for entry in index if entry["split"] == split.value]


def _build_feature_matrix(
    entries: list[dict],
    actions: list[dict],
    feature_set: FeatureSet,
    cfg: dict,
) -> torch.Tensor:
    rows: list[tuple[float, ...]] = []
    for entry in entries:
        ctx = load_house_context(Path(entry["dir"]), cfg)
        for action in actions:
            rows.append(extract_features(ctx, action, feature_set, cfg))
    return torch.tensor(rows, dtype=torch.float32)


def _load_targets(
    entries: list[dict],
    actions: list[dict],
    rows_dir: Path,
) -> tuple[torch.Tensor, torch.Tensor]:
    action_ids = [int(a["id"]) for a in actions]
    gains: list[tuple[float, float, float]] = []
    oks: list[float] = []
    for entry in entries:
        if entry["split"] == Split.TEST.value:
            raise ValueError("Refusing to load rows for test split")
        row_data = _load_json(rows_dir / f"{entry['id']}.json")
        base = row_data["base"]
        by_action = {int(t["action"]): t for t in row_data["trials"]}
        for aid in action_ids:
            if aid not in by_action:
                raise ValueError(f"Missing trial for house {entry['id']} action {aid}")
            ok_val, goal_gains = trial_gains(base, by_action[aid])
            oks.append(ok_val)
            gains.append(goal_gains)
    return (
        torch.tensor(gains, dtype=torch.float32),
        torch.tensor(oks, dtype=torch.float32),
    )


def _checkpoint_paths(out_dir: Path, method: Method, cfg: dict) -> list[Path]:
    models_dir = out_dir / "models"
    return [models_dir / f"{method.value}-seed{int(s)}.pt" for s in cfg["seeds"]]


def _policy_records(
    entries: list[dict],
    actions: list[dict],
    method: Method,
    preds: torch.Tensor,
) -> list[dict]:
    n_actions = len(actions)
    action_ids = [int(a["id"]) for a in actions]
    grid = preds.reshape(len(entries), n_actions, len(GOALS))
    records = []
    for house_idx, entry in enumerate(entries):
        for goal_idx, goal in enumerate(GOALS):
            scores = grid[house_idx, :, goal_idx].tolist()
            order = rank_actions(scores, action_ids)
            records.append(
                {
                    "id": entry["id"],
                    "goal": goal.value,
                    "method": method.value,
                    "order": order,
                }
            )
    return records


def _dev_budget_summary(
    entries: list[dict],
    actions: list[dict],
    y_gain: torch.Tensor,
    records: list[dict],
) -> dict:
    n_actions = len(actions)
    action_pos = {int(a["id"]): idx for idx, a in enumerate(actions)}
    house_pos = {entry["id"]: idx for idx, entry in enumerate(entries)}
    grid = y_gain.reshape(len(entries), n_actions, len(GOALS))
    summary: dict[str, dict[str, dict[str, float]]] = {}
    for goal_idx, goal in enumerate(GOALS):
        goal_recs = [r for r in records if r["goal"] == goal.value]
        goal_map: dict[str, dict[str, float]] = {}
        for k in EVAL_BUDGETS:
            vals = []
            for rec in goal_recs:
                h_idx = house_pos[rec["id"]]
                top_pos = [action_pos[aid] for aid in rec["order"][:k]]
                best = max(float(grid[h_idx, pos, goal_idx].item()) for pos in top_pos)
                vals.append(best)
            goal_map[f"k{k}"] = {"mean_gain": sum(vals) / max(1, len(vals))}
        summary[goal.value] = goal_map
    return summary


@dataclass(frozen=True)
class DevPaths:
    index: Path
    rows: Path
    actions: Path
    out: Path
    config: Path


def _train_method(
    method: Method,
    entries: tuple[list[dict], list[dict]],
    targets: tuple[tuple[torch.Tensor, torch.Tensor], tuple[torch.Tensor, torch.Tensor]],
    ctx_args: tuple[list[dict], Path, dict],
) -> tuple[list[dict], dict]:
    train_entries, dev_entries = entries
    (train_y, train_ok), (dev_y, dev_ok) = targets
    actions, out_dir, cfg = ctx_args
    fset = METHOD_FEATURES[method]
    x_train = _build_feature_matrix(train_entries, actions, fset, cfg)
    x_dev = _build_feature_matrix(dev_entries, actions, fset, cfg)
    splits = TrainSplit(
        train=DatasetTensors(x_train, train_y, train_ok),
        dev=DatasetTensors(x_dev, dev_y, dev_ok),
    )
    ckpts = _checkpoint_paths(out_dir, method, cfg)
    seed_runs = []
    for seed, ckpt_path in zip(cfg["seeds"], ckpts, strict=True):
        state = train_one_seed(method, splits, int(seed), cfg)
        save_checkpoint(state, ckpt_path)
        seed_runs.append(
            {
                "seed": int(seed),
                "best_epoch": state["best_epoch"],
                "best_dev_loss": state["best_dev_loss"],
                "train_loss": state["train_loss"],
                "checkpoint": str(ckpt_path),
            }
        )
    preds = predict_ensemble(method, ckpts, x_dev, cfg)
    recs = _policy_records(dev_entries, actions, method, preds)
    meta = {
        "feature_set": fset.value,
        "in_dim": int(x_train.shape[1]),
        "seeds": seed_runs,
        "dev_summary": _dev_budget_summary(dev_entries, actions, dev_y, recs),
    }
    return recs, meta


def run_dev(paths: DevPaths) -> dict:
    cfg = load_config(paths.config)
    index = _load_json(paths.index)
    actions = _load_json(paths.actions)
    train_entries = _filter_entries(index, Split.TRAIN)
    dev_entries = _filter_entries(index, Split.DEV)
    if not train_entries or not dev_entries:
        raise ValueError("Both train and dev splits must be non-empty")
    train_t = _load_targets(train_entries, actions, paths.rows)
    dev_t = _load_targets(dev_entries, actions, paths.rows)
    dev_policy: list[dict] = []
    methods_meta: dict[str, dict] = {}
    for method in METHODS:
        recs, m_meta = _train_method(
            method, (train_entries, dev_entries), (train_t, dev_t), (actions, paths.out, cfg)
        )
        dev_policy.extend(recs)
        methods_meta[method.value] = m_meta
    _write_json(paths.out / "dev-policy.json", dev_policy)
    meta = {
        "config_path": str(paths.config),
        "config_sha256": _sha256(paths.config),
        "actions_sha256": _sha256(paths.actions),
        "n_actions": len(actions),
        "n_train_houses": len(train_entries),
        "n_dev_houses": len(dev_entries),
        "config": cfg,
        "methods": methods_meta,
    }
    _write_json(paths.out / "learn-meta.json", meta)
    return meta


def run_test(
    index_path: Path,
    actions_path: Path,
    out_dir: Path,
    cfg_path: Path,
) -> list[dict]:
    cfg = load_config(cfg_path)
    index = _load_json(index_path)
    actions = _load_json(actions_path)
    test_entries = _filter_entries(index, Split.TEST)
    if not test_entries:
        raise ValueError("Test split is empty")
    policy: list[dict] = []
    for method in METHODS:
        fset = METHOD_FEATURES[method]
        ckpts = _checkpoint_paths(out_dir, method, cfg)
        for ckpt in ckpts:
            if not ckpt.exists():
                raise FileNotFoundError(f"Missing checkpoint: {ckpt}")
        x_test = _build_feature_matrix(test_entries, actions, fset, cfg)
        preds = predict_ensemble(method, ckpts, x_test, cfg)
        policy.extend(_policy_records(test_entries, actions, method, preds))
    _write_json(out_dir / "policy.json", policy)
    return policy


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GF5 learning and policy inference CLI")
    sub = parser.add_subparsers(dest="stage", required=True)
    dev_p = sub.add_parser("dev", help="Train mlp1/mlp2 on train+dev and emit dev-policy.json")
    dev_p.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    dev_p.add_argument("--rows", type=Path, default=DEFAULT_ROWS)
    dev_p.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    dev_p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    dev_p.add_argument("--config", type=Path, default=CONFIG_PATH)
    test_p = sub.add_parser("test", help="Infer policy.json on test without reading test rows")
    test_p.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    test_p.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    test_p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    test_p.add_argument("--config", type=Path, default=CONFIG_PATH)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    if args.stage == Split.DEV.value:
        run_dev(DevPaths(args.index, args.rows, args.actions, args.out, args.config))
        return
    if args.stage == Split.TEST.value:
        run_test(args.index, args.actions, args.out, args.config)
        return
    raise ValueError(f"Unknown stage: {args.stage}")


if __name__ == "__main__":
    main()
