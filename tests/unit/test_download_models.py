"""Тесты скрипта скачивания релизных весов tools/download_models.py (gf#618)."""

import hashlib
import tarfile
from pathlib import Path
from unittest.mock import patch

import pytest

from tools import download_models


def _build_release_dir(src: Path) -> None:
    src.mkdir(parents=True, exist_ok=True)
    pt = src / "layout-model.pt"
    meta = src / "layout-model.json"
    pt.write_bytes(b"fake-gpt-weights")
    meta.write_text('{"ok": true}', encoding="utf-8")

    stage = src / "_stage" / "step1-lora-v3"
    stage.mkdir(parents=True, exist_ok=True)
    (stage / "adapter_config.json").write_text('{"base_model": "Qwen3-4B"}', encoding="utf-8")
    tgz = src / "step1-lora-v3.tar.gz"
    with tarfile.open(tgz, "w:gz") as tar:
        tar.add(stage, arcname="step1-lora-v3")

    lines = []
    for name in download_models.ASSETS:
        digest = hashlib.sha256((src / name).read_bytes()).hexdigest()
        lines.append(f"{digest}  {name}")
    (src / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _fake_downloader(release: Path):
    def fake_download(url: str, dest: Path) -> None:
        name = url.rsplit("/", 1)[-1]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((release / name).read_bytes())

    return fake_download


def test_download_models_unpacks_and_verifies_sha256(tmp_path: Path) -> None:
    release = tmp_path / "release"
    repo = tmp_path / "repo"
    _build_release_dir(release)

    with patch.object(download_models, "_download", side_effect=_fake_downloader(release)):
        download_models.main(["--root", str(repo), "--tag", "models-v1.0"])
        assert (repo / "data/models/layout/model.pt").read_bytes() == b"fake-gpt-weights"
        assert (repo / "data/models/layout/model.json").exists()
        assert (repo / "data/models/step1-lora-v3/adapter_config.json").exists()
        # Повторный вызов без --force не перезагружает файлы
        download_models.download_models(repo)


def test_download_models_rejects_bad_sha256_and_http(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="небезопасный URL"):
        download_models._download("http://example.com/a", tmp_path / "a")

    release = tmp_path / "release"
    _build_release_dir(release)
    (release / "SHA256SUMS.txt").write_text("0" * 64 + "  layout-model.pt\n", encoding="utf-8")

    with (
        patch.object(download_models, "_download", side_effect=_fake_downloader(release)),
        pytest.raises(RuntimeError, match="SHA-256"),
    ):
        download_models.download_models(tmp_path / "repo")


def test_release_model_dependencies():
    import tomllib

    from packaging.requirements import Requirement

    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    extras = project["optional-dependencies"]

    def packages(group):
        return {req.name: req.extras for req in map(Requirement, extras[group])}

    cpu = packages("models")
    assert {"peft", "transformers", "accelerate"} <= cpu.keys()
    assert "train" in cpu["genfacade"]
    assert {"torch", "lm-format-enforcer"} <= packages("train").keys()
    assert "bitsandbytes" not in cpu
    cuda = packages("models-cuda")
    assert "models" in cuda["genfacade"] and "bitsandbytes" in cuda
