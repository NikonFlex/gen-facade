"""Сравнение INT8 и streaming FP32 (без INT8) + печатная сводка A4 для GF7."""

import argparse
import html
from dataclasses import dataclass
from pathlib import Path

from tools.hybrid.gf7 import fine_report, policy, report, transfer

DEMO_BASE_URL = "https://nikusya-vps--8867.getbb.app/reference/fine/"
GOAL_LABELS = ("Свет", "Приватность", "Сад")

DEFAULT_REF_FIRST = Path("outputs/gf7/reference/first")
DEFAULT_REF_CHOICES = Path("outputs/gf7/reference/choices")
DEFAULT_REF_TIMED = Path("outputs/gf7/reference/timed")
DEFAULT_REF_RESULTS = Path("outputs/gf7/reference/results.json")
DEFAULT_REF_TRANSFER_RESULTS = Path("outputs/gf7/reference/transfer/results.json")
DEFAULT_REF_FINE_RESULTS = Path("outputs/gf7/reference/fine/results.json")
DEFAULT_REF_DATA = Path("outputs/gf7/web/reference/data.json")
DEFAULT_REF_TRANSFER_DATA = Path("outputs/gf7/web/reference/transfer/data.json")
DEFAULT_REF_FINE_DATA = Path("outputs/gf7/web/reference/fine/data.json")
DEFAULT_COMPARISON_JSON = Path("outputs/gf7/comparison.json")
DEFAULT_COMPARISON_HTML = Path("outputs/gf7/web/comparison.html")


@dataclass(frozen=True)
class ComparePaths:
    jobs: Path = report.DEFAULT_JOBS
    gold: Path = report.DEFAULT_GOLD
    int8_choices: Path = report.DEFAULT_CHOICES
    int8_results: Path = report.DEFAULT_RESULTS
    int8_fine_results: Path = fine_report.DEFAULT_FINE_RESULTS
    ref_first: Path = DEFAULT_REF_FIRST
    ref_choices: Path = DEFAULT_REF_CHOICES
    ref_timed: Path = DEFAULT_REF_TIMED
    main_rows: Path = report.DEFAULT_ROWS
    transfer_rows: Path = transfer.DEFAULT_TRANSFER_ROWS
    fine_rows: Path = fine_report.DEFAULT_FINE_ROWS
    cards: Path = report.DEFAULT_CARDS
    ref_results: Path = DEFAULT_REF_RESULTS
    ref_transfer_results: Path = DEFAULT_REF_TRANSFER_RESULTS
    ref_fine_results: Path = DEFAULT_REF_FINE_RESULTS
    ref_data: Path = DEFAULT_REF_DATA
    ref_transfer_data: Path = DEFAULT_REF_TRANSFER_DATA
    ref_fine_data: Path = DEFAULT_REF_FINE_DATA
    comparison_json: Path = DEFAULT_COMPARISON_JSON
    comparison_html: Path = DEFAULT_COMPARISON_HTML


def _empty_matrix() -> list[list[int]]:
    return [[0, 0, 0] for _ in range(3)]


