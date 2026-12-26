#!/usr/bin/env python3
"""Единый прогон самопроверок `--selftest` в одном процессе Python.

Заменяет ~20 последовательных «python3 tools/<x>.py --selftest» в `check.sh`: каждый такой
запуск стартует отдельный интерпретатор Python и заново импортирует общие модули. Здесь каждый
прибор импортируется один раз, и его `selftest()` вызывается напрямую; требующие изоляции
(`guard`) идут подпроцессом.

    python3 tools/selftests.py
    python3 tools/selftests.py --quiet   печатать только упавшие и итог
"""

from __future__ import annotations

import contextlib
import importlib
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT), str(ROOT / "tools")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from tools.script_common import git_env  # noqa: E402

#: (название в отчёте, модуль с `selftest() -> int`). Новый прибор добавляют сюда.
MODULES: tuple[tuple[str, str], ...] = (
    ("agent_rules.py --selftest", "tools.agent_rules"),
    ("archive_v1_legacy.py --selftest", "tools.archive_v1_legacy"),
    ("backlog.py --selftest", "tools.backlog"),
    ("bb_tree.py --selftest", "tools.bb.bb_tree"),
    ("blind_density_probe.py --selftest", "tools.blind_density_probe"),
    ("build_metrics_hub.py --selftest", "tools.build_metrics_hub"),
    ("changelog.py --selftest", "tools.changelog"),
    ("claude_hooks.py --selftest", "tools.claude_hooks"),
    ("clean_contour_jev.py --selftest", "tools.clean_contour_jev"),
    ("closing_words.py --selftest", "tools.closing_words"),
    ("commit_check.py --selftest", "tools.commit_check"),
    ("context_budget.py --selftest", "tools.context_budget"),
    ("context_check.py --selftest", "tools.context_check"),
    ("e2e_pilot.py --selftest", "tools.e2e_pilot"),
    ("facadebench_defects.py --selftest", "tools.facadebench_defects"),
    ("fpsr.py --selftest", "tools.fpsr"),
    ("gen_ontology.py --selftest", "tools.gen_ontology"),
    ("gen_openapi_ts.py --selftest", "tools.gen_openapi_ts"),
    ("iaa_pack.py --selftest", "tools.iaa_pack"),
    ("import_contracts.py --selftest", "tools.import_contracts"),
    ("jev_receipt_gate.py --selftest", "tools.jev_receipt_gate"),
    ("lume_ast_guards.py --selftest", "tools.lume_ast_guards"),
    ("materials.py --selftest", "tools.materials"),
    ("nightly_audit.py --selftest", "tools.nightly_audit"),
    ("paths_check.py --selftest", "tools.paths_check"),
    ("post_merge.py --selftest", "tools.post_merge"),
    ("pr_link.py --selftest", "tools.pr_link"),
    ("pr_red_gate.py --selftest", "tools.pr_red_gate"),
    ("pr_spec_gate.py --selftest", "tools.pr_spec_gate"),
    ("req_status.py --selftest", "tools.req_status"),
    ("scenario.py --selftest", "tools.scenario_selftest"),
    ("secret_scan.py --selftest", "tools.secret_scan"),
    ("source_check.py --selftest", "tools.source_check"),
    ("spec_check.py --selftest", "tools.spec_check"),
    ("task_links.py --selftest", "tools.task_links"),
    ("tg_export.py --selftest", "tools.tg_export"),
    ("tg_inbox.py --selftest", "tools.tg_inbox"),
    ("tg_notify.py --selftest", "tools.tg_notify"),
    ("tg_ping.py --selftest", "tools.tg_ping"),
    ("ty_gate.py --selftest", "tools.ty_gate"),
)

SUBPROCESSES: tuple[tuple[str, list[str]], ...] = (
    ("guard.py --selftest", [sys.executable, ".agents/guards/guard.py", "--selftest"]),
)


def _run_module(module_name: str) -> tuple[int, str]:
    buf = io.StringIO()
    try:
        mod = importlib.import_module(module_name)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = int(mod.selftest() or 0)
    except BaseException as exc:  # noqa: BLE001 — поймать падение любого прибора и продолжить
        return 1, f"{buf.getvalue()}{type(exc).__name__}: {exc}\n"
    return code, buf.getvalue()


def _run_subprocess(cmd: list[str]) -> tuple[int, str]:
    done = subprocess.run(  # noqa: S603 — фиксированный список в этом файле
        cmd, cwd=ROOT, capture_output=True, text=True, check=False, env=git_env(),
    )
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def run_all(*, quiet: bool = False) -> int:
    failed = 0
    jobs = [
        *((name, lambda m=mod: _run_module(m)) for name, mod in MODULES),
        *((name, lambda c=cmd: _run_subprocess(c)) for name, cmd in SUBPROCESSES),
    ]
    for name, fn in jobs:
        code, out = fn()
        if code == 0:
            if not quiet:
                print(f"ok    {name}")
        else:
            failed += 1
            print(f"FAIL  {name}")
            for line in out.splitlines()[-25:]:
                print(f"      {line}")
    print(f"selftests: {len(jobs) - failed}/{len(jobs)} пройдено")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    return run_all(quiet="--quiet" in args)


if __name__ == "__main__":
    sys.exit(main())
