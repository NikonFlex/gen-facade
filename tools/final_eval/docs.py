"""Детерминированные таблицы gf#730 в двух отчётах."""

from enum import StrEnum

import numpy

from genfacade.schema import Mode


class ModelRow(StrEnum):
    """Два варианта GPT в финальном архиве."""

    GPT = "gpt"
    AXES = "axes"


NAMES = {
    ModelRow.GPT: "GPT + Страж",
    ModelRow.AXES: "dev_axes",
    "grid": "Сетка 3 м",
    "genplan": "GenPlan",
    "anchor": "Якорь 2AFC",
    "owl": "OWLv2",
    "owl-snap": "OWLv2 + привязка",
    "seg": "CMP PNG",
    "seg-snap": "CMP PNG + привязка",
    "svgseg": "CMP SVG",
    "svgseg-snap": "CMP SVG + привязка",
    "manual": "Разметка",
    "random": "random",
    "real-half": "real-half",
    "random half": "random half",
}
PAIRS = ("grid", "anchor", "genplan", ModelRow.AXES)
MARK = "<!-- gf730 -->"
END = "<!-- /gf730 -->"


def estimate(values, digits):
    lo, hi = numpy.quantile(values[1:], [0.025, 0.975])
    return f"{values[0]:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def comparison(delta, digits):
    """Двусторонний центрированный парный bootstrap-тест с поправкой +1."""
    count = numpy.count_nonzero(numpy.abs(delta[1:] - delta[0]) >= abs(delta[0]))
    return estimate(delta, digits) + f" p={(1 + count) / len(delta):.3f}"


def table(rows, keys, paired=False):
    yield "| Метод | " + " | ".join(keys) + " |"
    yield "|---|" + "---:|" * len(keys)
    for k in PAIRS if paired else NAMES:
        if k not in rows:
            continue
        cells = [NAMES[k]]
        for key in keys:
            digits = 6 if "KID" in key else 3
            value = rows[k][key]
            if key.startswith("σ"):
                cells.append(f"{value:.6f}")
            elif paired:
                cells.append(comparison(rows[ModelRow.GPT][key] - value, digits))
            else:
                cells.append(estimate(value, digits))
        yield "| " + " | ".join(cells) + " |"
    yield ""


def render(blocks, technical):
    for mode, name, n, stats in blocks:
        paired = ModelRow.GPT in stats
        if technical and not paired:
            continue
        yield f"### {mode} · {name} · N = {n}"
        yield ""
        if technical:
            yield from table(stats, ["PASS", "Отказ"])
            for part in ("Окна", "Верх", "Двери"):
                yield from table(stats, [k for k in stats[ModelRow.GPT] if k.startswith(part)])
            keys = ["PASS"] + [k for k in stats[ModelRow.GPT] if k.endswith("F1")]
        else:
            keys = ["c2st 17", "FID проёмы", "KID проёмы", "c2st 23", "FID все", "KID все"]
            if paired:
                keys.append("c2st 17 pooled")
            yield from table(stats, keys[:3] + ["σ проёмы"])
            yield from table(stats, keys[3:] + ["σ все"])
        if paired:
            yield "Разность GPT + Страж минус указанный метод · 95 % ДИ и p"
            yield ""
            yield from table(stats, keys, True)


def publish(blocks, folder, root):
    for name in ("metrics-results", "facadebench-baselines"):
        path = folder / (name + ".md")
        intro, _, rest = path.read_text().partition(MARK)
        intro = intro.rstrip()
        after = rest.split(END, 1)[1] if rest else "\n"
        technical = name == "facadebench-baselines"
        start, end = "<!-- summary730 -->", "<!-- /summary730 -->"
        before, remaining = intro.split(start)
        tail = remaining.split(end)[1]
        tables = "\n".join(overview(root, blocks, technical))
        intro = f"{before}{start}\n\n{tables}\n{end}{tail}"
        body = "\n".join(render(blocks, technical))
        path.write_text(f"{intro}\n\n{MARK}\n\n{body}\n{END}{after}")


def overview(root, blocks, technical):
    """Формат исходных сводок gf#724. Числа отказов и геометрии из проверенного архива."""
    import json

    summary = json.loads((root / "summary.json").read_bytes())
    mm = json.loads((root / "millimetres.json").read_bytes())
    methods = list(summary[Mode.BLIND])
    for mode, name, n, stats in blocks:
        if name != "Все":
            continue
        label = "Окна скрыты" if mode == Mode.BLIND else "Окна первого этажа заданы"
        yield (
            "### "
            + label
            + " · "
            + ("приёмка и совпадения" if technical else "геометрия и распределения")
        )
        yield ""
        if technical:
            yield "| Метод | PASS / 64 | % | FAIL | Отказ | F1 окон | Верх | F1 дверей |"
        else:
            yield (
                "| Метод | Окон | Размеров (точно / мм) | тег panoramic | Реально на полу |"
                " На полу, % | slope | FID все | KID все | c2st 23 |"
            )
        yield "|---|" + "---:|" * (7 if technical else 9)
        for k in methods:
            row = summary[mode][k]
            d = stats[k]
            if technical:
                passed = round(d["PASS"][0] * n)
                refused = round(d["Отказ"][0] * n)
                vals = [passed, f"{100 * passed / n:.2f}", n - passed - refused, refused]
                vals.extend(f"{d[part + ' 0.50 F1'][0]:.4f}" for part in ("Окна", "Верх", "Двери"))
            else:
                sizes, floor = mm[mode][k]
                pct = f"{100 * floor / row['n']:.1f}" if row["n"] else "—"
                vals = [
                    row["n"],
                    f"{row['unique']} / {sizes}",
                    row["pan"],
                    floor,
                    pct,
                    row["slope"],
                    f"{d['FID все'][0]:.3f}",
                    f"{d['KID все'][0]:.6f}",
                    f"{d['c2st 23'][0]:.3f}",
                ]
            yield (
                "| " + NAMES[k] + " | " + " | ".join(str(x).replace(".", ",") for x in vals) + " |"
            )
        yield ""
    if technical:
        failures = sorted(
            {f for mode in summary.values() for r in mode.values() for f in r["fails"]}
        )
        yield "| Обязательная проверка | " + " | ".join(methods) + " |"
        yield "|---|" + "---:|" * len(methods)
        for f in failures:
            vals = [
                "/".join(
                    str(summary[m][k]["fails"].get(f, 0)) for m in (Mode.BLIND, Mode.WITH_OPENINGS)
                )
                for k in methods
            ]
            yield "| " + f + " | " + " | ".join(vals) + " |"
        yield ""
