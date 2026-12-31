"""Frozen runner for paired pilot #962 following docs/research/961.md."""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path
from typing import Any

ARCHIVE = Path("/root/dev/gen-facade/tmp/wt-lume-research")
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(ARCHIVE) in sys.path:
    sys.path.remove(str(ARCHIVE))
sys.path.insert(0, str(ARCHIVE))


class Method(StrEnum):
    V = "V"
    C = "C"
    G = "G"
    N = "N"
    S = "S"


PROTOCOL_PATH = REPO_ROOT / "docs/research/961.md"
ARCHIVE_SHA_LIST = REPO_ROOT / "docs/research/961-archive.sha256"
MODELS_DIR = REPO_ROOT / "tmp/selection/outputs/gf862/models"
EVIDENCE_PATH = ARCHIVE / "outputs/gf941/g8620024-v1/evidence.json"
FROZEN_DIR = ARCHIVE / "outputs/gf941-variable/frozen"
MANIFEST_PATH = FROZEN_DIR / "manifest.json"
MANIFEST_SHA_PATH = FROZEN_DIR / "manifest.sha256"
SEEDS_PATH = FROZEN_DIR / "seeds_table.json"
SEEDS_SHA_PATH = FROZEN_DIR / "seeds_table.sha256"

METHODS: tuple[Method, ...] = (Method.V, Method.C, Method.G, Method.N, Method.S)
COARSE_K_RANGE = range(16, 21)
SLOTS_PER_K = 6
EXPECTED_HOUSES = len(COARSE_K_RANGE) * SLOTS_PER_K
ATTEMPTS = (1, 2, 3, 4)
SEED_XOR = 962
WORKERS = 2
HEADER_CODE = 4
TIME_STAT_KEYS = ("time_one", "time_triple", "completed", "seconds")
TIME_ROW_KEYS = ("gen_s", "check_s")
WEIGHT_NAMES = ("ar", "box", "multi", "rest", "single")

