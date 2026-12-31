"""Reproducible summary report generator for pilot #962 (no pandas)."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Any

METHODS = ("V", "C", "G", "N", "S")
WIN_DELTA = 3
LOSS_DELTA = -3
TIME_LIMIT_S = 0.50
MAX_EXAMPLES = 3
CSV_FIELDS = (
    "house_id",
    "method",
    "one",
    "triple",
    "unique",
    "time_one",
    "time_triple",
    "completed",
    "gen_s",
    "check_s",
    "seconds",
    "ok_attempts",
    "fail_reasons",
)


class Verdict(StrEnum):
    """Decision label per docs/research/961.md pilot thresholds."""

    WIN = "успех"
    LOSS = "проигрыш"
    INCONCLUSIVE = "неопределённо"


PAIRS: tuple[tuple[str, str, str, str], ...] = (
    ("H1", "G", "C", "Замена геометрии C при сохранении класса"),
    ("H2", "G", "V", "Выбор класса C при декодировании V"),
    ("H3", "N", "V", "Запрет 0 на целевых участках при наличии альтернатив"),
    ("H4", "S", "V", "Выбор без замены между попытками"),
)


def _read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"Missing required input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing required input: {path}")
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _fmt_rate(num: int, den: int) -> str:
    if den == 0:
        return "0/0 (н/д)"
    return f"{num}/{den} ({100.0 * num / den:.1f}%)"


def _fmt_cost(total_s: float, successes: int) -> str:
    if successes <= 0:
        return "н/д"
    return f"{total_s / successes:.3f} с"


def _reason_code(reason: str) -> str:
    return str(reason).split(":", 1)[0]


def _group_rows(rows: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        key = (str(row["house_id"]), str(row["method"]))
        grouped.setdefault(key, []).append(row)
    for items in grouped.values():
        items.sort(key=lambda r: int(r["attempt"]))
    return grouped


def _method_metrics(
    stats: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    method: str,
) -> dict[str, Any]:
    m_stats = [s for s in stats if str(s["method"]) == method]
    m_rows = [r for r in rows if str(r["method"]) == method]
    gen_s = sum(float(r["gen_s"]) for r in m_rows)
    check_s = sum(float(r["check_s"]) for r in m_rows)
    total_s = gen_s + check_s
    reasons: Counter[str] = Counter()
    failed_attempts = 0
    for row in m_rows:
        if not bool(row["eval"]["ok"]):
            failed_attempts += 1
            codes = {_reason_code(txt) for txt in row["eval"]["reasons"]}
            reasons.update(codes)
    one_n = sum(1 for s in m_stats if bool(s["one"]))
    triple_n = sum(1 for s in m_stats if s["triple"] is not None)
    ok_attempts = len(m_rows) - failed_attempts
    unique_sum = sum(int(s["unique"]) for s in m_stats)
    win_count_sum = sum(len(r.get("windows", [])) for r in m_rows)
    open_area_sum = sum(
        float(w["w"]) * float(w["h"]) for r in m_rows for w in r.get("windows", [])
    )
    n_att = len(m_rows)
    return {
        "method": method,
        "houses": len(m_stats),
        "attempts": n_att,
        "failed_attempts": failed_attempts,
        "dup_valid": ok_attempts - unique_sum,
        "mean_windows": win_count_sum / n_att if n_att else 0.0,
        "mean_opening_area": open_area_sum / n_att if n_att else 0.0,
        "one": one_n,
        "triple": triple_n,
        "time_one": sum(1 for s in m_stats if bool(s["time_one"])),
        "time_triple": sum(1 for s in m_stats if s["time_triple"] is not None),
        "completed": sum(int(s["completed"]) for s in m_stats),
        "unique": unique_sum,
        "gen_s": gen_s,
        "check_s": check_s,
        "total_s": total_s,
        "cost_one": _fmt_cost(total_s, one_n),
        "cost_triple": _fmt_cost(total_s, triple_n),
        "reasons": reasons,
    }


def _classify_pair(d_triple: int, d_one: int) -> Verdict:
    if d_triple >= WIN_DELTA and d_one >= 0:
        return Verdict.WIN
    if d_triple <= LOSS_DELTA or d_one < 0:
        return Verdict.LOSS
    return Verdict.INCONCLUSIVE


def _evaluate_pair(
    stats: list[dict[str, Any]], spec: tuple[str, str, str, str]
) -> dict[str, Any]:
    hid_label, cand, base, desc = spec
    by_pair = {(str(s["house_id"]), str(s["method"])): s for s in stats}
    house_ids = sorted({str(s["house_id"]) for s in stats})
    wins = ties = losses = 0
    cand_triple = base_triple = cand_one = base_one = 0
    for house_id in house_ids:
        sc = by_pair[(house_id, cand)]
        sb = by_pair[(house_id, base)]
        tc = int(sc["triple"] is not None)
        tb = int(sb["triple"] is not None)
        cand_triple += tc
        base_triple += tb
        cand_one += int(bool(sc["one"]))
        base_one += int(bool(sb["one"]))
        if tc > tb:
            wins += 1
        elif tc < tb:
            losses += 1
        else:
            ties += 1
    d_triple = cand_triple - base_triple
    d_one = cand_one - base_one
    return {
        "id": hid_label,
        "cand": cand,
        "base": base,
        "desc": desc,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "d_triple": d_triple,
        "d_one": d_one,
        "verdict": _classify_pair(d_triple, d_one),
    }


def _choose_recommendation(
    pairs: list[dict[str, Any]], by_method: dict[str, dict[str, Any]]
) -> str:
    winners = [p for p in pairs if p["verdict"] is Verdict.WIN and p["base"] == "V"]
    if not winners:
        return "Ни одна альтернатива к V не прошла порог успеха: оставить V."
    ranked = sorted(
        winners,
        key=lambda p: (-by_method[p["cand"]]["triple"], by_method[p["cand"]]["total_s"]),
    )
    top = ranked[0]
    return f"Победитель среди альтернатив к V: {top['cand']} ({top['id']}, по тройкам и цене)."


def _write_houses_csv(
    path: Path, stats: list[dict[str, Any]], grouped: dict[tuple[str, str], list[dict[str, Any]]]
) -> None:
    ordered = sorted(stats, key=lambda s: (str(s["house_id"]), METHODS.index(str(s["method"]))))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        for stat in ordered:
            hid = str(stat["house_id"])
            method = str(stat["method"])
            items = grouped.get((hid, method), [])
            gen_s = sum(float(r["gen_s"]) for r in items)
            check_s = sum(float(r["check_s"]) for r in items)
            ok_att = sum(1 for r in items if bool(r["eval"]["ok"]))
            reasons = sorted(
                {
                    _reason_code(txt)
                    for r in items
                    if not bool(r["eval"]["ok"])
                    for txt in r["eval"]["reasons"]
                }
            )
            triple = stat["triple"]
            time_triple = stat["time_triple"]
            writer.writerow(
                {
                    "house_id": hid,
                    "method": method,
                    "one": int(bool(stat["one"])),
                    "triple": "" if triple is None else json.dumps(triple),
                    "unique": int(stat["unique"]),
                    "time_one": int(bool(stat["time_one"])),
                    "time_triple": "" if time_triple is None else json.dumps(time_triple),
                    "completed": int(stat["completed"]),
                    "gen_s": f"{gen_s:.6f}",
                    "check_s": f"{check_s:.6f}",
                    "seconds": f"{float(stat['seconds']):.6f}",
                    "ok_attempts": ok_att,
                    "fail_reasons": ";".join(reasons),
                }
            )


def _failure_example_lines(
    stats: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    grouped: dict[tuple[str, str], list[dict[str, Any]]],
) -> list[str]:
    ordered = sorted(stats, key=lambda s: (str(s["house_id"]), str(s["method"])))
    house_fails = [s for s in ordered if not bool(s["one"])][:MAX_EXAMPLES]
    if house_fails:
        lines = ["### Примеры отказов (ни одного пригодного решения)", ""]
        for s in house_fails:
            hid, method = str(s["house_id"]), str(s["method"])
            codes = sorted(
                {
                    _reason_code(txt)
                    for r in grouped.get((hid, method), [])
                    for txt in r["eval"]["reasons"]
                }
            )
            lines.append(
                f"- `{hid}` / `{method}`: причины={', '.join(codes) or 'не указаны'}, "
                f"время={float(s['seconds']):.3f} с."
            )
        return lines
    failed_rows = sorted(
        (r for r in rows if not bool(r["eval"]["ok"])),
        key=lambda r: (str(r["house_id"]), str(r["method"]), int(r["attempt"])),
    )[:MAX_EXAMPLES]
    lines = ["### Примеры отказов (отдельные попытки)", ""]
    if not failed_rows:
        lines.append("- Отказавших попыток нет.")
        return lines
    for row in failed_rows:
        codes = sorted({_reason_code(txt) for txt in row["eval"]["reasons"]})
        lines.append(
            f"- `{row['house_id']}` / `{row['method']}` / попытка {row['attempt']}: "
            f"причины={', '.join(codes) or 'не указаны'}."
        )
    return lines


def _example_lines(
    stats: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    grouped: dict[tuple[str, str], list[dict[str, Any]]],
) -> list[str]:
    ordered = sorted(stats, key=lambda s: (str(s["house_id"]), str(s["method"])))
    successes = [s for s in ordered if s["triple"] is not None][:MAX_EXAMPLES]
    lines = ["### Примеры успехов (есть тройка, индексы попыток 0..3)", ""]
    if not successes:
        lines.append("- Успехов с тройкой нет.")
    for s in successes:
        hid, method = str(s["house_id"]), str(s["method"])
        lines.append(
            f"- `{hid}` / `{method}`: тройка={s['triple']}, "
            f"уникальных={s['unique']}, время={float(s['seconds']):.3f} с."
        )
    lines.extend([""])
    lines.extend(_failure_example_lines(stats, rows, grouped))
    return lines


def _format_reasons(reasons: Counter[str]) -> str:
    if not reasons:
        return "—"
    return ", ".join(f"{code}: {cnt}" for code, cnt in reasons.most_common())


def _render_markdown(
    meta: dict[str, Any],
    by_method: dict[str, dict[str, Any]],
    pairs: list[dict[str, Any]],
    examples: list[str],
) -> str:
    lines = [
        "# Сводка парного пилота #962",
        "",
        "[проверено] Расчёт по `rows.jsonl`, `stats.json` и `meta.json` "
        "согласно [протоколу](../961.md).",
        "",
        "Методы: `V` — исходный базовый; `C` — замороженная сеть Multi; "
        "`G` — коды класса из `C` с геометрией `V`; `N` — как `V`, без `0` на целевых "
        "участках при наличии альтернатив; `S` — как `V`, обход разрешённых кодов без замены.",
        "",
        f"- Домов: `{meta['houses']}`, попыток: `{meta['rows']}`, "
        f"проверок C/G: `{meta.get('cg_checked', 'н/д')}`.",
        f"- Подготовка `prep_s` (максимум времени загрузки весов по процессам, отдельно): "
        f"`{float(meta['prep_s']):.3f} с`; генерация: `{float(meta['gen_s_sum']):.3f} с`; "
        f"проверка: `{float(meta['check_s_sum']):.3f} с`; "
        f"общее wall-time: `{float(meta['wall_s']):.3f} с`.",
        f"- Протокол SHA-256: `{meta.get('protocol_sha256', 'н/д')}`; "
        f"freeze SHA-256: `{meta.get('freeze_sha256', 'н/д')}`.",
        "",
        "## Итоги по методам (4 попытки на дом)",
        "",
        "Индексы тройки нумеруются `0..3` (это попытки `1..4`). "
        "Цена 1 и Цена 3 — суммарные секунды генерации и проверки метода на один успешный дом.",
        "",
        "| Метод | Один | Тройка | Уникальные | Дубли пригодных | Отказы попыток | "
        "Генерация | Проверка | Цена 1 | Цена 3 |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for method in METHODS:
        m = by_method[method]
        lines.append(
            f"| {method} | {_fmt_rate(m['one'], m['houses'])} | "
            f"{_fmt_rate(m['triple'], m['houses'])} | {m['unique']} | "
            f"{m['dup_valid']} | {_fmt_rate(m['failed_attempts'], m['attempts'])} | "
            f"{m['gen_s']:.3f} с | {m['check_s']:.3f} с | {m['cost_one']} | {m['cost_triple']} |"
        )
    lines.extend(
        [
            "",
            f"## Чувствительность к лимиту времени ({TIME_LIMIT_S:.2f} с на дом и метод)",
            "",
            "| Метод | Один (в лимите) | Тройка (в лимите) | Завершено попыток |",
            "|---|---|---|---:|",
        ]
    )
    for method in METHODS:
        m = by_method[method]
        lines.append(
            f"| {method} | {_fmt_rate(m['time_one'], m['houses'])} | "
            f"{_fmt_rate(m['time_triple'], m['houses'])} | {m['completed']}/{m['attempts']} |"
        )
    lines.extend(
        [
            "",
            "## Причины отказов (число отказавших попыток с кодом)",
            "",
            "Внутри каждой отказавшей попытки одинаковый код считается один раз.",
            "",
            "| Метод | Причины |",
            "|---|---|",
        ]
    )
    for method in METHODS:
        lines.append(f"| {method} | {_format_reasons(by_method[method]['reasons'])} |")
    lines.extend(
        [
            "",
            "## Парные сравнения и решения H1–H4",
            "",
            f"Пороги [протокола](../961.md): успех при `Δтройка >= +{WIN_DELTA}` и `Δодин >= 0`; "
            f"проигрыш при `Δтройка <= {LOSS_DELTA}` или `Δодин < 0`; иначе неопределённо.",
            "",
            "| Проверка | Пара | Победы | Ничьи | Поражения | Δтройка | Δодин | Решение |",
            "|---|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for pair in pairs:
        lines.append(
            f"| {pair['id']} | {pair['cand']} vs {pair['base']} | {pair['wins']} | "
            f"{pair['ties']} | {pair['losses']} | {pair['d_triple']:+d} | "
            f"{pair['d_one']:+d} | {pair['verdict'].value} |"
        )
    lines.extend(["", _choose_recommendation(pairs, by_method), "", "## Примеры", ""])
    lines.extend(examples)
    lines.extend(
        [
            "",
            "## Дополнительная диагностика после пилота",
            "",
            "Средние по всем попыткам метода (включая отказы); "
            "это не площадь прозрачного стекла и не критерий выбора.",
            "",
            "| Метод | Попыток | Среднее число окон | Средняя площадь проёмов sum(w*h), м² |",
            "|---|---:|---:|---:|",
        ]
    )
    for method in METHODS:
        m = by_method[method]
        lines.append(
            f"| {method} | {m['attempts']} | {m['mean_windows']:.2f} | "
            f"{m['mean_opening_area']:.2f} |"
        )
    lines.extend(
        [
            "",
            "## Ограничения вывода",
            "",
            "- Повторно используемый DEV, закрытый TEST не читался.",
            "- Статистическая значимость и превосходство для популяции не заявляются.",
            "- Эстетика, годовая инсоляция и приватность не оценивались.",
            "",
        ]
    )
    return "\n".join(lines)


def build_report(out_dir: Path) -> tuple[Path, Path]:
    """Read OUT/{rows.jsonl,stats.json,meta.json} and write OUT/{report.md,houses.csv}."""
    rows = _read_jsonl(out_dir / "rows.jsonl")
    stats = _read_json(out_dir / "stats.json")
    meta = _read_json(out_dir / "meta.json")
    if not rows or not stats:
        raise ValueError("rows.jsonl and stats.json must be non-empty")
    grouped = _group_rows(rows)
    by_method = {m: _method_metrics(stats, rows, m) for m in METHODS}
    pairs = [_evaluate_pair(stats, spec) for spec in PAIRS]
    examples = _example_lines(stats, rows, grouped)
    report_path = out_dir / "report.md"
    csv_path = out_dir / "houses.csv"
    report_path.write_text(_render_markdown(meta, by_method, pairs, examples), encoding="utf-8")
    _write_houses_csv(csv_path, stats, grouped)
    return report_path, csv_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build report.md and houses.csv for pilot #962")
    parser.add_argument(
        "out", type=Path, help="Output directory with rows.jsonl/stats.json/meta.json"
    )
    args = parser.parse_args(argv)
    build_report(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
