"""Точка входа CLI `python3 -m research_memory`, порождаемая из contract.json."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from research_memory import codegen
from research_memory.ci_check import check_research_diff
from research_memory.generated.cli_spec import CLI_COMMANDS, CliArgDict
from research_memory.inventory import build_inventory
from research_memory.mcp import serve_stdio
from research_memory.service import MemoryService
from research_memory.state import MemoryRefusal


def _add_cli_arg(cmd_parser: argparse.ArgumentParser, arg: CliArgDict) -> None:
    if "action" in arg:
        if "default" in arg:
            cmd_parser.add_argument(
                arg["name"], action=arg["action"], default=arg["default"], help=arg["help"]
            )
        else:
            cmd_parser.add_argument(arg["name"], action=arg["action"], help=arg["help"])
        return
    arg_type = int if arg.get("type") == "int" else str
    choices = arg.get("choices")
    if arg["name"].startswith("-"):
        req = arg.get("required", False)
        if "default" in arg:
            cmd_parser.add_argument(
                arg["name"], type=arg_type, default=arg["default"], choices=choices,
                required=req, help=arg["help"],
            )
        else:
            cmd_parser.add_argument(
                arg["name"], type=arg_type, choices=choices, required=req, help=arg["help"]
            )
        return
    if "default" in arg:
        cmd_parser.add_argument(
            arg["name"], type=arg_type, default=arg["default"], choices=choices, help=arg["help"]
        )
    else:
        cmd_parser.add_argument(arg["name"], type=arg_type, choices=choices, help=arg["help"])


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research_memory", description="Память исследований (gf#942)"
    )
    parser.add_argument("--repo-root", default=".", help="Корень репозитория.")
    parser.add_argument("--state-dir", default="", help="Каталог БД (для тестов и изоляции).")
    sub = parser.add_subparsers(dest="command", required=True)
    for spec in CLI_COMMANDS:
        cmd_parser = sub.add_parser(spec["name"], help=spec["help"])
        for arg in spec["args"]:
            _add_cli_arg(cmd_parser, arg)
    return parser


def _split_managed_command(argv: list[str]) -> tuple[list[str], list[str]]:
    if "--" not in argv:
        return argv, []
    idx = argv.index("--")
    return argv[:idx], argv[idx + 1 :]


def _cmd_codegen(args: argparse.Namespace) -> int:
    if args.check:
        drift = codegen.check_generated()
        if drift:
            print("\n".join(drift), file=sys.stderr)
            return 1
        print("ok: generated contracts match contract.json")
        return 0
    written = codegen.write_all()
    print(f"generated {len(written)} files")
    return 0


def _print_json(payload: object) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _cmd_inventory(args: argparse.Namespace, repo_root: Path) -> int:
    report = build_inventory(repo_root=repo_root, archives=[Path(p) for p in args.archive])
    if args.json:
        _print_json(report.model_dump(mode="json"))
        return 0
    print(
        f"items={len(report.items)} saved={report.duplicate_locations_saved}"
        f" missing={len(report.missing_archives)}"
    )
    return 0


def _cmd_search(args: argparse.Namespace, svc: MemoryService) -> int:
    hits = svc.search(args.query, limit=args.limit, mode=args.mode)
    if args.json:
        _print_json({"hits": [h.model_dump(mode="json") for h in hits]})
        return 0
    for hit in hits:
        print(f"[{hit.score}] {hit.path} — {hit.title}")
    return 0


def _cmd_gaps(args: argparse.Namespace, svc: MemoryService) -> int:
    report = svc.gap_map()
    if args.json:
        _print_json(report.model_dump(mode="json"))
        return 0
    for row in report.topics:
        print(
            f"P{row.priority} {row.topic}: synth={row.synthetic_count}"
            f" real={row.real_count} ({row.priority_reason})"
        )
    return 0


def _cmd_run(args: argparse.Namespace, svc: MemoryService, tail_cmd: list[str]) -> int:
    code, run = svc.run_managed(
        question=args.question,
        method=args.method,
        command=tail_cmd,
        dataset_split=args.dataset_split,
        seed=args.seed,
        executor=args.executor or os.environ.get("USER", "local-executor"),
        diff_description=args.diff,
        reproduces_run_id=args.reproduces,
        reason=args.reason,
        retry_of_run_id=args.retry_of,
        check_id=args.check_id or None,
    )
    print(f"run_id={run.run_id} state={run.state.value} exit_code={code}")
    return code


def _cmd_precheck(args: argparse.Namespace, svc: MemoryService, repo_root: Path) -> int:
    protocol = json.loads(args.protocol_json) if args.protocol_json else None
    chk = svc.precheck(
        query=args.query,
        protocol=protocol,
        executor=args.executor or os.environ.get("USER", "local-executor"),
        worktree=str(repo_root),
        limit=args.limit,
    )
    _print_json(chk.model_dump(mode="json"))
    return 0


def _cmd_record_review(args: argparse.Namespace, svc: MemoryService) -> int:
    rec = svc.record_review(
        title=args.title,
        body=args.body,
        source_path=args.source_path,
        locator=args.locator,
        quote=args.quote,
        applicability=args.applicability,
        revision_trigger=args.revision_trigger,
        limitations=args.limitations,
        topic=args.topic,
        evidence_scope=args.evidence_scope,
        check_id=args.check_id,
    )
    _print_json(rec.model_dump(mode="json"))
    return 0


def _cmd_verify_citation(args: argparse.Namespace, svc: MemoryService) -> int:
    check = svc.verify_citation(
        record_id=args.record_id,
        source_path=args.source_path,
        quote=args.quote,
        locator=args.locator,
    )
    print(json.dumps(check.model_dump(mode="json"), ensure_ascii=False))
    return 0


def _cmd_check_diff(
    args: argparse.Namespace, repo_root: Path, state_dir: Path | None
) -> int:
    findings = check_research_diff(
        repo_root=repo_root, changed_paths=list(args.path), state_dir=state_dir
    )
    for item in findings:
        print(f"{item.kind}: {item.message}", file=sys.stderr)
    return 1 if findings else 0


def _dispatch(
    args: argparse.Namespace,
    svc: MemoryService,
    repo_root: Path,
    state_dir: Path | None,
    tail_cmd: list[str],
) -> int:
    handlers = {
        "codegen": lambda: _cmd_codegen(args),
        "build": lambda: (print(f"indexed {svc.build_index()} documents -> {svc.state_dir}") or 0),
        "inventory": lambda: _cmd_inventory(args, repo_root),
        "search": lambda: _cmd_search(args, svc),
        "context": lambda: (
            print(
                svc.precheck(
                    query=args.query,
                    executor=os.environ.get("USER", "local-executor"),
                    worktree=str(repo_root),
                    limit=args.limit,
                ).context_text
            )
            or 0
        ),
        "gaps": lambda: _cmd_gaps(args, svc),
        "run": lambda: _cmd_run(args, svc, tail_cmd),
        "precheck": lambda: _cmd_precheck(args, svc, repo_root),
        "record-review": lambda: _cmd_record_review(args, svc),
        "verify-citation": lambda: _cmd_verify_citation(args, svc),
        "check-diff": lambda: _cmd_check_diff(args, repo_root, state_dir),
        "mcp": lambda: serve_stdio(repo_root=repo_root, state_dir=state_dir),
    }
    handler = handlers.get(args.command)
    return handler() if handler is not None else 2


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    cli_args, tail_cmd = _split_managed_command(raw)
    args = _build_parser().parse_args(cli_args)
    repo_root = Path(args.repo_root).resolve()
    state_dir = Path(args.state_dir) if args.state_dir else None
    svc = MemoryService(repo_root=repo_root, state_dir=state_dir)
    try:
        return _dispatch(args, svc, repo_root, state_dir, tail_cmd)
    except MemoryRefusal as exc:
        print(f"REFUSAL [{exc.code.value}]: {exc.message}", file=sys.stderr)
        if exc.details:
            print(json.dumps(exc.details, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
