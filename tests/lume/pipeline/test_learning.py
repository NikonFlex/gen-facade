"""gf#904. Проверяем действительные веса и физику, раздельные данные и публикацию."""

import hashlib
import json
from dataclasses import replace
from importlib import import_module
from itertools import pairwise, product
from pathlib import Path

import pytest
from pydantic import ValidationError

from lume import contracts, data, inference, metrics_core, model


def _training_api():
    from lume import pipeline

    if not hasattr(pipeline, "train_sft"):
        pytest.fail("gf#904: не реализовано обучение WallTransformer")
    return pipeline.training


def _record(seed, split=data.Split.TRAIN, *, forged=False):
    case = data.synthesize_case(seed, contracts.make_rng(seed), metrics_core.total_flux_ulx)
    inputs = case.inputs.model_copy(update={"seed": seed + 1}) if forged else case.inputs
    raw = inputs.model_dump_json().encode()
    pin = data.SourcePin(
        source_id="cottages", version="1", body_sha256=hashlib.sha256(raw).hexdigest()
    )
    return data.Record(split, pin, lambda: raw)


def _options(api, folder, **kwargs):
    return api.TrainingOptions(output=folder, queue=folder.parent, seed=123, **kwargs)


def _fit(api, directory, rows, arch=model.Architecture.MASKGIT):
    return api.train_sft(rows, model.ModelConfig.compact(arch), _options(api, directory))


def test_job_transition_matrix_and_refusal_codes():
    api = _training_api()
    state, event = api.JobState, api.JobEvent
    allowed = {
        (state.QUEUED, event.START): state.RUNNING,
        (state.RUNNING, event.COMPLETE): state.DONE,
        (state.RUNNING, event.FAIL): state.FAILED,
    }
    for old, action in product(state, event):
        reason = api.JobRefusal.BUSY
        job = api.TrainingJob(state=old, refusal=reason if old is state.FAILED else None)
        code = reason if action is event.FAIL else None
        if (old, action) in allowed:
            new = api.advance_training_job(job, action, refusal=code)
            assert new.state is allowed[old, action] and new.refusal is code
            assert job.state is old
        else:
            with pytest.raises(ValueError):
                api.advance_training_job(job, action, refusal=code)


def test_job_invariants():
    api = _training_api()
    job = api.TrainingJob()
    with pytest.raises(ValidationError):
        job.state = api.JobState.DONE
    with pytest.raises(ValidationError):
        api.TrainingJob(extra=True)
    with pytest.raises(ValueError):
        api.TrainingJob(state=api.JobState.FAILED)
    with pytest.raises(ValueError):
        api.advance_training_job(job, api.JobEvent.START, refusal=api.JobRefusal.BUSY)
    with pytest.raises(ValueError):
        api.advance_training_job(
            api.advance_training_job(job, api.JobEvent.START), api.JobEvent.FAIL
        )


def test_exclusive_device_queue_releases_on_error(tmp_path):
    api = _training_api()
    with pytest.raises(api.TrainingRejected) as exc, api.TrainingLock(tmp_path, "cpu"):
        _fit(api, tmp_path / "second", ())
    assert exc.value.job.state is api.JobState.FAILED
    assert exc.value.job.refusal is api.JobRefusal.BUSY
    with api.TrainingLock(tmp_path, "cpu"), api.TrainingLock(tmp_path, "cuda"):
        assert not (tmp_path / "second").exists()


def test_no_test_split_read_even_at_tail(tmp_path):
    api = _training_api()
    row = replace(_record(2), read=lambda: pytest.fail("TEST замечен слишком поздно"))
    records = (row, replace(row, split=data.Split.TEST))
    with pytest.raises(PermissionError):
        _fit(api, tmp_path / "sft", records)
    with pytest.raises(PermissionError):
        api.run_portfolio_rest_em(records, tmp_path / "absent", _options(api, tmp_path / "em"))


