"""Приёмка команд через тот же диспетчер, что и у установленного lume."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from lume import __version__
from lume.contracts import RefusalCode
from lume.contracts.migration_registry import load_interface_registry


def _dispatch_api():
    from lume import cli

    if not hasattr(cli, "dispatch"):
        pytest.fail("lume.cli.dispatch отсутствует")
    return cli


def _command_tree(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None for p in root.rglob("*")}


def test_cli_registry_routes_exact_requests(tmp_path):
    cli = _dispatch_api()
    source = tmp_path / "house.svg"
    source.write_text("<svg/>")
    commands = load_interface_registry().cli_commands
    assert len(commands) == 20
    for cmd in commands:
        execute = Mock(return_value=cli.Outcome.SUCCESS)
        args = [cmd.name, *cmd.required_flags, "--input", str(source)]
        result = cli.dispatch(args, execute)
        assert result.exit_code == 0 and result.reason is cli.Outcome.SUCCESS
        execute.assert_called_once()
        request = execute.call_args.args[0]
        assert isinstance(request, cli.CommandRequest)
        assert request.command == cmd and request.source == source
        assert request.flags == tuple(cmd.required_flags)
        assert cli.dispatch(args).reason is not cli.Outcome.UNAVAILABLE


@pytest.mark.parametrize("flag", ["--check", "--dry-run"])
def test_cli_checks_read_only(flag, tmp_path, monkeypatch):
    cli = _dispatch_api()
    monkeypatch.chdir(tmp_path)
    Path("nested").mkdir()
    source = Path("nested/plan")
    source.write_bytes(b"untouched")
    before = _command_tree(tmp_path)
    writer = Mock(side_effect=AssertionError("execution during check"))
    for cmd in load_interface_registry().cli_commands:
        args = [cmd.name, *cmd.required_flags, flag, "--input"]
        assert cli.main([*args, str(source)], writer) == 0
        bad = cli.dispatch([*args, "missing"], writer)
        assert bad.exit_code == 1 and bad.reason is cli.Outcome.VALIDATION
        assert _command_tree(tmp_path) == before
    writer.assert_not_called()


def test_cli_invalid_syntax_never_runs():
    cli = _dispatch_api()
    writer = Mock()
    for cmd in load_interface_registry().cli_commands:
        assert cli.main([cmd.name, *cmd.required_flags, "--unknown-flag"], writer) == 2
        for missing in cmd.required_flags:
            other = [f for f in cmd.required_flags if f != missing]
            assert cli.main([cmd.name, *other], writer) == 2
    for args in (["bad"], ["run", "--che"], ["run", "--collect"], ["run", "--input"]):
        assert cli.dispatch(args, writer).reason is cli.Outcome.ARGUMENTS
    writer.assert_not_called()


def test_cli_process_and_help(capsys, monkeypatch):
    cli = _dispatch_api()
    assert Path(cli.__file__).name == "__init__.py"
    monkeypatch.setattr("sys.argv", ["lume", "--version"])
    assert cli.main() == 0
    assert capsys.readouterr().out.strip() == f"lume {__version__}"
    for args in ([], ["--help"]):
        assert cli.main(args) == 0
        output = capsys.readouterr().out
        assert all(c.name in output for c in load_interface_registry().cli_commands)
    assert cli.main(["serve", "--help"]) == 0
    assert "--markup" in capsys.readouterr().out
    assert cli.main(["run", "--check"]) == 0
    assert cli.main(["run"]) == 1
    assert cli.Outcome.VALIDATION.value in capsys.readouterr().err


def test_cli_failure_reasons(capsys):
    cli = _dispatch_api()
    reasons = [
        *RefusalCode,
        cli.Outcome.VALIDATION,
        cli.Outcome.MISSING_WEIGHTS,
        cli.Outcome.EXECUTION,
    ]
    assert len(set(reasons)) == len(reasons)
    for reason in reasons:
        executor = Mock(return_value=reason)
        result = cli.dispatch(["run"], executor)
        assert result.exit_code == 1 and result.reason is reason
        assert cli.main(["run"], executor) == 1
        assert reason.value in capsys.readouterr().err
    for error, expected in [
        (ValueError(), cli.Outcome.VALIDATION),
        (OSError(), cli.Outcome.EXECUTION),
        (RuntimeError(), cli.Outcome.EXECUTION),
    ]:
        assert cli.dispatch(["train"], Mock(side_effect=error)).reason is expected
    assert cli.dispatch(["run"], Mock(return_value=None)).reason is cli.Outcome.EXECUTION