_WORKER_MODEL: Any = None
_WORKER_LOAD_S: float = 0.0


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_json(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _emit_compact(data: dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def _verify_sha_pair(data_path: Path, sha_path: Path) -> str:
    expected = sha_path.read_text(encoding="utf-8").strip().split()[0]
    actual = _sha256_file(data_path)
    if actual != expected:
        raise RuntimeError(f"SHA mismatch for {data_path}: {actual} != {expected}")
    return actual


def _verify_archive_manifest() -> dict[str, str]:
    shas: dict[str, str] = {}
    for line in ARCHIVE_SHA_LIST.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected, rel = line.split(None, 1)
        target = ARCHIVE / rel.strip()
        if not target.is_file():
            raise RuntimeError(f"Missing archive dependency: {target}")
        actual = _sha256_file(target)
        if actual != expected:
            raise RuntimeError(f"Archive SHA mismatch for {rel}: {actual} != {expected}")
        shas[rel.strip()] = actual
    return shas


def _verify_weights() -> dict[str, str]:
    evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    expected_map = evidence["shas"]
    result: dict[str, str] = {}
    for name in WEIGHT_NAMES:
        rel = f"outputs/gf862/models/{name}.pt"
        path = MODELS_DIR / f"{name}.pt"
        if not path.is_file():
            raise RuntimeError(f"Missing model weight: {path}")
        actual = _sha256_file(path)
        if actual != expected_map[rel]:
            raise RuntimeError(f"Weight SHA mismatch for {name}.pt: {actual}")
        result[rel] = actual
    return result


def _collect_code_hashes() -> dict[str, str]:
    files = {
        "run.py": SCRIPT_DIR / "run.py",
        "methods.py": SCRIPT_DIR / "methods.py",
        "metrics.py": SCRIPT_DIR / "metrics.py",
        "protocol_961.md": PROTOCOL_PATH,
        "archive_sha_list": ARCHIVE_SHA_LIST,
    }
    hashes: dict[str, str] = {}
    for label, path in files.items():
        if not path.is_file():
            raise RuntimeError(f"Missing required file for freeze: {path}")
        hashes[label] = _sha256_file(path)
    return hashes


def _collect_external_hashes() -> dict[str, Any]:
    return {
        "manifest.json": _verify_sha_pair(MANIFEST_PATH, MANIFEST_SHA_PATH),
        "seeds_table.json": _verify_sha_pair(SEEDS_PATH, SEEDS_SHA_PATH),
        "evidence.json": _sha256_file(EVIDENCE_PATH),
        "weights": _verify_weights(),
        "archive_files": _verify_archive_manifest(),
    }


def select_houses(manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exclude last control house; take first 6 of each coarse_k in 16..20."""
    if len(manifest) < 2:
        raise RuntimeError("Manifest too short to exclude control house")
    pool = manifest[:-1]
    counts = {k: 0 for k in COARSE_K_RANGE}
    selected: list[dict[str, Any]] = []
    for house in pool:
        k = int(house["coarse_k"])
        if k in counts and counts[k] < SLOTS_PER_K:
            selected.append(house)
            counts[k] += 1
    if len(selected) != EXPECTED_HOUSES or any(v != SLOTS_PER_K for v in counts.values()):
        raise RuntimeError(f"Invalid house selection counts: {counts}")
    return selected


def select_seeds(
    houses: list[dict[str, Any]], seed_rows: list[dict[str, Any]]
) -> dict[str, list[int]]:
    """Return transformed seeds (raw ^ 962) for attempts 1..4 per house_id."""
    lookup: dict[tuple[str, int], int] = {}
    for row in seed_rows:
        key = (str(row["house_id"]), int(row["attempt"]))
        if key in lookup:
            raise RuntimeError(f"Duplicate seed entry: {key}")
        lookup[key] = int(row["seed"])
    result: dict[str, list[int]] = {}
    for house in houses:
        hid = str(house["id"])
        vals: list[int] = []
        for att in ATTEMPTS:
            raw = lookup.get((hid, att))
            if raw is None:
                raise RuntimeError(f"Missing seed for house={hid} attempt={att}")
            vals.append(raw ^ SEED_XOR)
        result[hid] = vals
    return result


def shifted_methods(house_idx: int) -> list[str]:
    shift = house_idx % len(METHODS)
    ordered = METHODS[shift:] + METHODS[:shift]
    return [m.value for m in ordered]


def _serialize_windows(wins: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for win in wins:
        if isinstance(win, dict):
            out.append(win)
        else:
            out.append({**asdict(win), "shape": win.shape.value})
    return out


def _span_indices(house: dict[str, Any]) -> list[int]:
    from tools.gf941.loader import DEFAULT_PILOT_ROOT, _ensure_pilot_on_path

    _ensure_pilot_on_path(DEFAULT_PILOT_ROOT)
    from tools.hybrid.gf862.core import drawing

    return [idx for idx, (_, _, sp) in enumerate(drawing.rows(house)) if sp is not None]


def check_cg_codes(
    c_tokens: list[list[int]], g_tokens: list[list[int]], span_idxs: list[int], label: str
) -> None:
    """Assert C and G share identical count codes (field 0) on non-header span rows."""
    if len(c_tokens) != len(g_tokens):
        raise RuntimeError(f"C/G token row count mismatch for {label}")
    for idx in span_idxs:
        if idx >= len(c_tokens):
            raise RuntimeError(f"Span index {idx} out of range for {label}")
        c_code = c_tokens[idx][0]
        g_code = g_tokens[idx][0]
        if c_code == HEADER_CODE or g_code == HEADER_CODE:
            raise RuntimeError(f"Unexpected header code at span row {idx} for {label}")
        if c_code != g_code:
            raise RuntimeError(f"C/G code mismatch for {label} row={idx}: {c_code} != {g_code}")


def _set_single_thread() -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    import torch

    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)


def _init_worker() -> None:
    global _WORKER_MODEL, _WORKER_LOAD_S
    _set_single_thread()
    import methods

    t0 = time.perf_counter()
    _WORKER_MODEL = methods.load()
    _WORKER_LOAD_S = time.perf_counter() - t0


def _run_method_for_house(
    model: Any, house: dict[str, Any], method: str, seeds: list[int]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import methods
    import metrics

    hid = str(house["id"])
    rows: list[dict[str, Any]] = []
    for att in ATTEMPTS:
        prefix = seeds[:att]
        t0 = time.perf_counter()
        tokens, wins, belts = methods.draw(model, house, method, prefix)
        gen_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        ev = metrics.evaluate(house, wins, belts)
        check_s = time.perf_counter() - t1
        rows.append(
            {
                "house_id": hid,
                "method": method,
                "attempt": att,
                "seed": prefix[-1],
                "tokens": tokens,
                "windows": _serialize_windows(wins),
                "belts": [float(b) for b in belts],
                "eval": ev,
                "gen_s": gen_s,
                "check_s": check_s,
            }
        )
    stat = dict(metrics.stats(rows))
    stat["house_id"] = hid
    stat["method"] = method
    return rows, stat


def _process_house(task: tuple[int, dict[str, Any], list[int]]) -> dict[str, Any]:
    house_idx, house, seeds = task
    hid = str(house["id"])
    order = shifted_methods(house_idx)
    house_rows: list[dict[str, Any]] = []
    house_stats: list[dict[str, Any]] = []
    by_method: dict[str, list[dict[str, Any]]] = {}
    for method in order:
        m_rows, m_stat = _run_method_for_house(_WORKER_MODEL, house, method, seeds)
        house_rows.extend(m_rows)
        house_stats.append(m_stat)
        by_method[method] = m_rows
    span_idxs = _span_indices(house)
    for att_idx in range(len(ATTEMPTS)):
        c_tok = by_method[Method.C.value][att_idx]["tokens"]
        g_tok = by_method[Method.G.value][att_idx]["tokens"]
        check_cg_codes(c_tok, g_tok, span_idxs, f"{hid}:a{att_idx + 1}")
    return {
        "house_idx": house_idx,
        "house_id": hid,
        "method_order": order,
        "rows": house_rows,
        "stats": house_stats,
        "prep_s": _WORKER_LOAD_S,
        "cg_checked": len(ATTEMPTS),
    }


def _verify_freeze(freeze: dict[str, Any]) -> None:
    if freeze["code_hashes"] != _collect_code_hashes():
        raise RuntimeError("Code hashes changed since --freeze")
    if freeze["external_hashes"] != _collect_external_hashes():
        raise RuntimeError("External dependency hashes changed since --freeze")


def _summarize_stats(stats: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for method in METHODS:
        m_stats = [s for s in stats if s["method"] == method.value]
        n = len(m_stats)
        one_n = sum(1 for s in m_stats if s["one"])
        triple_n = sum(1 for s in m_stats if s["triple"] is not None)
        time_one_n = sum(1 for s in m_stats if s["time_one"])
        time_triple_n = sum(1 for s in m_stats if s["time_triple"] is not None)
        secs = sum(float(s["seconds"]) for s in m_stats)
        summary[method.value] = {
            "houses": n,
            "one": one_n,
            "triple": triple_n,
            "time_one": time_one_n,
            "time_triple": time_triple_n,
            "unique_sum": sum(int(s["unique"]) for s in m_stats),
            "seconds_sum": round(secs, 6),
        }
    return summary


def _hardware_meta() -> dict[str, Any]:
    import torch

    return {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "workers": WORKERS,
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
        "mkl_num_threads": os.environ.get("MKL_NUM_THREADS"),
    }


def _strip_keys(rec: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {k: v for k, v in rec.items() if k not in keys}


def _compare_records(
    saved: list[dict[str, Any]], repeated: list[dict[str, Any]], drop_keys: tuple[str, ...]
) -> list[str]:
    if len(saved) != len(repeated):
        return [f"length mismatch: {len(saved)} != {len(repeated)}"]
    diffs: list[str] = []
    for idx, (a, b) in enumerate(zip(saved, repeated, strict=True)):
        if _strip_keys(a, drop_keys) != _strip_keys(b, drop_keys):
            diffs.append(f"idx={idx}: {a.get('method')} a={a.get('attempt')}")
    return diffs


def cmd_freeze(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    seed_rows = json.loads(SEEDS_PATH.read_text(encoding="utf-8"))
    houses = select_houses(manifest)
    seeds = select_seeds(houses, seed_rows)
    freeze = {
        "version": 1,
        "protocol": "docs/research/961.md",
        "archive": str(ARCHIVE),
        "code_hashes": _collect_code_hashes(),
        "external_hashes": _collect_external_hashes(),
        "houses": houses,
        "house_ids": [str(h["id"]) for h in houses],
        "seeds": seeds,
        "seed_xor": SEED_XOR,
        "attempts": list(ATTEMPTS),
        "methods": [m.value for m in METHODS],
        "method_orders": {str(h["id"]): shifted_methods(i) for i, h in enumerate(houses)},
        "inputs_sha256": _sha256_json({"houses": houses, "seeds": seeds}),
    }
    freeze_path = out_dir / "freeze.json"
    _write_json(freeze_path, freeze)
    _emit_compact(
        {
            "ok": True,
            "mode": "freeze",
            "out": str(out_dir),
            "houses": len(houses),
            "seed_rows": sum(len(v) for v in seeds.values()),
            "freeze_sha256": _sha256_file(freeze_path),
        }
    )
    return 0


def _collect_run_results(
    houses: list[dict[str, Any]], seeds: dict[str, list[int]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    tasks = [(i, h, seeds[str(h["id"])]) for i, h in enumerate(houses)]
    ctx = multiprocessing.get_context("spawn")
    all_rows: list[dict[str, Any]] = []
    all_stats: list[dict[str, Any]] = []
    prep_times: list[float] = []
    cg_checked = 0
    with ProcessPoolExecutor(max_workers=WORKERS, mp_context=ctx, initializer=_init_worker) as ex:
        for res in ex.map(_process_house, tasks):
            all_rows.extend(res["rows"])
            all_stats.extend(res["stats"])
            prep_times.append(float(res["prep_s"]))
            cg_checked += int(res["cg_checked"])
    all_rows.sort(key=lambda r: (str(r["house_id"]), str(r["method"]), int(r["attempt"])))
    all_stats.sort(key=lambda s: (str(s["house_id"]), str(s["method"])))
    extra = {"prep_s_max": max(prep_times, default=0.0), "cg_checked": cg_checked}
    return all_rows, all_stats, extra


def cmd_run(out_dir: Path) -> int:
    freeze_path = out_dir / "freeze.json"
    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    _verify_freeze(freeze)
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    t0 = time.perf_counter()
    rows, stats, extra = _collect_run_results(freeze["houses"], freeze["seeds"])
    wall_s = time.perf_counter() - t0
    expected_rows = len(freeze["houses"]) * len(METHODS) * len(ATTEMPTS)
    if len(rows) != expected_rows:
        raise RuntimeError(f"Incomplete rows: {len(rows)} != {expected_rows}")
    rows_path = out_dir / "rows.jsonl"
    with rows_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    _write_json(out_dir / "stats.json", stats)
    summary = _summarize_stats(stats)
    meta = {
        "version": 1,
        "freeze_sha256": _sha256_file(freeze_path),
        "protocol_sha256": freeze["code_hashes"]["protocol_961.md"],
        "hardware": _hardware_meta(),
        "wall_s": round(wall_s, 6),
        "prep_s": round(float(extra["prep_s_max"]), 6),
        "gen_s_sum": round(sum(float(r["gen_s"]) for r in rows), 6),
        "check_s_sum": round(sum(float(r["check_s"]) for r in rows), 6),
        "houses": len(freeze["houses"]),
        "rows": len(rows),
        "stats": len(stats),
        "cg_checked": extra["cg_checked"],
        "summary": summary,
    }
    _write_json(out_dir / "meta.json", meta)
    _emit_compact(
        {
            "ok": True,
            "mode": "run",
            "houses": meta["houses"],
            "rows": meta["rows"],
            "cg_checked": meta["cg_checked"],
            "wall_s": meta["wall_s"],
            "prep_s": meta["prep_s"],
            "summary": summary,
        }
    )
    return 0


def cmd_repeat(out_dir: Path) -> int:
    freeze = json.loads((out_dir / "freeze.json").read_text(encoding="utf-8"))
    _verify_freeze(freeze)
    first_house = freeze["houses"][0]
    first_id = str(first_house["id"])
    saved_rows = [
        json.loads(line)
        for line in (out_dir / "rows.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    saved_h_rows = sorted(
        (r for r in saved_rows if str(r["house_id"]) == first_id),
        key=lambda r: (str(r["method"]), int(r["attempt"])),
    )
    saved_stats = json.loads((out_dir / "stats.json").read_text(encoding="utf-8"))
    saved_h_stats = sorted(
        (s for s in saved_stats if str(s["house_id"]) == first_id),
        key=lambda s: str(s["method"]),
    )
    _init_worker()
    rep = _process_house((0, first_house, freeze["seeds"][first_id]))
    rep_rows = sorted(rep["rows"], key=lambda r: (str(r["method"]), int(r["attempt"])))
    rep_stats = sorted(rep["stats"], key=lambda s: str(s["method"]))
    row_diffs = _compare_records(saved_h_rows, rep_rows, TIME_ROW_KEYS)
    stat_diffs = _compare_records(saved_h_stats, rep_stats, TIME_STAT_KEYS)
    ok = not row_diffs and not stat_diffs
    _emit_compact(
        {
            "ok": ok,
            "mode": "repeat",
            "house_id": first_id,
            "rows_checked": len(rep_rows),
            "stats_checked": len(rep_stats),
            "row_diffs": row_diffs[:10],
            "stat_diffs": stat_diffs[:10],
        }
    )
    return 0 if ok else 1


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Runner for pilot #962")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--freeze", type=Path, metavar="OUT")
    group.add_argument("--run", type=Path, metavar="OUT")
    group.add_argument("--repeat", type=Path, metavar="OUT")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.freeze is not None:
        return cmd_freeze(args.freeze)
    if args.run is not None:
        return cmd_run(args.run)
    return cmd_repeat(args.repeat)


if __name__ == "__main__":
    raise SystemExit(main())