def test_recertify_examples_and_separate_houses(tmp_path):
    api = _training_api()
    row = _record(8)
    for batch in (
        (_record(2, forged=True),),
        (replace(row, split=data.Split.VAL),),
        (row, replace(row, split=data.Split.VAL)),
        (row, row),
    ):
        with pytest.raises(ValueError):
            _fit(api, tmp_path / "rejected", batch)
    assert not (tmp_path / "rejected").exists()


@pytest.mark.parametrize("arch", tuple(model.Architecture))
def test_supervised_cpu_replay_and_validation(tmp_path, arch):
    api = _training_api()
    torch = import_module("torch")

    original = torch.get_rng_state().clone()
    train = (_record(6),)
    fit = _fit(api, tmp_path / "fit", (*train, _record(9, data.Split.VAL)), arch)
    repeat = _fit(api, tmp_path / "repeat", train, arch)
    assert fit.job.state is api.JobState.DONE
    assert len(fit.losses) >= 4 and all(a > b > 0 for a, b in pairwise(fit.losses))
    assert len(fit.validation) == len(fit.losses) and not repeat.validation
    assert fit.losses == repeat.losses and fit.sha256 == repeat.sha256
    assert fit.checkpoint.read_bytes().startswith(b"LUME-WALL-1\n")
    net = model.load_checkpoint(fit.checkpoint, fit.sha256)
    assert net.config.architecture is arch
    initial = model.build_model(net.config, contracts.make_rng(123))
    assert not torch.equal(initial.mask, net.mask)
    assert torch.equal(torch.get_rng_state(), original)
    with pytest.raises(FileExistsError):
        _fit(api, tmp_path / "fit", train, arch)
    assert hashlib.sha256(fit.checkpoint.read_bytes()).hexdigest() == fit.sha256


def test_production_cpu_update_and_inference(tmp_path):
    api = _training_api()
    config = model.ModelConfig.production(model.Architecture.MASKGIT)
    run = api.train_sft((_record(41),), config, _options(api, tmp_path / "production", steps=1))
    net = model.load_checkpoint(run.checkpoint, run.sha256)
    assert sum(p.numel() for p in net.parameters()) == 6_368_256
    assert run.losses[0] > run.losses[1] > 0


def test_rest_em_uses_verified_portfolios(tmp_path):
    api = _training_api()
    records = (_record(1), _record(2), _record(3, data.Split.VAL))
    sft = _fit(api, tmp_path / "base", records)
    options = _options(api, tmp_path / "improved", steps=1, iterations=2, particles=6, k=3)
    run = api.run_portfolio_rest_em(records, sft.checkpoint, options)
    assert run.sha256 != sft.sha256
    model.load_checkpoint(run.checkpoint, run.sha256)
    facts = json.loads(run.manifest.read_bytes())
    assert facts["sha256"] == run.sha256
    assert len(facts["iterations"]) == 2
    for item in facts["iterations"]:
        assert 0 < item["before"] <= item["after"] <= 1
        assert item["houses"] == 2
        assert 2 <= len(item["selected"]) <= 6
        assert len(set(item["selected"])) == len(item["selected"])
        assert min(item["z_minus"]) > 0
        assert item["losses"][0] > item["losses"][-1]
    assert facts["iterations"][0]["after"] == facts["iterations"][1]["before"]


def test_empty_e_step_cannot_publish(tmp_path, monkeypatch):
    api = _training_api()
    rows = (_record(4),)
    sft = _fit(api, tmp_path / "initial", rows)
    search = inference.search_trajectories

    def stop(provider, rng, options, problem):
        if not hasattr(provider, "model"):
            return search(provider, rng, options, problem)
        budget = inference.Budget(0, 0, lambda: False)
        return search(provider, rng, replace(options, budget=budget), problem)

    monkeypatch.setattr(inference, "search_trajectories", stop)
    with pytest.raises(api.TrainingRejected) as exc:
        api.run_portfolio_rest_em(rows, sft.checkpoint, _options(api, tmp_path / "empty"))
    assert exc.value.job.refusal is api.JobRefusal.NO_PORTFOLIO
    assert not (tmp_path / "empty").exists()


