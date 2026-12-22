"""Отчёт дополнительной диагностики мелких сдвигов (+5, −5, +10 см) на 48 домах GF7."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from tools.hybrid.gf7 import report, transfer

FINE_START = 1
FINE_END = 48
FINE_HOUSES = FINE_END - FINE_START + 1
FINE_JOBS = FINE_HOUSES * len(report.CORE_GOALS)
NON_BEDROOM_IDS = (0, 1, 2, 6, 7, 8)
FINE_SPECS = {
    3: ("Спальня (лучи): сдвиг +5 см", 0.05),
    4: ("Спальня (лучи): сдвиг −5 см", -0.05),
    5: ("Спальня (лучи): сдвиг +10 см", 0.10),
}
DELTA_EPS = 1e-6

DEFAULT_FINE_ROWS = Path("outputs/gf7/fine/rows")
DEFAULT_FINE_RESULTS = Path("outputs/gf7/fine/results.json")
DEFAULT_FINE_DATA = Path("outputs/gf7/web/fine/data.json")


@dataclass(frozen=True)
class FinePaths:
    jobs: Path = report.DEFAULT_JOBS
    gold: Path = report.DEFAULT_GOLD
    base_data: Path = transfer.DEFAULT_BASE_DATA
    main_rows: Path = report.DEFAULT_ROWS
    transfer_rows: Path = transfer.DEFAULT_TRANSFER_ROWS
    fine_rows: Path = DEFAULT_FINE_ROWS
    cards: Path = report.DEFAULT_CARDS
    results: Path = DEFAULT_FINE_RESULTS
    data: Path = DEFAULT_FINE_DATA


def _collect_opening_diffs(label: str, base_fixed: list, next_fixed: list) -> list[tuple]:
    if len(next_fixed) != len(base_fixed):
        raise ValueError(f"{label}: wall count changed")
    diffs = []
    for w_idx, (b_row, n_row) in enumerate(zip(base_fixed, next_fixed, strict=True)):
        if len(b_row) != len(n_row):
            raise ValueError(f"{label}: opening count changed on wall {w_idx}")
        diffs.extend(
            (b_op, n_op) for b_op, n_op in zip(b_row, n_row, strict=True) if b_op != n_op
        )
    return diffs


def _check_fine_shift_delta(hid: str, base_fixed: list, trial: dict, expected_delta: float) -> None:
    if not trial.get("ok"):
        return
    tag = f"{hid} trial {trial['id']}"
    diffs = _collect_opening_diffs(tag, base_fixed, trial["project"]["input"]["fixed"])
    if len(diffs) != 1:
        raise ValueError(f"{tag}: expected 1 shifted window, got {len(diffs)}")
    b_op, n_op = diffs[0]
    actual = float(n_op["u"]) - float(b_op["u"])
    if abs(actual - expected_delta) > DELTA_EPS:
        raise ValueError(f"{tag}: shift delta {actual:.6f} != {expected_delta:.6f}")
    if any(b_op.get(k) != n_op.get(k) for k in ("kind", "width", "b", "t")):
        raise ValueError(f"{tag}: unexpected change in window geometry")


def _validate_fine_row(hid: str, fine_row: dict, orig_row: dict) -> dict:
    report._validate_row(fine_row, hid)
    report._validate_row(orig_row, hid)
    if fine_row["base"] != orig_row["base"]:
        raise ValueError(f"{hid}: fine base differs from original base")
    for idx in NON_BEDROOM_IDS:
        if fine_row["trials"][idx] != orig_row["trials"][idx]:
            raise ValueError(f"{hid}: non-bedroom trial {idx} differs from original")
    base_fixed = fine_row["base"]["project"]["input"]["fixed"]
    for idx, (label, expected_delta) in FINE_SPECS.items():
        trial = fine_row["trials"][idx]
        if trial.get("label") != label:
            raise ValueError(f"{hid} trial {idx}: unexpected label {trial.get('label')!r}")
        _check_fine_shift_delta(hid, base_fixed, trial, expected_delta)
    return fine_row


def build_fine_report(paths: FinePaths) -> tuple[dict, dict]:
    """Строит fine/results.json и web/fine/data.json для всех 48 домов."""
    transfer_paths = transfer.TransferPaths(
        jobs=paths.jobs,
        gold=paths.gold,
        base_data=paths.base_data,
        rows=paths.transfer_rows,
        cards=paths.cards,
        results=paths.results,
        data=paths.data,
    )
    by_source = transfer._load_first_decisions(transfer_paths)
    by_method: dict[report.Method, list[dict]] = {m: [] for m in transfer.TRANSFER_METHODS}
    all9_rows: list[tuple[dict[report.Goal, float], bool]] = []
    houses_out: list[dict] = []

    for h_num in range(FINE_START, FINE_END + 1):
        hid = f"h{h_num:02d}"
        src_id = f"h{(h_num - 1) % 12 + 1:02d}"
        orig_dir = paths.main_rows if h_num <= 12 else paths.transfer_rows
        orig_row = report._load_json(orig_dir / f"{hid}.json")
        raw_fine = report._load_json(paths.fine_rows / f"{hid}.json")
        fine_row = _validate_fine_row(hid, raw_fine, orig_row)
        house_jobs, recs, all9_map = transfer._eval_house_methods(hid, fine_row, by_source[src_id])
        for method in transfer.TRANSFER_METHODS:
            by_method[method].extend(recs[method])
        all9_rows.append((all9_map, transfer._has_three_distinct_reachable(fine_row)))
        houses_out.append(
            {
                "id": hid,
                "title": report._load_card_title(paths.cards, hid),
                "base": {
                    "project": fine_row["base"]["project"],
                    "result": report._compact_result(fine_row["base"]["result"]),
                },
                "jobs": house_jobs,
            }
        )

    methods_summary = {}
    for m in transfer.TRANSFER_METHODS:
        item = report._summarize_method(m, by_method[m])
        item["label"] = transfer._method_label(m)
        methods_summary[m.value] = item

    first_demo = transfer._find_first_three_useful(by_method[report.Method.BLIND])
    three_count = methods_summary["blind"]["houses_three_useful"]
    demo_note = (
        f"три разных улучшения получены на {three_count} домах, первый дом — {first_demo}"
        if first_demo
        else "домов с тремя разными улучшениями при выборе цели Qwen нет"
    )
    summary_text = (
        "Отдельный дополнительный опыт с мелкими сдвигами спальни +5, −5, +10 см "
        f"на тех же {FINE_HOUSES} домах и тех же 36 просьбах без перепланирования. "
        f"Среднее улучшение: {transfer.BLIND_LABEL} {methods_summary['blind']['mean']:.2f}%, "
        f"универсальный {methods_summary['fixed']['mean']:.2f}%, "
        f"правила {methods_summary['keyword']['mean']:.2f}%, "
        f"эталон {methods_summary['oracle']['mean']:.2f}%. "
        f"Итог: {demo_note}."
    )
    results = {
        "panel": "fine",
        "houses_count": FINE_HOUSES,
        "jobs_count": FINE_JOBS,
        "methods": methods_summary,
        "all9": transfer._summarize_all9(all9_rows),
        "first_three_useful_blind": first_demo,
        "summary": summary_text,
    }
    web_data = {
        "panel": "fine",
        "summary": summary_text,
        "methods": [
            {
                "id": m.value,
                "label": transfer._method_label(m),
                "mean": methods_summary[m.value]["mean"],
                "improved": methods_summary[m.value]["improved"],
            }
            for m in transfer.TRANSFER_METHODS
        ],
        "houses": houses_out,
    }
    report._write_atomic(paths.results, results)
    report._write_atomic(paths.data, web_data)
    return results, web_data


def _parse_args(argv: list[str] | None = None) -> FinePaths:
    parser = argparse.ArgumentParser(description="GF7 fine-shift report (h01..h48)")
    parser.add_argument("--jobs", type=Path, default=report.DEFAULT_JOBS)
    parser.add_argument("--gold", type=Path, default=report.DEFAULT_GOLD)
    parser.add_argument("--base-data", type=Path, default=transfer.DEFAULT_BASE_DATA)
    parser.add_argument("--main-rows", type=Path, default=report.DEFAULT_ROWS)
    parser.add_argument("--transfer-rows", type=Path, default=transfer.DEFAULT_TRANSFER_ROWS)
    parser.add_argument("--fine-rows", type=Path, default=DEFAULT_FINE_ROWS)
    parser.add_argument("--cards", type=Path, default=report.DEFAULT_CARDS)
    parser.add_argument("--results", type=Path, default=DEFAULT_FINE_RESULTS)
    parser.add_argument("--data", type=Path, default=DEFAULT_FINE_DATA)
    ns = parser.parse_args(argv)
    return FinePaths(
        jobs=ns.jobs,
        gold=ns.gold,
        base_data=ns.base_data,
        main_rows=ns.main_rows,
        transfer_rows=ns.transfer_rows,
        fine_rows=ns.fine_rows,
        cards=ns.cards,
        results=ns.results,
        data=ns.data,
    )


def main(argv: list[str] | None = None) -> None:
    paths = _parse_args(argv)
    results, _ = build_fine_report(paths)
    print(results["summary"])


if __name__ == "__main__":
    main()
