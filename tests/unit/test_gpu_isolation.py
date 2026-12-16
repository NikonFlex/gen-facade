"""Изоляция корпуса GPU (gf#617): rules-isolated для train/retrain даёт rules и свой SAMPLES."""
import os
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/gpu.yml"
FAKE = '#!/bin/sh\nprintf "%s\\n%s\\n" "$PLACEMENT" "$SAMPLES" > captured\n'


def _script(job):
    text = WORKFLOW.read_text().split("- name: Этапы", 1)[1]
    step = text.split("\n      - name:", 1)[0]
    script = dedent(step.split("run: |", 1)[1])
    script = script.replace("${{ inputs.job }}", job)
    script = script.replace("${{ inputs.mixture }}", "false")
    script = script.replace(
        "${{ inputs.finetune && format('{0} finetune', inputs.ft_source) || '' }}", "")
    return script


def _invoke(tmp_path, job, placement):
    ws = tmp_path / "ws"
    (ws / "tools").mkdir(parents=True)
    (ws / "tools" / "retrain.sh").write_text(FAKE)
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "marker").write_text("old")
    env = {"PATH": os.environ["PATH"], "OUT": "out", "WORK": "out",
           "GPU_STATE": str(tmp_path / "state"), "PLACEMENT": placement,
           "SAMPLES": str(shared), "FT_SOURCE": "buildingnet",
           "MODEL_RUN": "1", "MODEL_ARTIFACT": "train"}
    done = subprocess.run(  # noqa: S603
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", _script(job)],  # noqa: S607
        cwd=ws, env=env, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    got_placement, got_samples = (ws / "captured").read_text().splitlines()
    assert (shared / "marker").read_text() == "old"
    return got_placement, got_samples, shared, (ws / "out").resolve()


def test_placement_choice(tmp_path):
    block = WORKFLOW.read_text().split("      placement:", 1)[1].split("      finetune:", 1)[0]
    assert "rules-isolated" in block and "default: rules" in block
    placement, samples, shared, _ = _invoke(tmp_path, "train", "rules")
    assert placement == "rules" and Path(samples) == shared


@pytest.mark.parametrize("job", ["train", "retrain"])
def test_isolated_train_retrain(tmp_path, job):
    placement, samples, shared, work = _invoke(tmp_path, job, "rules-isolated")
    path = Path(samples)
    assert placement == "rules"
    assert path.is_absolute() and path.resolve() != shared.resolve()
    assert path.resolve() != work and path.resolve().is_relative_to(work)


@pytest.mark.parametrize("job", ["finetune", "realtest", "stability"])
def test_isolated_others_share(tmp_path, job):
    placement, samples, shared, _ = _invoke(tmp_path, job, "rules-isolated")
    assert placement == "rules" and Path(samples) == shared


@pytest.mark.parametrize("job", ["train", "retrain", "stability"])
@pytest.mark.parametrize("placement", ["rules", "random"])
def test_existing_unchanged(tmp_path, job, placement):
    got, samples, shared, _ = _invoke(tmp_path, job, placement)
    assert got == placement and Path(samples) == shared
