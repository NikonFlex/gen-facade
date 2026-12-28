"""Локальная иллюстрация к отчёту для исследователя. Не раздавать участникам."""

import csv
import json
from pathlib import Path

from archive import OUT

template = Path(__file__).with_name("review.html").read_text()
raw = (OUT / "form-C.html").read_text().split("const data=", 1)[1]
data, _ = json.JSONDecoder().raw_decode(raw)
with (OUT / "profiles.csv").open() as stream:
    profiles = {r["profile"]: r for r in csv.DictReader(stream)}
with (OUT / "private-style.csv").open() as stream:
    for row in csv.DictReader(stream):
        if row["repeat"] == "0":
            pair = data["pairs"][int(row["pair"]) - 1]
            profiles[row["house"]]["keys"] = pair if row["a"] == "full" else pair[::-1]
payload = dict(profiles=profiles, photos=data["photos"])
(OUT / "review.html").write_text(template.replace("/*DATA*/null", json.dumps(payload)))
