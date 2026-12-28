"""Команды реестра LUME. Исполнитель подключается точкой сборки конвейера."""

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from lume import __version__
from lume.contracts import RefusalCode
from lume.contracts.migration_registry import CliCommandSpec, load_interface_registry


class Outcome(StrEnum):
    SUCCESS = "success"
    ARGUMENTS = "invalid_arguments"
    VALIDATION = "validation_error"
    MISSING_WEIGHTS = "missing_weights"
    EXECUTION = "execution_error"
    UNAVAILABLE = "pipeline_unavailable"


@dataclass(frozen=True)
class CommandRequest:
    command: CliCommandSpec
    source: Path | None
    flags: tuple[str, ...]
    output: Path | None = None
    brief: str = ""
    style: int = 1
    seed: int | None = None
    port: int = 18765
    config: Path | None = None


type Executor = Callable[[CommandRequest], Outcome | RefusalCode]


@dataclass(frozen=True)
class CommandResult:
    reason: Outcome | RefusalCode

    @property
    def exit_code(self) -> int:
        if self.reason is Outcome.SUCCESS:
            return 0
        return 2 if self.reason is Outcome.ARGUMENTS else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lume", allow_abbrev=False)
    parser.add_argument("-V", "--version", action="version", version=f"lume {__version__}")
    commands = parser.add_subparsers(required=True)
    for spec in load_interface_registry().cli_commands:
        sub = commands.add_parser(
            spec.name, help=spec.summary, description=spec.summary, allow_abbrev=False
        )
        sub.set_defaults(command=spec)
        sub.add_argument(
            "--check",
            "--dry-run",
            action="store_true",
            help="Проверить аргументы и доступность входа без запуска.",
        )
        sub.set_defaults(config=None)
        if spec.name == "dataset":
            sub.add_argument(
                "--config", type=Path, help="JSON серии планов, нужны --seed и новый --output"
            )
        sub.add_argument("--input", type=Path, help="Входной файл команды")
        sub.add_argument("--output", type=Path, help="Каталог результата и report.json")
        sub.add_argument("--style", type=int, choices=range(1, 25), default=1)
        sub.add_argument("--brief", default="")
        sub.add_argument("--seed", type=int)
        sub.add_argument("--port", type=int, default=18765)
        for flag in spec.required_flags:
            sub.add_argument(flag, action="store_true", required=True)
    return parser


def _execute(args: argparse.Namespace, executor: Executor | None) -> Outcome | RefusalCode:
    source: Path | None = args.input
    if source is not None and not (source.is_file() and os.access(source, os.R_OK)):
        return Outcome.VALIDATION
    if args.config is not None and (
        source is not None or args.output is None or args.seed is None or args.seed < 0
    ):
        return Outcome.ARGUMENTS
    if args.check:
        return (
            _check_series(args.config, args.output) if args.config is not None else Outcome.SUCCESS
        )
    request = CommandRequest(
        args.command,
        source,
        args.command.required_flags,
        args.output,
        args.brief,
        args.style,
        args.seed,
        args.port,
        args.config,
    )
    try:
        reason = (default_executor if executor is None else executor)(request)
    except ValueError:
        return Outcome.VALIDATION
    except (OSError, RuntimeError):
        return Outcome.EXECUTION
    return reason if isinstance(reason, Outcome | RefusalCode) else Outcome.EXECUTION


def _check_series(path: Path, output: Path) -> Outcome:
    from lume.data.series import Sampler, SeriesConfig, exclusions

    try:
        config = SeriesConfig.model_validate_json(path.read_bytes())
        Sampler(config, 0)
        exclusions(config)
        if output.exists():
            raise ValueError(f"Каталог уже существует: {output}")
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return Outcome.VALIDATION
    return Outcome.SUCCESS


def _series(path: Path, seed: int, output: Path) -> Outcome:
    from lume.data.series import SeriesConfig, export_series

    try:
        config = SeriesConfig.model_validate_json(path.read_bytes())
        prepare = None
        if config.verify_training:
            from lume.pipeline import corpus

            prepare = corpus.prepare
        export_series(config, seed, output, prepare=prepare)
    except (ValueError, OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        raise
    return Outcome.SUCCESS


def default_executor(request: CommandRequest) -> Outcome | RefusalCode:
    if request.config is not None:
        if request.seed is None or request.output is None:
            return Outcome.ARGUMENTS
        return _series(request.config, request.seed, request.output)
    from .executor import execute

    return execute(request)


def dispatch(argv: Sequence[str], executor: Executor | None = None) -> CommandResult:
    """Разобрать вызов без выхода из процесса. Проверка не передаёт управление исполнителю."""
    try:
        args = build_parser().parse_args(argv if argv else ["--help"])
    except SystemExit as stop:
        return CommandResult(Outcome.ARGUMENTS if stop.code else Outcome.SUCCESS)
    return CommandResult(_execute(args, executor))


def main(argv: Sequence[str] | None = None, executor: Executor | None = None) -> int:
    result = dispatch(sys.argv[1:] if argv is None else argv, executor)
    if result.exit_code == 1:
        print(result.reason.value, file=sys.stderr)
    return result.exit_code


__all__ = [
    "CommandRequest",
    "CommandResult",
    "Executor",
    "Outcome",
    "build_parser",
    "default_executor",
    "dispatch",
    "main",
]
