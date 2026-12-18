"""Атомарный прогресс и построчный лог обучения модели шага 4 (без импорта torch)."""

import json
import os
import time
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

PROGRESS = "progress.json"
TRAIN_LOG = "train.log"


class FitStatus(StrEnum):
    """Состояние прогона обучения модели шага 4."""

    RUNNING = "running"
    COMPLETED = "completed"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_name(f"{path.name}.tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)


def _append_log(path: Path, line: str) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _row_fields(row: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "epoch": row["epoch"],
        "train_loss": row["train"],
        "val_loss": row["val"],
        "epoch_seconds": row["seconds"],
        "peak_memory_gib": row["peak_memory_gib"],
    }
    probe = row.get("probe")
    if probe is not None:
        fields["probe"] = probe
    return fields


class EpochTracker:
    """Атомарно обновляет `progress.json` и дописывает `train.log` по эпохам."""

    def __init__(self, out: Path, epochs: int, source: str) -> None:
        self.out = out
        self.epochs = epochs
        self.source = source
        self._started = time.monotonic()
        self._epoch_seconds = 0.0

    def _elapsed(self) -> float:
        return round(time.monotonic() - self._started, 1)

    def _payload(
        self,
        status: FitStatus,
        eta_s: float | None,
        extra: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "status": status.value,
            "source": self.source,
            "epochs": self.epochs,
            "elapsed_s": self._elapsed(),
            "eta_s": eta_s,
            "updated_at": _now_iso(),
            **extra,
        }

    def start(self) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        self._started = time.monotonic()
        self._epoch_seconds = 0.0
        payload = self._payload(FitStatus.RUNNING, None, {"epoch": 0, "elapsed_s": 0.0})
        _write_json(self.out / PROGRESS, payload)
        _append_log(
            self.out / TRAIN_LOG,
            f"{payload['updated_at']} start source={self.source} epochs={self.epochs}",
        )

    def record(self, row: dict[str, Any]) -> None:
        epoch = int(row["epoch"])
        self._epoch_seconds += float(row["seconds"])
        elapsed = self._elapsed()
        remaining = max(0, self.epochs - epoch)
        eta_s = round(max(elapsed, self._epoch_seconds) / max(1, epoch) * remaining, 1)
        payload = self._payload(FitStatus.RUNNING, eta_s, _row_fields(row))
        _write_json(self.out / PROGRESS, payload)
        line = (
            f"{payload['updated_at']} epoch={epoch}/{self.epochs}"
            f" train={row['train']} val={row['val']}"
            f" s={row['seconds']} eta={eta_s}s"
        )
        _append_log(self.out / TRAIN_LOG, line)

    def finish(self, last_row: dict[str, Any] | None) -> None:
        extra = _row_fields(last_row) if last_row is not None else {"epoch": 0}
        payload = self._payload(FitStatus.COMPLETED, 0.0, extra)
        _write_json(self.out / PROGRESS, payload)
        _append_log(
            self.out / TRAIN_LOG,
            f"{payload['updated_at']} completed epoch={payload['epoch']}/{self.epochs}"
            f" elapsed={payload['elapsed_s']}s",
        )
