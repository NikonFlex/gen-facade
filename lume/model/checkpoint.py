"""Локальный формат без pickle. Версия LF, JSON профиля LF, float32 CPU, SHA-256."""

from __future__ import annotations

import hashlib
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from .config import ModelConfig

if TYPE_CHECKING:
    from torch import Tensor

    from .network import WallTransformer

_VERSION = b"LUME-WALL-1"
_DIGEST_SIZE = hashlib.sha256().digest_size


class CheckpointReason(StrEnum):
    MISSING = "missing"
    IO = "io"
    CHECKSUM = "checksum"
    VERSION = "version"
    FORMAT = "format"
    NONFINITE = "nonfinite"


class CheckpointError(Exception):
    def __init__(self, reason: CheckpointReason):
        self.reason = reason
        super().__init__(f"Чекпойнт LUME: {reason.value}")


def _finite(vector: Tensor) -> None:
    if not vector.isfinite().all():
        raise CheckpointError(CheckpointReason.NONFINITE)


def save_checkpoint(model: WallTransformer, path: Path) -> str:
    """Вернуть SHA-256 всего файла для внешнего манифеста."""
    import torch

    vector = torch.nn.utils.parameters_to_vector(model.parameters()).detach().cpu().float()
    _finite(vector)
    profile = model.config.model_dump_json().encode()
    payload = b"\n".join((_VERSION, profile, vector.numpy().tobytes()))
    data = payload + hashlib.sha256(payload).digest()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _verified(path: Path, expected_sha256: str | None) -> bytes:
    try:
        data = path.read_bytes()
    except FileNotFoundError as exc:
        raise CheckpointError(CheckpointReason.MISSING) from exc
    except OSError as exc:
        raise CheckpointError(CheckpointReason.IO) from exc
    payload, digest = data[:-_DIGEST_SIZE], data[-_DIGEST_SIZE:]
    if hashlib.sha256(payload).digest() != digest:
        raise CheckpointError(CheckpointReason.CHECKSUM)
    if expected_sha256 is not None and hashlib.sha256(data).hexdigest() != expected_sha256:
        raise CheckpointError(CheckpointReason.CHECKSUM)
    return payload


def _decode(payload: bytes) -> tuple[ModelConfig, bytes]:
    try:
        version, profile, raw = payload.split(b"\n", 2)
        if version != _VERSION:
            raise CheckpointError(CheckpointReason.VERSION)
        return ModelConfig.model_validate_json(profile), raw
    except ValueError as exc:
        raise CheckpointError(CheckpointReason.FORMAT) from exc


def load_checkpoint(path: Path, expected_sha256: str | None = None) -> WallTransformer:
    """Проверить контейнер до создания сети. Параметры на CPU выделить после сверки длины."""
    config, raw = _decode(_verified(path, expected_sha256))

    import torch

    from .network import WallTransformer

    model = WallTransformer(config)
    if sum(p.numel() * p.element_size() for p in model.parameters()) != len(raw):
        raise CheckpointError(CheckpointReason.FORMAT)
    vector = torch.frombuffer(bytearray(raw), dtype=torch.float32)
    _finite(vector)
    model.to_empty(device="cpu")
    torch.nn.utils.vector_to_parameters(vector, model.parameters())
    return model.eval()