def _check_and_copy_timed(paths: ComparePaths) -> tuple[dict, dict]:
    jobs = report._load_json(paths.jobs)
    gold_raw = report._load_json(paths.gold)
    if not isinstance(jobs, list) or len(jobs) != report.EXPECTED_JOBS:
        raise ValueError(f"Expected {report.EXPECTED_JOBS} jobs")

    cm_int8, cm_fp32, cm_kw = _empty_matrix(), _empty_matrix(), _empty_matrix()
    paired = {"fp32_only": 0, "int8_only": 0, "both_ok": 0, "both_bad": 0}
    first_total = 0.0
    second_total = 0.0
    int8_total = 0.0
    int8_ok = fp32_ok = kw_ok = 0

    for job in jobs:
        jid = job["id"]
        true_g = report.INDEX_BY_GOAL[report.Goal(gold_raw[jid])]
        expected_p1 = policy.first_prompt(job["text"])
        c_int8 = report._load_json(paths.int8_choices / f"{jid}.json")
        r_first = report._load_json(paths.ref_first / f"{jid}.json")
        r_choice = report._load_json(paths.ref_choices / f"{jid}.json")

        if not (
            c_int8["prompts"][0] == expected_p1
            and r_first["prompt"] == expected_p1
            and r_choice["prompts"][0] == expected_p1
        ):
            raise ValueError(f"First prompt mismatch for {jid}")
        if r_choice["logits"][0] != r_first["logits"] or r_choice["goal"] != r_first["goal"]:
            raise ValueError(f"Cached first logits/goal mismatch for {jid}")

        g_int8, g_fp32, g_kw = int(c_int8["goal"]), int(r_choice["goal"]), int(c_int8["keyword"])
        cm_int8[true_g][g_int8] += 1
        cm_fp32[true_g][g_fp32] += 1
        cm_kw[true_g][g_kw] += 1
        i_hit, f_hit, k_hit = g_int8 == true_g, g_fp32 == true_g, g_kw == true_g
        int8_ok += int(i_hit)
        fp32_ok += int(f_hit)
        kw_ok += int(k_hit)
        if f_hit and not i_hit:
            paired["fp32_only"] += 1
        elif i_hit and not f_hit:
            paired["int8_only"] += 1
        elif f_hit and i_hit:
            paired["both_ok"] += 1
        else:
            paired["both_bad"] += 1

        t_first = float(r_first["seconds"])
        t_second = float(r_choice["seconds"][1])
        first_total += t_first
        second_total += t_second
        int8_total += float(c_int8["seconds"][0]) + float(c_int8["seconds"][1])

        timed = dict(r_choice, seconds=[t_first, t_second])
        report._write_atomic(paths.ref_timed / f"{jid}.json", timed)

    recognition = {
        "n_jobs": len(jobs),
        "int8_correct": int8_ok,
        "fp32_correct": fp32_ok,
        "keyword_correct": kw_ok,
        "paired": paired,
        "confusion": {"int8": cm_int8, "fp32": cm_fp32, "keyword": cm_kw},
    }
    timing = {
        "ref_first_total_s": round(first_total, 4),
        "ref_second_total_s": round(second_total, 4),
        "ref_total_s": round(first_total + second_total, 4),
        "int8_total_s": round(int8_total, 4),
    }
    return recognition, timing


def _extract_demo_metrics(fine_web: dict, house_id: str | None) -> dict | None:
    if not house_id:
        return None
    for house in fine_web["houses"]:
        if house["id"] != house_id:
            continue
        base = house["base"]["result"]
        gains = {}
        for job in house["jobs"]:
            gains[job["goal"]] = round(float(job["runs"]["blind"]["score"]), 2)
        return {
            "id": house_id,
            "url": f"{DEMO_BASE_URL}#{house_id}/privacy/blind/3",
            "base": base,
            "gains": gains,
        }
    return None


def _fmt_ci(ci: dict) -> str:
    return f"{ci['mean']:+.2f} п.п. [{ci['low']:+.2f}, {ci['high']:+.2f}]"


def _blind_vs_keyword_ci(web_data: dict) -> dict:
    diffs = []
    for house in web_data["houses"]:
        b = sum(float(j["runs"]["blind"]["score"]) for j in house["jobs"]) / 3.0
        k = sum(float(j["runs"]["keyword"]["score"]) for j in house["jobs"]) / 3.0
        diffs.append(b - k)
    return report._bootstrap_ci(diffs)


def _zero_verdict(name: str, ci: dict) -> str:
    if ci["low"] > 0:
        return f"против {name} интервал выше нуля"
    if ci["high"] < 0:
        return f"против {name} интервал ниже нуля"
    return f"против {name} интервал включает ноль"


def _second_call_note(fp_ci: dict) -> str:
    parts = []
    if abs(fp_ci["blind_vs_keyword"]["mean"]) < 0.01:
        parts.append("средний балл одного вызова и словаря на этих заданиях практически совпадает")
    if fp_ci["agent_vs_blind"]["low"] <= 0:
        parts.append("польза второго вызова не подтверждена")
    parts.append(
        f"без INT8 {_zero_verdict('словаря', fp_ci['agent_vs_keyword'])}, "
        f"{_zero_verdict('общего алгоритма', fp_ci['agent_vs_fixed'])}, "
        f"{_zero_verdict('1 вызова', fp_ci['agent_vs_blind'])}"
    )
    return ", ".join(parts) + "."


