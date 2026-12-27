"""Обучение на воспроизводимых домах. На диск выходит только целое поколение."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from lume import contracts, data, model

from .corpus import prepare
from .jobs import (
    Device,
    JobEvent,
    JobRefusal,
    JobState,
    TrainingJob,
    TrainingLock,
    TrainingOptions,
    TrainingRejected,
    advance_training_job,
)
from .learning import History, examples, optimize
from .rest import Iteration, Trainer

if TYPE_CHECKING:
    from lume.model.network import WallTransformer

__all__ = [
    "JobEvent",
    "JobRefusal",
    "JobState",
    "TrainingJob",
    "TrainingLock",
    "TrainingOptions",
    "TrainingRejected",
    "TrainingReport",
    "advance_training_job",
    "run_portfolio_rest_em",
    "train_sft",
]


@dataclass(frozen=True, slots=True)
class TrainingReport(History):
    job: TrainingJob
    checkpoint: Path
    sha256: str
    manifest: Path


def _publish(
    net: WallTransformer, trainer: Trainer, history: History, iterations: list[Iteration]
) -> TrainingReport:
    output = trainer.options.output
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        weights = folder / "wall.lume"
        digest = model.save_checkpoint(net, weights)
        model.load_checkpoint(weights, digest)
        manifest = folder / "metrics.json"
        facts = dict(
            sha256=digest,
            model=net.config.model_dump(mode="json"),
            options=trainer.options.model_dump(mode="json"),
            iterations=[asdict(item) for item in iterations],
            **asdict(history),
        )
        manifest.write_text(json.dumps(facts, allow_nan=False, sort_keys=True, indent=2))
        folder.rename(output)
    return TrainingReport(
        history.losses,
        history.validation,
        advance_training_job(trainer.job, JobEvent.COMPLETE),
        output / weights.name,
        digest,
        output / manifest.name,
    )


def _execute(
    rows: Iterable[data.Record],
    source: model.ModelConfig | Path,
    options: TrainingOptions,
    job: TrainingJob,
) -> TrainingReport:
    if options.output.exists():
        raise FileExistsError(options.output)
    train, val = prepare(rows)
    import torch

    if options.device is Device.CUDA and not torch.cuda.is_available():
        raise RuntimeError("Устройство CUDA недоступно")
    rng = contracts.make_rng(options.seed)
    net = (
        model.load_checkpoint(source)
        if isinstance(source, Path)
        else model.build_model(source, rng)
    )
    net.to(options.device.value)
    masks = rng if net.config.architecture is model.Architecture.MASKGIT else None
    trainer = Trainer(job, options, masks, examples(val, None))
    if isinstance(source, Path):
        base = examples(train, masks, options.base_fraction)
        history, iterations = trainer.improve(net, train, base)
    else:
        history = optimize(net, examples(train, masks), trainer.validation, options)
        iterations = []
    return _publish(net, trainer, history, iterations)


def _submit(
    rows: Iterable[data.Record], source: model.ModelConfig | Path, options: TrainingOptions
) -> TrainingReport:
    with TrainingLock(options.queue, options.device) as job:
        try:
            return _execute(rows, source, options, job)
        except (ValueError, PermissionError) as exc:
            raise exc from TrainingRejected(job, JobRefusal.INVALID_DATA)
        except FloatingPointError as exc:
            raise exc from TrainingRejected(job, JobRefusal.NONFINITE)
        except model.CheckpointError as exc:
            raise exc from TrainingRejected(job, JobRefusal.CHECKPOINT)
        except OSError as exc:
            raise exc from TrainingRejected(job, JobRefusal.STORAGE)
        except RuntimeError as exc:
            raise exc from TrainingRejected(job, JobRefusal.DEVICE)


def train_sft(
    records: Iterable[data.Record], config: model.ModelConfig, options: TrainingOptions
) -> TrainingReport:
    """Обучить новый трансформер. VAL измеряется без градиентов."""
    return _submit(records, config, options)


def run_portfolio_rest_em(
    records: Iterable[data.Record], checkpoint: Path, options: TrainingOptions
) -> TrainingReport:
    """Продолжить обучение из проверенного контейнера, не меняя исходные веса."""
    return _submit(records, checkpoint, options)
