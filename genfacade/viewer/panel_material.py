"""Закрытая опись этапа 4. В браузер уходят только текст задания и пиксели."""

import base64
import hashlib
import io
from pathlib import Path

from PIL import Image
from pydantic import BaseModel, Field

from genfacade.metrics import human_study
from genfacade.schema import Mode


class Card(BaseModel):
    task: str = Field(min_length=1)
    plan: str
    sheets: dict[str, str]
    unavailable: dict[str, human_study.Skip] = Field(default_factory=dict)
    reports: dict[str, dict] = Field(default_factory=dict)


class Manifest(BaseModel):
    size: int
    houses: dict[str, dict[Mode, Card]]
    controls: list[Card] = Field(min_length=4, max_length=4)


def _png(path: Path):
    with Image.open(path, formats=["PNG"]) as source:
        rgba = source.convert("RGBA")
        image = Image.new("RGB", source.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    image.info.clear()
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return image.size, "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def _load(root, images, card, names):
    for name in [card.plan, *names]:
        if name not in images:
            images[name] = _png(root / name)
    first, second = (images[name] for name in names)
    if first[0] != second[0]:
        raise ValueError(f"Разные размеры листов: {names}")
    return card.task, images[card.plan][1], first[1], second[1]


class Material:
    def __init__(self, root: Path):
        raw = (root / "manifest.json").read_bytes()
        manifest = Manifest.model_validate_json(raw)
        self.schedule = human_study.panel(manifest.houses, manifest.size)
        self.reports = {}
        self.cards = {}
        self.unavailable = {}
        self.skips = {}
        images = {}
        for shows in self.schedule.values():
            for show in shows:
                key = (show.house, show.condition)
                if key not in self.cards and key not in self.skips:
                    card, names = self._lookup(manifest, show)
                    if names:
                        self.cards[key] = _load(root, images, card, names)
                    else:
                        self.skips[key] = next(self.unavailable[k] for k in show.sheets
                                               if k in self.unavailable)
        digest = hashlib.sha256(raw)
        for name in sorted(images):
            digest.update(images[name][1].encode())
        digest.update(repr(self.schedule).encode())
        self.signature = digest.hexdigest()

    def _lookup(self, manifest, show):
        if show.kind is human_study.PairKind.ATTENTION:
            card = manifest.controls[show.index]
            return card, [card.sheets["intact"], card.sheets["broken"]]
        house, mode, _ = show.sheets[0]
        card = manifest.houses[house][mode]
        names = []
        for key in show.sheets:
            method = key[2]
            if method in card.unavailable:
                self.unavailable[key] = card.unavailable[method]
                continue
            names.append(card.sheets[method])
            if method in card.reports:
                self.reports[key] = card.reports[method]
        return card, names if len(names) == 2 else []

    def display(self, show):
        task, plan, first, second = self.cards[show.house, show.condition]
        left, right = (first, second) if show.anchor_left else (second, first)
        return dict(task=task, plan=plan, left=left, right=right)