def _render_a4_html(comp: dict) -> str:
    i8 = comp["int8_results"]["methods"]
    fp = comp["ref_results"]["methods"]
    i8_ci = comp["int8_results"]["paired_ci"]
    fp_ci = comp["ref_results"]["paired_ci"]
    rec = comp["recognition"]
    tm = comp["timing"]
    f8 = comp["fine_summary"]["int8"]
    ff = comp["fine_summary"]["fp32"]
    demo = comp["demo"]
    verdict = _second_call_note(fp_ci)
    if demo:
        url = html.escape(demo["url"])
        demo_html = (
            f'<p class="small">Пример без INT8 — <a href="{url}">{html.escape(demo["id"])}</a> '
            f"(свет +{demo['gains']['light']:.2f}%, "
            f"лучей с улицы на {demo['gains']['privacy']:.2f}% меньше, "
            f"сад +{demo['gains']['garden']:.2f}%, "
            f"исходно {demo['base']['living']:.0f} лк, "
            f"{demo['base']['privateRays']:.0f} лучей, "
            f"{demo['base']['garden']:.2f} м²).</p>"
        )
    else:
        demo_html = '<p class="small">Дом с тремя разными улучшениями без INT8 не найден.</p>'

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Один дом для трёх заказчиков · Сравнение без INT8</title>
<style>
  @page {{ size: A4 portrait; margin: 0; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #e7eeed; color: #142d34;
         font: 12px/1.38 "DejaVu Sans", sans-serif; }}
  main {{ margin: auto; width: 794px; padding: 24px 34px 18px; background: #fff;
         min-height: 1120px; max-height: 1122px; display: flex; flex-direction: column; }}
  header, footer {{ display: flex; align-items: center; justify-content: space-between;
                   font-size: 9.8px; font-weight: bold; text-transform: uppercase;
                   letter-spacing: 0.9px; color: #0c695f; }}
  header {{ border-top: 5px solid #0a6b60; padding-top: 10px; }}
  h1 {{ font-size: 24px; letter-spacing: -0.5px; margin: 12px 0 6px; line-height: 1.15; }}
  h2 {{ font-size: 10px; font-weight: bold; text-transform: uppercase; letter-spacing: 0.8px;
       color: #0c695f; margin: 14px 0 6px; }}
  p {{ margin: 4px 0; }}
  .lead {{ font-size: 12.6px; line-height: 1.4; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; margin-top: 12px; }}
  .kpi {{ background: #eff4f4; border-radius: 6px; padding: 9px 10px; }}
  .kpi .val {{ font-size: 17px; font-weight: bold; color: #086558; display: block; }}
  .kpi .lbl {{ font-size: 9.5px; color: #4b6067; line-height: 1.3; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 11px;
          font-variant-numeric: tabular-nums; margin: 4px 0; }}
  th, td {{ padding: 5px 6px; text-align: right; border-bottom: 1px solid #dfe6e4; }}
  th {{ font-size: 9.5px; color: #49646a; background: #f3f6f9; }}
  th:first-child, td:first-child {{ text-align: left; }}
  .hi {{ background: #e5f4ee; color: #086558; font-weight: bold; }}
  .small {{ color: #4b6067; font-size: 9.8px; line-height: 1.38; margin-top: 4px; }}
  .conclusion {{ border-left: 4px solid #c57d42; background: #fcf6ef;
                padding: 10px 13px; font-size: 11px; line-height: 1.42; margin-top: 12px; }}
  .box {{ background: #f7fafa; border: 1px solid #dce6e4; border-radius: 6px;
         padding: 10px 12px; margin-top: 8px; }}
  footer {{ margin-top: auto; border-top: 1px solid #dfe6e4; padding-top: 8px; }}
  a {{ color: #0a6b60; }}
</style>
</head>
<body>
<main>
  <header>
    <span>GenFacade · GF7</span>
    <span>Дополнительная проверка после начала основного прогона</span>
  </header>

  <h1>Один дом для трёх заказчиков</h1>
  <p class="lead">
    По русской просьбе локальная Qwen3-4B выбирает цель, движок 3.7 проверяет три варианта,
    а второй вызов модели может сменить инструмент.
    Проверка выполнена на синтетике с весами в BF16 и умножением слоёв в FP32 без INT8.
  </p>

  <div class="kpis">
    <div class="kpi">
      <span class="val">{rec['fp32_correct']}/36</span>
      <span class="lbl">верно без INT8 (в INT8 — {rec['int8_correct']}/36)</span>
    </div>
    <div class="kpi">
      <span class="val">{fp['agent']['mean']:.2f}%</span>
      <span class="lbl">средний рост без INT8</span>
    </div>
    <div class="kpi">
      <span class="val">{ff['three_useful']}/48</span>
      <span class="lbl">3 разных улучшения (шаг 5/10 см)</span>
    </div>
    <div class="kpi">
      <span class="val">{tm['ref_total_s']:.0f} с</span>
      <span class="lbl">сумма вызовов без INT8 (в INT8 — {tm['int8_total_s']:.0f} с)</span>
    </div>
  </div>

  <h2>Основные 36 синтетических заданий (h01…h12)</h2>
  <table>
    <tr>
      <th>Вариант</th>
      <th>Точность</th>
      <th>Улучшено</th>
      <th>Среднее</th>
      <th>Время, с</th>
    </tr>
    <tr class="hi">
      <td>Qwen без INT8 (2 вызова)</td>
      <td>{rec['fp32_correct']}/36</td>
      <td>{fp['agent']['improved']}/36</td>
      <td>{fp['agent']['mean']:.2f}%</td>
      <td>{tm['ref_total_s']:.1f}</td>
    </tr>
    <tr>
      <td>Qwen без INT8 (1 вызов)</td>
      <td>{rec['fp32_correct']}/36</td>
      <td>{fp['blind']['improved']}/36</td>
      <td>{fp['blind']['mean']:.2f}%</td>
      <td>{tm['ref_first_total_s']:.1f}</td>
    </tr>
    <tr>
      <td>Qwen INT8 (2 вызова, первичный)</td>
      <td>{rec['int8_correct']}/36</td>
      <td>{i8['agent']['improved']}/36</td>
      <td>{i8['agent']['mean']:.2f}%</td>
      <td>{tm['int8_total_s']:.1f}</td>
    </tr>
    <tr>
      <td>Словарь правил</td>
      <td>{rec['keyword_correct']}/36</td>
      <td>{fp['keyword']['improved']}/36</td>
      <td>{fp['keyword']['mean']:.2f}%</td>
      <td>—</td>
    </tr>
    <tr>
      <td>Универсальный алгоритм</td>
      <td>—</td>
      <td>{fp['fixed']['improved']}/36</td>
      <td>{fp['fixed']['mean']:.2f}%</td>
      <td>—</td>
    </tr>
  </table>
  <p class="small">
    Время указано как сумма вызовов на 36 заданиях без загрузки модели.
    Рост по заданной цели считается отдельно для трёх вариантов — это процент прироста
    освещённости гостиной, процент снижения числа лучей к спальням или процент роста
    площади окон гостиных в сад.
    Совпадение распознавания без INT8 и INT8 — только без INT8 {rec['paired']['fp32_only']},
    только INT8 {rec['paired']['int8_only']}, оба верно {rec['paired']['both_ok']},
    оба неверно {rec['paired']['both_bad']}.
  </p>

  <h2>Описательные парные разности, п.п. (95% bootstrap, 12 домов)</h2>
  <table>
    <tr><th>Сравнение</th><th>INT8</th><th>Без INT8</th></tr>
    <tr>
      <td>Агент − словарь</td>
      <td>{_fmt_ci(i8_ci['agent_vs_keyword'])}</td>
      <td>{_fmt_ci(fp_ci['agent_vs_keyword'])}</td>
    </tr>
    <tr>
      <td>Один вызов − словарь</td>
      <td>{_fmt_ci(i8_ci['blind_vs_keyword'])}</td>
      <td>{_fmt_ci(fp_ci['blind_vs_keyword'])}</td>
    </tr>
    <tr>
      <td>Агент − универсальный</td>
      <td>{_fmt_ci(i8_ci['agent_vs_fixed'])}</td>
      <td>{_fmt_ci(fp_ci['agent_vs_fixed'])}</td>
    </tr>
    <tr>
      <td>Агент − 1 вызов</td>
      <td>{_fmt_ci(i8_ci['agent_vs_blind'])}</td>
      <td>{_fmt_ci(fp_ci['agent_vs_blind'])}</td>
    </tr>
  </table>
  <p class="small"><b>Что дал второй вызов.</b> {verdict}</p>

  <h2>Диагностика мелких сдвигов (+5, −5, +10 см на 48 синтетических домах)</h2>
  <div class="box">
    <p>
      Три разных улучшения (свет, приватность, сад) на одном доме при выборе цели Qwen
      без повторного вызова — в INT8 <b>{f8['three_useful']}/48</b>,
      без INT8 <b>{ff['three_useful']}/48</b>
      (при переборе всех 9 правок достижимо {ff['three_distinct_reachable']}/48).
    </p>
    {demo_html}
  </div>

  <div class="conclusion">
    <p><b>Ограничения.</b></p>
    <p>
      1. На основных h01…h12 с шагом ±40/+20 см улучшение приватности спальни недостижимо,
      поэтому потенциал выигрыша ограничен самим шагом.
    </p>
    <p>
      2. Перенос тех же 36 текстов на h13…h48 проверяет выполнимость геометрии и не является
      48 независимыми заданиями. Модель вызывается один раз на текст без обратной связи.
    </p>
    <p>
      3. Дополнительная проверка проведена после начала основного прогона на синтетике
      и не переносится на другие модели или реальные дома.
    </p>
  </div>

  <footer>
    <span>gf#782 · синтетика 3.7</span>
    <span>BF16 веса · умножение FP32 · без INT8</span>
  </footer>
</main>
</body>
</html>
"""


def build_comparison(paths: ComparePaths) -> dict:
    """Проверяет эталонный пересчёт, строит отчёты без INT8, comparison.json и comparison.html."""
    recognition, timing = _check_and_copy_timed(paths)

    ref_results, ref_web = report.build_report(
        report.ReportPaths(
            jobs=paths.jobs,
            gold=paths.gold,
            choices=paths.ref_timed,
            rows=paths.main_rows,
            cards=paths.cards,
            results=paths.ref_results,
            data=paths.ref_data,
        )
    )
    transfer.build_transfer(
        transfer.TransferPaths(
            jobs=paths.jobs,
            gold=paths.gold,
            base_data=paths.ref_data,
            rows=paths.transfer_rows,
            cards=paths.cards,
            results=paths.ref_transfer_results,
            data=paths.ref_transfer_data,
        )
    )
    ref_fine, ref_fine_web = fine_report.build_fine_report(
        fine_report.FinePaths(
            jobs=paths.jobs,
            gold=paths.gold,
            base_data=paths.ref_data,
            main_rows=paths.main_rows,
            transfer_rows=paths.transfer_rows,
            fine_rows=paths.fine_rows,
            cards=paths.cards,
            results=paths.ref_fine_results,
            data=paths.ref_fine_data,
        )
    )

    int8_results = report._load_json(paths.int8_results)
    int8_results.setdefault("paired_ci", {})
    if "blind_vs_keyword" not in int8_results["paired_ci"]:
        int8_data_path = paths.int8_results.parent / "web/data.json"
        if int8_data_path.is_file():
            int8_results["paired_ci"]["blind_vs_keyword"] = _blind_vs_keyword_ci(
                report._load_json(int8_data_path)
            )
    ref_results["paired_ci"].setdefault("blind_vs_keyword", _blind_vs_keyword_ci(ref_web))
    int8_fine = report._load_json(paths.int8_fine_results)
    demo = _extract_demo_metrics(ref_fine_web, ref_fine.get("first_three_useful_blind"))

    comp = {
        "recognition": recognition,
        "timing": timing,
        "int8_results": int8_results,
        "ref_results": ref_results,
        "fine_summary": {
            "int8": {
                "three_useful": int8_fine["methods"]["blind"]["houses_three_useful"],
                "three_distinct_reachable": int8_fine["all9"]["houses_three_distinct_reachable"],
                "first_house": int8_fine.get("first_three_useful_blind"),
            },
            "fp32": {
                "three_useful": ref_fine["methods"]["blind"]["houses_three_useful"],
                "three_distinct_reachable": ref_fine["all9"]["houses_three_distinct_reachable"],
                "first_house": ref_fine.get("first_three_useful_blind"),
            },
        },
        "demo": demo,
    }
    report._write_atomic(paths.comparison_json, comp)
    paths.comparison_html.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = paths.comparison_html.with_name(f"{paths.comparison_html.name}.tmp")
    tmp_html.write_text(_render_a4_html(comp), encoding="utf-8")
    tmp_html.replace(paths.comparison_html)
    return comp


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="GF7 INT8 vs streaming-FP32 comparison")
    parser.parse_args(argv)
    comp = build_comparison(ComparePaths())
    rec = comp["recognition"]
    print(
        f"INT8 {rec['int8_correct']}/36, FP32 {rec['fp32_correct']}/36, "
        f"keyword {rec['keyword_correct']}/36, html={DEFAULT_COMPARISON_HTML}"
    )


if __name__ == "__main__":
    main()
