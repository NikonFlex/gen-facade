"""Промежуточный прогресс и лог обучения модели шага 4 (gf#617)."""

import json

from genfacade.train.progress import PROGRESS, TRAIN_LOG, EpochTracker, FitStatus


def test_epoch_tracker_writes_atomic_progress_and_log(tmp_path):
    """Старт, эпохи и финиш обновляют progress.json и train.log на диске."""
    out = tmp_path / "train"
    tracker = EpochTracker(out, epochs=4, source="synthetic")

    tracker.start()
    p0 = json.loads((out / PROGRESS).read_text(encoding="utf-8"))
    assert p0["status"] == FitStatus.RUNNING
    assert p0["epoch"] == 0
    assert p0["epochs"] == 4
    assert p0["source"] == "synthetic"
    assert p0["eta_s"] is None

    tracker.record({
        "epoch": 1,
        "train": 1.2345,
        "val": 1.3456,
        "seconds": 12.5,
        "peak_memory_gib": 3.45,
    })
    p1 = json.loads((out / PROGRESS).read_text(encoding="utf-8"))
    assert p1["status"] == FitStatus.RUNNING
    assert p1["epoch"] == 1
    assert p1["train_loss"] == 1.2345
    assert p1["val_loss"] == 1.3456
    assert p1["epoch_seconds"] == 12.5
    assert p1["peak_memory_gib"] == 3.45
    assert p1["eta_s"] is not None and p1["eta_s"] >= 0.0

    tracker.record({
        "epoch": 2,
        "train": 0.91,
        "val": 1.02,
        "seconds": 11.0,
        "peak_memory_gib": 3.5,
        "probe": {"count": 10, "parsed": 9, "valid_raw": 8},
    })
    p2 = json.loads((out / PROGRESS).read_text(encoding="utf-8"))
    assert p2["epoch"] == 2
    assert p2["probe"] == {"count": 10, "parsed": 9, "valid_raw": 8}

    tracker.finish({"epoch": 4, "train": 0.5, "val": 0.6, "seconds": 10.0, "peak_memory_gib": 3.5})
    p_end = json.loads((out / PROGRESS).read_text(encoding="utf-8"))
    assert p_end["status"] == FitStatus.COMPLETED
    assert p_end["epoch"] == 4
    assert p_end["eta_s"] == 0.0
    assert not (out / f"{PROGRESS}.tmp").exists()

    lines = (out / TRAIN_LOG).read_text(encoding="utf-8").splitlines()
    assert len(lines) >= 4
    assert "epoch=1/4" in lines[1]
    assert "epoch=2/4" in lines[2]
    assert "completed" in lines[-1]
