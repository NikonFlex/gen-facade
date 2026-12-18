"""Сводка сравнения и слепые пары первого повтора на общих годных домах (gf#162)."""

from pathlib import Path

from genfacade.config import Config
from genfacade.metrics import human_study
from genfacade.schema import Mode
from tools import frontier_layout


def _cell(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.3f}"
    if isinstance(value, list):
        return "[" + ", ".join(map(_cell, value)) + "]"
    return str(value)


def _table(title, header, rows):
    lines = [f"### {title}", "", header, "|".join(["---"] * (1 + header.count("|")))]
    lines.extend(" | ".join(map(_cell, row)) for row in rows)
    return [*lines, ""]


def _text(data):
    lines = ["## Шаг 1 · понимание команд", ""]
    for corpus, rows in data.items():
        if corpus == "multi_turn":
            lines += _table("Диалоги", "Модель | Успешные цепочки | Разобрано ходов",
                            ([name, f"{r['successful_chains']}/{r['n']}",
                              f"{r['valid_turns']}/{r['turns']}"] for name, r in rows.items()))
            continue
        lines += _table(corpus, "Модель | N | Ошибок вызова | Схема сразу | Разбор в итоге | "
                        "Точное действие | Соответствие | Сохранность правок | F1 отказов",
                        ([name, r["n"], r["call_errors"], r["first"]["raw_schema"],
                          r["final"]["json_valid"], r["final"]["exact_patch_ops"],
                          r["final"]["prompt_fidelity"], r["final"]["edit_preservation"],
                          r["final"]["unsupported_f1"]] for name, r in rows.items()))
    return lines


def _layout(rows):
    lines = _table("Все дома", "Метод | Годны | Отказы | Разбор с 1-й | До привязки с 1-й | "
                   "После привязки с 1-й | Без окон среди годных | Окон на стену",
                   ([name, f"{round(r['valid'] * r['n'])}/{r['n']}",
                     r["n"] - round(r["valid"] * r["n"]), r["parsed@1"], r["raw_valid@1"],
                     r["valid@1"], r["empty_houses"], r["windows_per_wall"]]
                    for name, r in rows.items()))
    paired = [(name, r) for name, r in rows.items() if "delta_valid" in r]
    if paired:
        lines += _table("Парная разность долей с GPT со стражем, бутстрэп по домам",
                        "Метод | С 1-й | 95 % ДИ | За все попытки | 95 % ДИ",
                        ([name, r["delta_valid@1"], r["delta_valid@1_ci95"],
                          r["delta_valid"], r["delta_valid_ci95"]] for name, r in paired))
    return lines


def _quality(scores):
    count = len(scores["common"])
    if not count:
        return ["Нет общих годных домов для сравнения качества и слепой оценки.", ""]
    return _table(f"Качество на общих годных домах (N = {count})",
                  "Метод | Геометрия | План | Структура ↓ | Разнообразие | Правила | "
                  "C2ST | Покрытие | FID ↓ | KID ↓",
                  ([name, r["geometry"], r["plan"], r["structure"], r["diversity"],
                    r["rules"], r["c2st"], r["coverage"], r["fid"], r["kid"]]
                   for name, r in scores["common_rows"].items()))


def _study(out, source, mode, cfg):
    methods = frontier_layout.methods(out / "layout", source, mode)
    settings = human_study.options(cfg).model_copy(update={"mode": Mode(mode)})
    target = out / "study" / source / mode
    if not (target / human_study.MANIFEST).exists():
        human_study.build_study(methods, target, cfg, settings)
    manifest = human_study.load_manifest(target)
    return [f"Слепое сравнение · {len(manifest['pairs'])} пар в `{target.relative_to(out)}`."
            " Не показывайте манифест оценщикам.", ""]


def _runs(data):
    for source, modes in data.items():
        for mode, repeats in modes.items():
            yield from ((source, mode, repeat) for repeat in repeats)


def _layouts(out, report, cfg):
    lines = []
    data, scores = report.get("layout", {}), report.get("scores", {})
    for source, mode, repeat in dict.fromkeys([*_runs(data), *_runs(scores)]):
        lines += [f"## Шаг 4 · {source} · {mode} · повтор {int(repeat) + 1}", ""]
        if data:
            lines += _layout(data[source][mode][repeat])
        if scores:
            row = scores[source][mode][repeat]
            lines += _quality(row)
            if repeat == "0" and row["common"]:
                lines += _study(out, source, mode, cfg)
    return lines


def write(out: Path, report: dict, cfg: Config) -> None:
    out.mkdir(parents=True, exist_ok=True)
    lines = ["# Сравнение моделей фасадов", "",
             "Доли указаны от 0 до 1. Прочерк означает отсутствие оценки. "
             "Стрелка вниз означает, что меньшее значение лучше.", ""]
    if "text" in report:
        lines += _text(report["text"])
    lines += _layouts(out, report, cfg)
    if "end" in report:
        rows = report["end"]["summary"]
        lines += ["## От плана и текста до листа", ""]
        if rows and rows[0]["n"] <= 2:
            lines += ["Только проверка стенда. По одному или двум домам выводов не делаем.", ""]
        lines += _table("Успех по всем проверяемым требованиям",
                        "Режим | Шаг 1 | Шаг 4 | Успех | Неудачи",
                        ([r["mode"], r["step1"], r["step4"], f"{r['successes']}/{r['n']}",
                          r["n"] - r["successes"]] for r in rows))
    if "calls" in report:
        lines += _table("Внешние вызовы по журналу",
                        "Канал | Всего | Ошибки | Не завершены | p50, с | p95, с | Цена по CLI",
                        ([name, r["calls"], r["failed"], r["pending"], r["p50_seconds"],
                          r["p95_seconds"], r["reported_cost"]]
                         for name, r in report["calls"].items()))
    (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")
