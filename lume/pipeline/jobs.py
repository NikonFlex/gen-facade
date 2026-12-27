"""Жизненный цикл задания и единственный владелец устройства в общей очереди."""

import fcntl
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class JobEvent(StrEnum):
    START = "start"
    COMPLETE = "complete"
    FAIL = "fail"


class JobRefusal(StrEnum):
    BUSY = "busy"
    NO_PORTFOLIO = "no_portfolio"
    INVALID_DATA = "invalid_data"
    NONFINITE = "nonfinite"
    DEVICE = "device"
    STORAGE = "storage"
    CHECKPOINT = "checkpoint"


class Device(StrEnum):
    CPU = "cpu"
    CUDA = "cuda"


TRANSITIONS: Mapping[tuple[JobState, JobEvent], JobState] = {
    (JobState.QUEUED, JobEvent.START): JobState.RUNNING,
    (JobState.RUNNING, JobEvent.COMPLETE): JobState.DONE,
    (JobState.RUNNING, JobEvent.FAIL): JobState.FAILED,
}


class TrainingJob(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    state: JobState = JobState.QUEUED
    refusal: JobRefusal | None = None

    @model_validator(mode="after")
    def check_refusal(self) -> Self:
        if (self.state is JobState.FAILED) != (self.refusal is not None):
            raise ValueError("Код отказа обязателен только для неуспешного задания")
        return self


def advance_training_job(
    job: TrainingJob, event: JobEvent, *, refusal: JobRefusal | None = None
) -> TrainingJob:
    key = job.state, event
    if key not in TRANSITIONS or not isinstance(event, JobEvent):
        raise ValueError(f"Недопустимый переход {key}")
    return TrainingJob(state=TRANSITIONS[key], refusal=refusal)


class TrainingRejected(Exception):
    def __init__(self, job: TrainingJob, reason: JobRefusal):
        self.job = advance_training_job(job, JobEvent.FAIL, refusal=reason)
        super().__init__(reason.value)


class TrainingOptions(BaseModel):
    """Все участники одной очереди указывают общий каталог queue и разные новые output."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    output: Path
    queue: Path
    seed: int = Field(ge=0)
    device: Device = Device.CPU
    steps: int = Field(default=4, ge=1)
    learning_rate: float = Field(default=0.025, gt=0)
    iterations: int = Field(default=1, ge=1)
    particles: int = Field(default=8, ge=1)
    k: int = Field(default=3, ge=1, le=3)
    base_fraction: float = Field(default=0.25, ge=0, lt=1)


@contextmanager
def TrainingLock(queue: Path, device: str) -> Generator[TrainingJob, None, None]:
    """Закрытие дескриптора снимает flock даже при падении. Inode не удаляем."""
    queue.mkdir(parents=True, exist_ok=True)
    running = advance_training_job(TrainingJob(), JobEvent.START)
    with (queue / f"{Device(device)}.lock").open("a+b") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise TrainingRejected(running, JobRefusal.BUSY) from exc
        yield running
