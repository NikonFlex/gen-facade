"""Идентичность замороженного прогона 6a1a706, без доступа к текущему split."""

import hashlib
import json

from genfacade.schema import FacadeSheet

CHECKSUM = "4715ad6c6ff94562622da90bdd95f290c2651ec20ec812f63cd58853a8527daf"


def verify(root):
    checks = (root / "SHA256SUMS").read_bytes()
    if hashlib.sha256(checks).hexdigest() != CHECKSUM:
        raise ValueError("Неверная версия SHA256SUMS")
    for line in checks.decode().splitlines():
        digest, name = line.split("  ", 1)
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    return json.loads((root / "manifest.json").read_bytes())


def load(folder, method, name):
    data = json.loads((folder / method / f"{name}.json").read_bytes())
    if "refusal" in data:
        return None
    return FacadeSheet.model_validate(data)


def sheets(folder, method, ids):
    return [load(folder, method, i) or load(folder, "input", i) for i in ids]
