"""Воспроизводимость. Только версии и контрольные суммы установленных пакетов."""
import hashlib
import importlib.metadata
import json
import platform
import sys
from pathlib import Path

PACKAGES = ('numpy', 'torch', 'ezdxf', 'ifcopenshell', 'shapely', 'pymupdf', 'pillow',
            'opencv-python-headless')


def installed():
    for name in PACKAGES:
        try:
            distribution = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            continue
        manifest = distribution.read_text('RECORD')
        sha = hashlib.sha256(manifest.encode()).hexdigest() if manifest else None
        yield name, dict(version=distribution.version, manifest=sha)


if __name__ == '__main__':
    executable = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    print(json.dumps(dict(python=platform.python_version(), executable=executable,
                          machine=platform.machine(), packages=dict(installed()))))
