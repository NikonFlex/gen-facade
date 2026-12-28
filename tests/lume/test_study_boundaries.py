"""Проверка границ команды dataset и проекции разметки в модель."""

from dataclasses import replace
from math import inf

import pytest


def test_series_requires_exclusive_input_and_nonnegative_seed(tmp_path):
    from lume import cli

    config = tmp_path / "series.json"
    config.write_text('{"mode":"balanced","count":1}')
    output = tmp_path / "output"
    flags = ["dataset", "--config", str(config), "--output", str(output)]
    for extra in ([], ["--seed", "-1"], ["--seed", "0", "--input", str(config)]):
        assert cli.dispatch([*flags, *extra, "--check"]).reason is cli.Outcome.ARGUMENTS
    assert not output.exists()


def test_series_check_protects_existing_directory(tmp_path, capsys):
    from lume import cli

    config = tmp_path / "series.json"
    config.write_text('{"mode":"balanced","count":1}')
    output = tmp_path / "existing"
    args = ["dataset", "--config", str(config), "--output", str(output), "--seed", "0", "--check"]
    assert cli.dispatch(args).exit_code == 0
    output.mkdir()
    assert cli.dispatch(args).reason is cli.Outcome.VALIDATION
    assert str(output) in capsys.readouterr().err
    assert not list(output.iterdir())


def test_series_executor_validates_direct_request(tmp_path):
    from lume import cli

    command = cli.build_parser().parse_args(["dataset"]).command
    request = cli.CommandRequest(command, None, (), config=tmp_path / "absent.json")
    for args in (replace(request, seed=3), replace(request, output=tmp_path)):
        assert cli.default_executor(args) is cli.Outcome.ARGUMENTS


@pytest.fixture(scope="module")
def blank_layout():
    from lume import contracts, data
    from lume.data.cottages import Dimensions, flat_site, house_spec, plan_for_size
    from lume.data.study import Layout

    recipe = data.Recipe(full_storeys=2)
    return Layout(
        plan=plan_for_size(recipe, Dimensions(10, 8, 3)),
        windows=(),
        spec=house_spec(recipe, contracts.make_rng(3)),
        site=flat_site(),
        seed=3,
    )


def test_validation_alone_cannot_train(blank_layout):
    from lume import data
    from lume.pipeline import corpus

    row = blank_layout.record(data.Split.VAL)
    with pytest.raises(ValueError, match="Пустой TRAIN"):
        corpus.prepare([row])


def test_axes_require_upper_floor_on_every_wall(blank_layout):
    from lume.pipeline.study import compile_plan

    layout = blank_layout
    axes = {(w.wall_id, level): (2.0,) for w in layout.plan.walls for level in (1, 2)}
    del axes[layout.plan.walls[-1].wall_id, 2]
    with pytest.raises(ValueError, match="ряд для каждой стены и этажа"):
        compile_plan(layout.plan, layout.spec, layout.site, axes=axes)


def test_projection_rejects_empty_slot_and_joint_infeasibility(blank_layout):
    from lume import data
    from lume.pipeline.study import compile_plan, project

    layout = blank_layout
    compiled = compile_plan(layout.plan, layout.spec, layout.site)
    valid = project(compiled, ())
    key, slot = next(iter(compiled.slots.items()))
    blocked = replace(slot, blocked=(True,) * len(slot.pool))
    with pytest.raises(data.UncertifiedCase, match="Пустой домен") as error:
        project(replace(compiled, slots={**compiled.slots, key: blocked}), ())
    assert key in str(error.value)

    def reject_target(step, path):
        assert step == 3 and path == valid
        return -inf

    problem = replace(compiled.problem, log_potential=reject_target)
    with pytest.raises(data.UncertifiedCase, match="Недопустимая проекция"):
        project(replace(compiled, problem=problem), ())