def test_training_rejects_bad_device_and_nonfinite(tmp_path, monkeypatch):
    api = _training_api()
    torch = import_module("torch")

    with pytest.raises(ValueError):
        _options(api, tmp_path / "broken", device="gpu")
    if not torch.cuda.is_available():
        with pytest.raises(RuntimeError):
            api.train_sft(
                (_record(7),),
                model.ModelConfig.compact(model.Architecture.AR),
                _options(api, tmp_path / "gpu", device="cuda"),
            )
    original = model.build_model

    def overflow(config, rng):
        net = original(config, rng)
        net.mask.detach().fill_(float("nan"))
        return net

    monkeypatch.setattr(model, "build_model", overflow)
    with pytest.raises(FloatingPointError):
        _fit(api, tmp_path / "invalid", (_record(5),))
    assert not (tmp_path / "invalid").exists()


def test_verified_publication_fails_closed(tmp_path, monkeypatch):
    api = _training_api()
    save = model.save_checkpoint

    def truncate(net, path):
        digest = save(net, path)
        path.write_bytes(b"partial")
        return digest

    monkeypatch.setattr(model, "save_checkpoint", truncate)
    with pytest.raises(model.CheckpointError):
        _fit(api, tmp_path / "broken", (_record(8),))
    assert not (tmp_path / "broken").exists()


def test_teacher_requires_a_physical_solution(tmp_path, monkeypatch):
    api = _training_api()
    search = inference.search_trajectories

    def exhausted(provider, rng, options, problem):
        limit = inference.Budget(0, 0, lambda: False)
        return search(provider, rng, replace(options, budget=limit), problem)

    monkeypatch.setattr(inference, "search_trajectories", exhausted)
    with pytest.raises(data.UncertifiedCase):
        _fit(api, tmp_path / "teacher", (_record(5),))


def _house_payload(rows):
    plan = data.Example.model_validate_json(rows[0].read()).plan
    raw = plan.model_dump(mode="json", include={"wings", "walls", "openings"})
    raw["door_opening_ids"] = ["door"]
    room = contracts.RoomNode(
        room_id="living",
        role=contracts.RoomRole.LIVING,
        storey_index=1,
        in_attic=False,
        wall_ids=("wall-0",),
        privacy_budget=0,
    )
    raw["rooms"] = {"rooms": [room.model_dump(mode="json")]}
    return json.dumps(raw).encode()


def test_trained_maskgit_exports_complete_sheet(tmp_path):
    api = _training_api()
    from lume import pipeline

    rows = (_record(13),)
    fit = _fit(api, tmp_path / "sft", rows)
    options = _options(api, tmp_path / "rest", steps=1, particles=4)
    em = api.run_portfolio_rest_em(rows, fit.checkpoint, options)
    request = pipeline.GenerationRequest(
        plan=_house_payload(rows),
        brief='{"style_profile_id":19}',
        mode=contracts.PlanMode.WITH_OPENINGS,
        provider_mode=pipeline.ProviderMode.MASKGIT,
        checkpoint=em.checkpoint,
        expected_sha256=em.sha256,
        seed=123,
        k=1,
        particles=4,
        export_dir=tmp_path / "cad",
        font_bytes=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").read_bytes(),
    )
    portfolio = pipeline.generate_portfolio(request)
    assert portfolio.solutions[0].score.full and portfolio.result.z_minus > 0
    files = request.export_dir / portfolio.solutions[0].sheet.sheet_id
    assert len(portfolio.manifests[0].artifacts) == 9
    assert all((files / name).stat().st_size for name in contracts.REQUIRED_EXPORT_ARTIFACTS)
