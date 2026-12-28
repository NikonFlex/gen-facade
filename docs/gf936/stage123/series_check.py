"""Проверка опубликованных входов перед сравнением серий на DEV."""

import hashlib
import json


def published(folder):
    for mode in ("realistic", "balanced", "stress", "experimental"):
        root = folder / mode
        report = json.loads((root / "report.json").read_bytes())["result"]
        if report["config"]["mode"] != mode or report["split"] != "train":
            raise ValueError(f"Неверный режим или раздел {mode}")
        data = (root / "plans.jsonl").read_bytes()
        rows = data.splitlines()
        if (
            report["count"] != len(rows)
            or report["config"]["count"] != len(rows)
            or report["sha256"]["plans.jsonl"] != hashlib.sha256(data).hexdigest()
        ):
            raise ValueError(f"Недостоверная серия {mode}")
        yield mode, rows
