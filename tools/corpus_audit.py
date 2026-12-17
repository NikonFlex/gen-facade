"""Воспроизводимая опись корпуса выпуска или папки примеров (gf#679).

Запуск: python -m tools.corpus_audit PATH --out OUTPUT.json [--pilot PILOT.json].
Архив читается через ZipFile.open без распаковки; Sample разбирается по одному на запись.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zlib
from collections import Counter, defaultdict
from enum import StrEnum
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, LargeZipFile, ZipFile

from genfacade.schema import ElementClass, Sample, Source, Split
from tools import pilot_tasks

MANIFEST_NAME = "manifest.json"
WALL_LIMIT_M = 30.0
MANY_SIDES = 4
ROUND_DIGITS = 3
HIGH_FLOORS = 10


class Provenance(StrEnum):
    """Происхождение поля дома для отчёта описи."""

    LABELED = "labeled"
    LABELED_OR_DEFAULT = "labeled_or_default"
    EXTRACTED = "extracted"
    DEFAULT = "default"
    UNKNOWN = "unknown"
    GENERATED = "generated"


def _is_sample_name(name: str) -> bool:
    return name.endswith(".json") and not name.startswith("_") and name != MANIFEST_NAME


def _load_sample(name: str, data: bytes) -> Sample:
    try:
        return Sample.model_validate_json(data)
    except ValueError as exc:
        raise ValueError(f"{name}: {exc}") from exc


def _read_zip_member(archive: ZipFile, name: str) -> bytes:
    try:
        with archive.open(name) as stream:
            return stream.read()
    except (BadZipFile, LargeZipFile, OSError, EOFError, RuntimeError,
            ValueError, NotImplementedError, zlib.error) as exc:
        raise ValueError(f"{name}: {exc}") from exc


def _iter_zip(path: Path):
    try:
        archive = ZipFile(path)
    except (BadZipFile, LargeZipFile, OSError) as exc:
        raise ValueError(f"{path.name}: архив не читается: {exc}") from exc
    with archive:
        for name in sorted(archive.namelist()):
            if not _is_sample_name(PurePosixPath(name).name):
                continue
            yield name, _load_sample(name, _read_zip_member(archive, name))


def _iter_dir(path: Path):
    files = sorted(
        p for p in path.rglob("*.json") if _is_sample_name(p.name)
    )
    if not files:
        raise ValueError(f"{path}: нет примеров корпуса")
    for file in files:
        display = file.relative_to(path).as_posix()
        try:
            data = file.read_bytes()
        except OSError as exc:
            raise ValueError(f"{display}: {exc}") from exc
        yield display, _load_sample(display, data)


def _iter_samples(path: Path):
    if not path.exists():
        raise ValueError(f"{path}: путь не найден")
    if path.is_dir():
        return _iter_dir(path)
    return _iter_zip(path)


def _digest(value: dict) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _outline_signature(plan) -> tuple | None:
    if plan is None or not plan.outline:
        return None
    points = [(round(x, ROUND_DIGITS), round(y, ROUND_DIGITS)) for x, y in plan.outline]
    x0 = min(x for x, _ in points)
    y0 = min(y for _, y in points)
    return tuple(sorted(
        (round(x - x0, ROUND_DIGITS), round(y - y0, ROUND_DIGITS)) for x, y in points
    ))


def _signatures(sample: Sample) -> tuple[str | None, str, tuple | None]:
    plan_hash = None
    if sample.plan is not None:
        plan_hash = _digest(sample.plan.model_dump(mode="json", exclude={"source"}))
    sheet_hash = _digest(sample.sheet.model_dump(mode="json"))
    return plan_hash, sheet_hash, _outline_signature(sample.plan)


def _count_row(sample: Sample, row: Counter, floors: Counter) -> None:
    facades = sample.sheet.facades
    row["houses"] += 1
    row["walls"] += len(facades)
    row["with_text"] += int(bool(sample.texts))
    row["stepped"] += int(any(f.runs for f in facades))
    row["over30"] += int(any(f.side.length_m > WALL_LIMIT_M for f in facades))
    row["no_windows"] += int(not any(
        e.cls is ElementClass.WINDOW for f in facades for e in f.elements
    ))
    row["over4"] += int(len(facades) > MANY_SIDES)
    floors[str(sample.sheet.spec.floors)] += 1


# Ключи описи — имена полей отчёта. Значение по источнику подтверждают
# manual._spec, manual._trim и buildingnet.extract._spec.
_FIELD_ORIGINS = {
    "building_type": (Provenance.DEFAULT, Provenance.DEFAULT),
    "door": (Provenance.LABELED_OR_DEFAULT, Provenance.DEFAULT),
    "floors": (Provenance.LABELED, Provenance.EXTRACTED),
    "materials": (Provenance.LABELED, Provenance.DEFAULT),
    "roof": (Provenance.LABELED, Provenance.DEFAULT),
    "style": (Provenance.LABELED, Provenance.UNKNOWN),
    "texts": (Provenance.LABELED, Provenance.UNKNOWN),
}


def _record_fields(sample: Sample, stats: dict) -> None:
    spec = sample.sheet.spec
    values = {
        "building_type": spec.building_type.value,
        "roof": spec.roof.kind.value,
        "materials": tuple(sorted({m.kind for m in spec.materials})),
        "door": spec.trim.door,
        "floors": spec.floors,
        "style": spec.style.strip() or None,
    }
    for field, value in values.items():
        if not value:
            continue
        stats[field]["filled"] += 1
        stats[field]["values"].add(value)


class _ScanState:
    def __init__(self) -> None:
        self.rows: dict = defaultdict(Counter)
        self.floors: dict = defaultdict(Counter)
        self.seen: dict = defaultdict(
            lambda: {"splits": set(), "houses": set(), "sources": set()}
        )
        self.hashes: dict = {}
        self.house_keys: set = set()
        self.fields: dict = defaultdict(
            lambda: defaultdict(lambda: {"filled": 0, "values": set()})
        )
        self.pilot: list[Sample] = []

    def add(self, sample: Sample) -> None:
        key = (sample.source, sample.split)
        house_key = (sample.source, sample.split, sample.id)
        if house_key in self.house_keys:
            raise ValueError(
                f"{sample.source.value}/{sample.split.value}: повторяется id {sample.id}"
            )
        self.house_keys.add(house_key)
        _count_row(sample, self.rows[key], self.floors[key])
        _record_fields(sample, self.fields[sample.source])
        plan_hash, sheet_hash, outline = _signatures(sample)
        hash_key = f"{sample.source.value}/{sample.split.value}/{sample.id}"
        self.hashes[hash_key] = {"plan": plan_hash, "sheet": sheet_hash}
        entries = [("id", sample.id), ("plan_hash", plan_hash), ("sheet_hash", sheet_hash)]
        if outline is not None:
            entries.append(("outline", outline))
        for kind, value in entries:
            if value is None:
                continue
            cell = self.seen[(kind, value)]
            cell["splits"].add(sample.split)
            cell["houses"].add(sample.id)
            cell["sources"].add(sample.source)


def _scan(path: Path, keep_pilot: bool = False) -> tuple[dict, list[Sample]]:
    state = _ScanState()
    count = 0
    for _, sample in _iter_samples(path):
        count += 1
        state.add(sample)
        if keep_pilot:
            state.pilot.append(sample)
    if count == 0:
        raise ValueError(f"{path}: нет примеров корпуса")
    return _build_report(state), state.pilot


def _build_groups(state: _ScanState) -> dict:
    groups: dict = {}
    keys = sorted(state.rows, key=lambda key: (key[0].value, key[1].value))
    for source, split in keys:
        data = dict(state.rows[(source, split)])
        floors = state.floors[(source, split)]
        data["floors"] = {name: floors[name] for name in sorted(floors, key=int)}
        data["with_text_share"] = round(data["with_text"] / data["houses"], 6)
        groups.setdefault(source.value, {})[split.value] = data
    return groups


def _field_origin(source: Source, field: str, filled: int, values: set) -> Provenance:
    if not filled:
        return Provenance.UNKNOWN
    if source is Source.SYNTHETIC:
        return Provenance.GENERATED
    manual, buildingnet = _FIELD_ORIGINS[field]
    if source is Source.MANUAL:
        return manual
    if source is Source.BUILDINGNET:
        if buildingnet is Provenance.DEFAULT and len(values) != 1:
            return Provenance.UNKNOWN
        return buildingnet
    return Provenance.UNKNOWN


def _build_provenance(state: _ScanState) -> dict:
    text_filled: Counter = Counter()
    for (source, _), row in state.rows.items():
        text_filled[source] += row["with_text"]
    out: dict = {}
    for source in sorted(state.fields, key=lambda item: item.value):
        stats = state.fields[source]
        fields = {}
        for field in _FIELD_ORIGINS:
            if field == "texts":
                filled, values = text_filled[source], set()
            else:
                cell = stats[field]
                filled, values = cell["filled"], cell["values"]
            fields[field] = _field_origin(source, field, filled, values).value
        out[source.value] = fields
    return out


def _leak_entry(kind: str, value, cell: dict) -> dict:
    shown = [[x, y] for x, y in value] if kind == "outline" else value
    sources = sorted(source.value for source in cell["sources"])
    return {
        "source": sources[0],
        "sources": sources,
        "kind": kind,
        "value": shown,
        "splits": sorted(split.value for split in cell["splits"]),
        "houses": sorted(cell["houses"]),
    }


def _build_leaks(seen: dict) -> tuple[list[dict], list[dict]]:
    entries = []
    for (kind, value), cell in seen.items():
        if len(cell["splits"]) <= 1:
            continue
        entry = _leak_entry(kind, value, cell)
        order = (entry["sources"], entry["kind"], json.dumps(entry["value"]), entry["splits"])
        entries.append((order, kind, entry))
    errors, warnings = [], []
    for _, kind, entry in sorted(entries, key=lambda item: item[0]):
        if kind != "outline" and Split.TEST.value in entry["splits"]:
            errors.append(entry)
        else:
            warnings.append(entry)
    return errors, warnings


def _limitations(groups: dict) -> list[str]:
    out = []
    manual_key, val_key, test_key = Source.MANUAL.value, Split.VAL.value, Split.TEST.value
    manual = groups[manual_key] if manual_key in groups else {}
    if val_key in manual and test_key in manual:
        val, test = manual[val_key], manual[test_key]
        out.append(
            f"manual: ступенчатых в val {val['stepped']} из {val['houses']}, "
            f"в test {test['stepped']} из {test['houses']} — сложные дома test "
            "в пилот не переносятся"
        )
    for source in sorted(groups):
        for split in sorted(groups[source]):
            row = groups[source][split]
            for floors, count in row["floors"].items():
                if int(floors) > HIGH_FLOORS:
                    out.append(
                        f"{source}/{split}: {count} дом(ов) с floors={floors} — "
                        "проверить вручную"
                    )
    return out


def _build_report(state: _ScanState) -> dict:
    groups = _build_groups(state)
    errors, warnings = _build_leaks(state.seen)
    return {
        "groups": groups,
        "field_provenance": _build_provenance(state),
        "leak_errors": errors,
        "leak_warnings": warnings,
        "hashes": dict(sorted(state.hashes.items())),
        "limitations": _limitations(groups),
    }


def audit(path: Path) -> dict:
    """Опись архива или папки корпуса; при повреждённом примере — ValueError с именем."""
    report, _ = _scan(Path(path), keep_pilot=False)
    return report


def _guard_target(target: Path, source: Path) -> None:
    resolved = target.resolve()
    root = source.resolve()
    if resolved == root or (root.is_dir() and resolved.is_relative_to(root)):
        raise ValueError(f"выход {target} поверх входа {source}: корпус не изменяется")


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8")


def _pilot_leak_error(report: dict) -> str | None:
    errors = report["leak_errors"]
    if not errors:
        return None
    ids = sorted({house for entry in errors for house in entry["houses"]})
    kinds = sorted({entry["kind"] for entry in errors})
    return (
        f"пилот не записан: в корпусе утечки с test ({len(errors)}: {', '.join(kinds)}), "
        f"дома: {', '.join(ids)}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Опись корпуса и пилот заданий (gf#679)")
    parser.add_argument("path", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", type=Path)
    args = parser.parse_args(argv)
    try:
        _guard_target(args.out, args.path)
        if args.pilot is not None:
            if args.pilot.resolve() == args.out.resolve():
                raise ValueError("--pilot и --out указывают на один файл")
            _guard_target(args.pilot, args.path)
        report, samples = _scan(args.path, keep_pilot=args.pilot is not None)
        _write_json(args.out, report)
        if args.pilot is not None:
            if error := _pilot_leak_error(report):
                raise ValueError(error)
            tasks = pilot_tasks.generate(samples)
            pilot_tasks.validate_pilot(tasks, samples)
            _write_json(args.pilot, tasks)
    except (ValueError, OSError) as exc:
        print(f"ошибка: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
