"""Среда eval_step1 после других GPU-задач, без доступа к сети (gf#617)."""
import os
import subprocess
from pathlib import Path

import pytest
import yaml


@pytest.mark.parametrize("job", [
    "eval_step1", "train_step1", "eval_ref", "step4_qlora_full",
    "step4_qlora_vs_gpt", "eval_prompt_visual", "smoke_studio_gpu",
])
def test_model_dependencies(tmp_path, job):
    workflow = yaml.safe_load(Path(".github/workflows/gpu.yml").read_text())
    steps = workflow["jobs"]["gpu"]["steps"]
    step, = (s for s in steps if s.get("name") == "Зависимости Qwen3 и SigLIP 2")
    assert f"inputs.job == '{job}'" in step["if"]
    pip = tmp_path / "bin" / "pip"
    pip.parent.mkdir()
    pip.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> captured\n')
    pip.chmod(0o700)
    env = {"VENV": str(tmp_path), "PATH": os.environ["PATH"]}
    for key, value in step.get("env", {}).items():
        env[key] = value.replace("${{ inputs.job }}", job)
    subprocess.run(  # noqa: S603
        ["bash", "-ec", step["run"]],  # noqa: S607
        cwd=tmp_path, env=env, check=True, timeout=10,
    )
    args = (tmp_path / "captured").read_text().splitlines()
    if job == "eval_step1":
        assert args == ["install", "-q", "-e", ".[models-cuda]"]
    else:
        assert args == ["install", "-q", "--upgrade", "transformers>=4.51",
                        "peft", "bitsandbytes", "accelerate"]
