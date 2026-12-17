#!/usr/bin/env python3
"""Слепой пакет для независимой переразметки (IAA) и подсчёт согласия (gf#732).

    python3 tools/iaa_pack.py select [--count 18] [--seed 42]
    python3 tools/iaa_pack.py export --out outputs/iaa-pack [--count 18] [--seed 42]
    python3 tools/iaa_pack.py score --ref markup --ann <папка> [-o report.md] [--json]
    python3 tools/iaa_pack.py --selftest

Отбирает стратифицированную выборку из `manual/test` (`stroim`, `freefarmhouse`, `solar-decathlon`),
выгружает только чистые исходные чертежи (PDF) и пустые шаблоны без TOML-черновиков Sonnet, а
затем считает межразметочное согласие: IoU/F1 проёмов и каппу Коэна по этажности и типу крыши.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
import tomllib
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from genfacade import config  # noqa: E402
from genfacade.config import Manual  # noqa: E402
from genfacade.datasets import manual  # noqa: E402
from genfacade.datasets.manual import Markup  # noqa: E402
from genfacade.schema import RoofKind, Split  # noqa: E402
from tools import markup_compare, script_common  # noqa: E402
from tools.owl_boxes import overlap  # noqa: E402

DEFAULT_COUNT = 18
DEFAULT_SEED = 42


class Command(StrEnum):
    """Подкоманды CLI слепого пакета IAA."""

    SELECT = "select"
    EXPORT = "export"
    SCORE = "score"


class PdfStatus(StrEnum):
    """Статус исходного PDF в слепом пакете."""

    COPIED = "copied"
    MISSING = "missing"


@dataclass(frozen=True)
class SelectedHouse:
    """Выбранный для слепой переразметки дом из `manual/test`."""

    house_id: str
    source: str
    toml_path: Path
    pdf_rel: str
    unit: str
    floors: int
    roof_kind: RoofKind


@dataclass(frozen=True)
class HouseScore:
    """Согласие двух разметчиков на одном доме."""

    house_id: str
    ref_floors: int
    ann_floors: int
    ref_roof: RoofKind
    ann_roof: RoofKind
    openings_ref: int
    openings_ann: int
    openings_matched: int
    mean_iou: float
    f1: float


@dataclass(frozen=True)
class IaaReport:
    """Сводные метрики межразметочного согласия (IAA)."""

    houses_compared: int
    openings_ref: int
    openings_ann: int
    openings_matched: int
    precision: float
    recall: float
    f1: float
    mean_iou: float
    floors_kappa: float
    floors_agreement: float
    roof_kind_kappa: float
    roof_kind_agreement: float
    houses: tuple[HouseScore, ...]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _quotas(by_source: dict[str, list[SelectedHouse]], count: int) -> dict[str, int]:
    """Пропорциональные квоты по источникам методом наибольших остатков."""
    total = sum(len(items) for items in by_source.values())
    if count >= total:
        return {src: len(items) for src, items in by_source.items()}
    raw = {src: len(items) * count / total for src, items in by_source.items()}
    quotas = {src: math.floor(val) for src, val in raw.items()}
    rem = count - sum(quotas.values())
    order = sorted(by_source, key=lambda s: (-(raw[s] - quotas[s]), s))
    for src in order[:rem]:
        quotas[src] += 1
    return quotas


def _stratified_pick(items: list[SelectedHouse], quota: int, seed: int) -> list[SelectedHouse]:
    """Отобрать `quota` домов, равномерно покрывая страты `(floors, roof_kind)`."""
    if quota >= len(items):
        return sorted(items, key=lambda h: h.house_id)
    strata: dict[tuple[int, RoofKind], list[SelectedHouse]] = {}
    ordered = sorted(
        items,
        key=lambda h: hashlib.sha256(f"{seed}:{h.house_id}".encode()).hexdigest(),
    )
    for item in ordered:
        strata.setdefault((item.floors, item.roof_kind), []).append(item)
    picked: list[SelectedHouse] = []
    keys = sorted(strata, key=lambda k: (k[0], k[1].value))
    while len(picked) < quota:
        for key in keys:
            bucket = strata[key]
            if bucket and len(picked) < quota:
                picked.append(bucket.pop(0))
    return sorted(picked, key=lambda h: h.house_id)


def select_houses(
    markup_dir: Path,
    rules: Manual,
    count: int = DEFAULT_COUNT,
    seed: int = DEFAULT_SEED,
) -> list[SelectedHouse]:
    """Детерминированно отобрать `count` домов из `manual/test` по всем источникам."""
    paths = sorted(markup_dir.glob("*/*.toml"))
    splits = manual.split_map(paths, rules)
    by_source: dict[str, list[SelectedHouse]] = {}
    for path in paths:
        if splits.get(path.stem) is not Split.TEST:
            continue
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        item = SelectedHouse(
            house_id=str(raw["id"]),
            source=path.parent.name,
            toml_path=path,
            pdf_rel=str(raw["pdf"]),
            unit=str(raw["unit"]),
            floors=len(raw["floor_heights"]),
            roof_kind=RoofKind(str(raw["roof_kind"])),
        )
        by_source.setdefault(item.source, []).append(item)
    quotas = _quotas(by_source, count)
    selected: list[SelectedHouse] = []
    for src in sorted(by_source):
        selected.extend(_stratified_pick(by_source[src], quotas[src], seed))
    return selected


def _blind_template(item: SelectedHouse, blind_code: str) -> str:
    """Пустой шаблон TOML без эталонных значений и комментариев Sonnet."""
    lines = [
        f"# Слепая разметка IAA: {blind_code} (заполнить с нуля по чертежу PDF)",
        f'id = "{item.house_id}"',
        f'pdf = "{item.pdf_rel}"',
        'roof = ""',
        'roof_kind = ""  # gable | hip | flat | shed',
        "pitch_deg = 0.0",
        "overhang_m = 0.0",
        f'unit = "{item.unit}"',
        "pt_per_unit = 0.0",
        'material = ""',
        "plinth = 0.0",
        "floor_heights = []",
    ]
    for idx in range(4):
        lines.extend([
            "",
            "[[sides]]",
            f'view = "SIDE_{idx + 1}"',
            "page = 0",
            "wall = []",
            "floor = 0.0",
            "elements = []",
        ])
    return "\n".join(lines) + "\n"


def _blind_readme(count: int) -> str:
    return (
        "# Слепой пакет независимой разметки (IAA)\n\n"
        f"В пакете **{count}** домов из тестового набора (`manual/test`).\n\n"
        "## Инструкция разметчику\n"
        "1. Разметьте каждый дом с нуля **только** по исходному чертежу в `drawings/`.\n"
        "2. Заполните соответствующий пустой шаблон в `templates/<id>.toml`.\n"
        "3. Обязательные поля: `roof_kind`, `pt_per_unit`, `plinth`, `floor_heights` и "
        "все стороны `[[sides]]` (по часовой стрелке от стороны входа) с `wall`, `floor` "
        "и всеми проёмами (`window`, `door`, `garage_door`) в `elements`.\n"
        "4. После заполнения сверьте согласие командой:\n\n"
        "```bash\n"
        "python3 tools/iaa_pack.py score --ref markup --ann <папка_готовых_toml>\n"
        "```\n"
    )


def export_pack(
    selected: Sequence[SelectedHouse],
    out_dir: Path,
    pdf_dirs: dict[str, Path],
    *,
    strict: bool = False,
) -> dict[str, object]:
    """Выгрузить слепой пакет (PDF + пустые шаблоны + README + manifest без эталона)."""
    drawings_dir = out_dir / "drawings"
    templates_dir = out_dir / "templates"
    drawings_dir.mkdir(parents=True, exist_ok=True)
    templates_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, object]] = []
    for idx, item in enumerate(selected, start=1):
        code = f"IAA-{idx:02d}"
        src_pdf = pdf_dirs.get(item.source, Path()) / item.pdf_rel
        dst_name = f"{code}_{item.house_id}.pdf"
        if src_pdf.is_file():
            dst = drawings_dir / dst_name
            shutil.copy2(src_pdf, dst)
            status, digest = PdfStatus.COPIED, _sha256(dst)
        else:
            if strict:
                raise FileNotFoundError(f"не найден исходный PDF: {src_pdf}")
            status, digest = PdfStatus.MISSING, None
        (templates_dir / f"{item.house_id}.toml").write_text(
            _blind_template(item, code), encoding="utf-8"
        )
        entries.append({
            "code": code,
            "house_id": item.house_id,
            "source": item.source,
            "drawing": dst_name,
            "pdf_rel": item.pdf_rel,
            "pdf_status": status.value,
            "pdf_sha256": digest,
        })
    (out_dir / "README.md").write_text(_blind_readme(len(entries)), encoding="utf-8")
    manifest = {"count": len(entries), "houses": entries}
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def cohen_kappa(first: Sequence[object], second: Sequence[object]) -> float:
    """Каппа Коэна κ = (p_o - p_e) / (1 - p_e) для двух списков категориальных меток."""
    if len(first) != len(second) or not first:
        raise ValueError("Списки меток должны быть непустыми и одинаковой длины")
    n = len(first)
    p_o = sum(a == b for a, b in zip(first, second, strict=True)) / n
    c1, c2 = Counter(first), Counter(second)
    labels = set(c1) | set(c2)
    p_e = sum((c1[k] / n) * (c2[k] / n) for k in labels)
    if math.isclose(1.0 - p_e, 0.0, abs_tol=1e-12):
        return 1.0 if math.isclose(p_o, 1.0, abs_tol=1e-12) else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def _pair_openings(ref: Markup, ann: Markup, iou_min: float) -> tuple[int, int, list[float]]:
    """Сопоставить проёмы по сторонам: вернуть (n_ref, n_ann, список IoU совпавших)."""
    n_ref = n_ann = 0
    ious: list[float] = []
    for side_idx in range(max(len(ref.sides), len(ann.sides))):
        r_boxes = (
            markup_compare._boxes(ref, ref.sides[side_idx]) if side_idx < len(ref.sides) else []
        )
        a_boxes = (
            markup_compare._boxes(ann, ann.sides[side_idx]) if side_idx < len(ann.sides) else []
        )
        n_ref += len(r_boxes)
        n_ann += len(a_boxes)
        for i, j in markup_compare._match(r_boxes, a_boxes, iou_min):
            ious.append(overlap(r_boxes[i][1], a_boxes[j][1])[1])
    return n_ref, n_ann, ious


def _f1_score(matched: int, n_ref: int, n_ann: int) -> tuple[float, float, float]:
    precision = matched / n_ann if n_ann else (1.0 if n_ref == 0 else 0.0)
    recall = matched / n_ref if n_ref else (1.0 if n_ann == 0 else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


def _index_tomls(root: Path) -> dict[str, Path]:
    paths = sorted(root.rglob("*.toml"))
    return {p.stem: p for p in paths if p.name != "prompts.toml"}


def score_directories(
    ref_dir: Path,
    ann_dir: Path,
    *,
    iou_min: float = 0.5,
) -> IaaReport:
    """Посчитать IAA между папкой эталонов и папкой второй независимой разметки."""
    refs, anns = _index_tomls(ref_dir), _index_tomls(ann_dir)
    common = sorted(set(refs) & set(anns))
    if not common:
        raise ValueError("Нет общих файлов *.toml между эталоном и второй разметкой")
    rows: list[HouseScore] = []
    all_ious: list[float] = []
    total_ref = total_ann = total_matched = 0
    for house_id in common:
        ref_m, ann_m = manual.read(refs[house_id]), manual.read(anns[house_id])
        n_ref, n_ann, ious = _pair_openings(ref_m, ann_m, iou_min)
        _, _, f1 = _f1_score(len(ious), n_ref, n_ann)
        total_ref += n_ref
        total_ann += n_ann
        total_matched += len(ious)
        all_ious.extend(ious)
        rows.append(HouseScore(
            house_id=house_id,
            ref_floors=len(ref_m.floor_heights),
            ann_floors=len(ann_m.floor_heights),
            ref_roof=ref_m.roof_kind,
            ann_roof=ann_m.roof_kind,
            openings_ref=n_ref,
            openings_ann=n_ann,
            openings_matched=len(ious),
            mean_iou=sum(ious) / len(ious) if ious else 0.0,
            f1=f1,
        ))
    precision, recall, f1 = _f1_score(total_matched, total_ref, total_ann)
    ref_fl = [r.ref_floors for r in rows]
    ann_fl = [r.ann_floors for r in rows]
    ref_rf = [r.ref_roof for r in rows]
    ann_rf = [r.ann_roof for r in rows]
    return IaaReport(
        houses_compared=len(rows),
        openings_ref=total_ref,
        openings_ann=total_ann,
        openings_matched=total_matched,
        precision=precision,
        recall=recall,
        f1=f1,
        mean_iou=sum(all_ious) / len(all_ious) if all_ious else 0.0,
        floors_kappa=cohen_kappa(ref_fl, ann_fl),
        floors_agreement=sum(a == b for a, b in zip(ref_fl, ann_fl, strict=True)) / len(rows),
        roof_kind_kappa=cohen_kappa(ref_rf, ann_rf),
        roof_kind_agreement=sum(a is b for a, b in zip(ref_rf, ann_rf, strict=True)) / len(rows),
        houses=tuple(rows),
    )


def render_score_markdown(res: IaaReport) -> str:
    """Сформировать Markdown-отчёт по межразметочному согласию."""
    lines = [
        "# Отчёт межразметочного согласия (IAA)",
        "",
        f"- Сверено домов: **{res.houses_compared}**",
        f"- Проёмы: ref={res.openings_ref}, ann={res.openings_ann}, "
        f"совпало={res.openings_matched}, P={res.precision:.3f}, R={res.recall:.3f}, "
        f"**F1={res.f1:.3f}**, **mean IoU={res.mean_iou:.3f}**",
        f"- Этажность: совпадение={res.floors_agreement:.3f}, "
        f"**κ Коэна={res.floors_kappa:.3f}**",
        f"- Тип крыши: совпадение={res.roof_kind_agreement:.3f}, "
        f"**κ Коэна={res.roof_kind_kappa:.3f}**",
        "",
        "| Дом | Этажи (ref/ann) | Крыша (ref/ann) | Проёмы (match/ref/ann) | F1 | mean IoU |",
        "|---|---|---|---|---:|---:|",
    ]
    for h in res.houses:
        lines.append(
            f"| `{h.house_id}` | {h.ref_floors}/{h.ann_floors} | "
            f"{h.ref_roof.value}/{h.ann_roof.value} | "
            f"{h.openings_matched}/{h.openings_ref}/{h.openings_ann} | "
            f"{h.f1:.3f} | {h.mean_iou:.3f} |"
        )
    return "\n".join(lines) + "\n"


def _pdf_dirs_map(cfg: config.Config) -> dict[str, Path]:
    return {k: Path(v) for k, v in cfg.data.manual.paths.pdf_dirs.items()}


def selftest() -> int:
    """Самопроверка на синтетической паре и каппе Коэна."""
    bad: list[str] = []
    if not math.isclose(cohen_kappa([1, 2, 1, 2], [1, 2, 1, 2]), 1.0):
        bad.append("cohen_kappa не вернула 1.0 на идеальной паре")
    if not math.isclose(cohen_kappa([1, 1, 2, 2], [1, 2, 1, 2]), 0.0):
        bad.append("cohen_kappa не вернула 0.0 на случайной паре")
    cfg = config.load()
    picked = select_houses(cfg.data.manual.paths.markup_dir, cfg.data.manual, count=18)
    if len(picked) != 18:
        bad.append(f"ожидалось 18 домов, отобрано {len(picked)}")
    with tempfile.TemporaryDirectory(prefix="iaa-selftest-") as td:
        pack = export_pack(picked[:2], Path(td), pdf_dirs={})
        if pack["count"] != 2:
            bad.append("export_pack не записал 2 дома")
    return script_common.report(bad, "iaa_pack проверен (kappa, отбор 18 домов, слепой экспорт)")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="запустить самопроверку")
    sub = parser.add_subparsers(dest="cmd")

    sel = sub.add_parser(Command.SELECT.value, help="показать стратифицированную выборку")
    sel.add_argument("--count", type=int, default=DEFAULT_COUNT)
    sel.add_argument("--seed", type=int, default=DEFAULT_SEED)

    exp = sub.add_parser(Command.EXPORT.value, help="выгрузить слепой пакет (PDF + шаблоны)")
    exp.add_argument("--out", type=Path, required=True)
    exp.add_argument("--count", type=int, default=DEFAULT_COUNT)
    exp.add_argument("--seed", type=int, default=DEFAULT_SEED)
    exp.add_argument("--strict", action="store_true", help="падать при отсутствии PDF")

    sc = sub.add_parser(Command.SCORE.value, help="посчитать IAA между эталоном и разметкой")
    sc.add_argument("--ref", type=Path, required=True)
    sc.add_argument("--ann", type=Path, required=True)
    sc.add_argument("--iou-min", type=float, default=0.5)
    sc.add_argument("-o", "--out", type=Path, default=None)
    sc.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main(argv: list[str] | None = None) -> int:
    opts = _build_parser().parse_args(argv)
    if opts.selftest:
        return selftest()
    if not opts.cmd:
        return 1
    cmd = Command(opts.cmd)
    cfg = config.load()
    if cmd is Command.SELECT:
        items = select_houses(
            cfg.data.manual.paths.markup_dir, cfg.data.manual, opts.count, opts.seed
        )
        for idx, item in enumerate(items, start=1):
            print(
                f"IAA-{idx:02d}\t{item.source:16s}\t{item.house_id:24s}\t"
                f"{item.floors}F\t{item.roof_kind.value}"
            )
        return 0
    if cmd is Command.EXPORT:
        items = select_houses(
            cfg.data.manual.paths.markup_dir, cfg.data.manual, opts.count, opts.seed
        )
        manifest = export_pack(items, opts.out, _pdf_dirs_map(cfg), strict=opts.strict)
        raw_houses = manifest["houses"]
        houses = raw_houses if isinstance(raw_houses, list) else []
        copied = sum(1 for h in houses if h["pdf_status"] == PdfStatus.COPIED.value)
        print(
            f"Слепой пакет готов: {opts.out} "
            f"(домов={manifest['count']}, PDF скопировано={copied})"
        )
        return 0
    if cmd is Command.SCORE:
        res = score_directories(opts.ref, opts.ann, iou_min=opts.iou_min)
        text = (
            json.dumps(asdict(res), ensure_ascii=False, indent=2)
            if opts.as_json
            else render_score_markdown(res)
        )
        if opts.out:
            opts.out.write_text(text, encoding="utf-8")
        else:
            print(text)
        return 0
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
