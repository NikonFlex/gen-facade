#!/usr/bin/env python3
"""За́мок типов: `ty check genfacade` против зафиксированного списка диагностик (we#184, этап A).

74 исходных диагностики `ty` (0.0.109) в `pyproject.toml` не чинятся разом: список
`tools/ty-baseline.json` — точный учёт «путь | правило | нормализованное сообщение | сколько».
Скрипт красный, если появилась новая диагностика или запись списка больше не встречается:
список сокращают вместе с починкой, и в конце (этап D) его удаляют — тогда `ty` строгий.

Нормализация сообщения убирает номера строк и столбцов: переезд кода не делает запись новой,
а новый случай того же вида в другом месте — делает.

    python3 tools/ty_gate.py            проверить против списка
    python3 tools/ty_gate.py --update   пересобрать список (когда диагностик стало меньше)
    python3 tools/ty_gate.py --selftest разбор и сравнение на выдуманном выводе
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tools" / "ty-baseline.json"
TARGET = "genfacade"
#: `welta/store.py:112:13: error[not-subscriptable] Cannot subscript ...`
LINE = re.compile(r"^(?P<path>[^:\n]+):\d+:\d+: error\[(?P<rule>[^\]]+)\] (?P<message>.*)$")


def parse(output: str) -> Counter[tuple[str, str, str]]:
    """Диагностики вывода `ty --output-format concise` счётчиком по (путь, правило, сообщение)."""
    found: Counter[tuple[str, str, str]] = Counter()
    for line in output.splitlines():
        match = LINE.match(line.strip())
        if match is not None:
            found[(match["path"], match["rule"], match["message"].strip())] += 1
    return found


def _ty_bin() -> str:
    sibling = Path(sys.executable).parent / "ty"
    return str(sibling) if sibling.is_file() else "ty"


def run_ty() -> Counter[tuple[str, str, str]]:
    # ty из .venv или PATH, аргументы — наши
    proc = subprocess.run([_ty_bin(), "check", TARGET, "--output-format", "concise"],  # noqa: S603
                          cwd=ROOT, capture_output=True, text=True, check=False)
    if proc.returncode not in (0, 1):
        raise SystemExit(f"ty не запустился (код {proc.returncode}):\n{proc.stderr[-2000:]}")
    return parse(proc.stdout + proc.stderr)


def load_baseline() -> Counter[tuple[str, str, str]] | None:
    """Список долга; `None` — списка нет, ty строгий (этап D)."""
    if not BASELINE.exists():
        return None
    data = json.loads(BASELINE.read_text(encoding="utf-8"))
    return Counter({(row["path"], row["rule"], row["message"]): row["count"]
                    for row in data["diagnostics"]})


def dump(found: Counter[tuple[str, str, str]]) -> str:
    rows = [{"path": path, "rule": rule, "message": message, "count": count}
            for (path, rule, message), count in sorted(found.items())]
    return json.dumps({"diagnostics": rows}, ensure_ascii=False, indent=2) + "\n"


def compare(found: Counter, allowed: Counter) -> int:
    """0 — совпало; 1 — новые или устаревшие записи, каждая строкой в выводе."""
    fresh = found - allowed
    stale = allowed - found
    if fresh:
        print("ty: новые диагностики — починить или, если это осознанный долг,"
              " записать в список осознанно:", file=sys.stderr)
        for (path, rule, message), count in sorted(fresh.items()):
            print(f"  + {count}x {path}: [{rule}] {message}", file=sys.stderr)
    if stale:
        print("ty: записи списка больше не встречаются — сократить список (--update):",
              file=sys.stderr)
        for (path, rule, message), count in sorted(stale.items()):
            print(f"  - {count}x {path}: [{rule}] {message}", file=sys.stderr)
    if fresh or stale:
        return 1
    print(f"ty: {sum(found.values())} диагностик — ровно зафиксированный baseline")
    return 0


def expect(ok: bool, what: str) -> None:
    if not ok:
        raise SystemExit(f"ty_gate --selftest: {what}")


def selftest() -> int:
    sample = (
        "welta/a.py:12:5: error[not-subscriptable] Cannot subscript object of type `object`\n"
        "welta/a.py:40:1: error[not-subscriptable] Cannot subscript object of type `object`\n"
        "welta/b.py:1:2: warning[unused-ignore-comment] Unused `ty: ignore` comment\n"
        "Found 2 diagnostics\n"
    )
    found = parse(sample)
    expect(sum(found.values()) == 2, f"строк диагностик не 2: {found}")
    key = ("welta/a.py", "not-subscriptable", "Cannot subscript object of type `object`")
    expect(found[key] == 2, "счётчик повтора той же диагностики")
    expect(compare(found, found) == 0, "совпадение со списком зелёное")
    fresh = found + Counter({("welta/c.py", "invalid-argument-type", "x"): 1})
    expect(compare(fresh, found) == 1, "новая диагностика красная")
    expect(compare(found - Counter({key: 1}), found) == 1, "устаревшая запись красная")
    print("ty_gate: разбор, новые и устаревшие записи — красные, совпадение — зелёное")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    found = run_ty()
    if "--update" in argv:
        BASELINE.write_text(dump(found), encoding="utf-8")
        print(f"ty: список перезаписан — {sum(found.values())} диагностик")
        return 0
    allowed = load_baseline()
    if allowed is None:
        if found:
            print(f"ty: список долга снят, строгий режим — {sum(found.values())} диагностик:",
                  file=sys.stderr)
            for (path, rule, message), count in sorted(found.items()):
                print(f"  {count}x {path}: [{rule}] {message}", file=sys.stderr)
            return 1
        print("ty: строгий режим — 0 диагностик")
        return 0
    return compare(found, allowed)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
