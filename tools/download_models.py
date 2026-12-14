"""Скачивание релизных весов моделей GenFacade (`models-v1.0`) для чистого клона."""

from __future__ import annotations

import argparse
import hashlib
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPO = "NikonFlex/gen-facade"
DEFAULT_TAG = "models-v1.0"
RELEASE_BASE = f"https://github.com/{REPO}/releases/download"
ASSETS = ("layout-model.pt", "layout-model.json", "step1-lora-v3.tar.gz")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_sums(text: str) -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            sums[parts[1].lstrip("*")] = parts[0]
    return sums


def _download(url: str, dest: Path) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"небезопасный URL: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, dest)  # noqa: S310


def download_models(root: Path, tag: str = DEFAULT_TAG, force: bool = False) -> None:
    """Скачать и разложить веса Шага 4 (`layout/model.pt`) и Шага 1 (`step1-lora-v3/`)."""
    base = f"{RELEASE_BASE}/{tag}"
    layout_dir = root / "data" / "models" / "layout"
    step1_dir = root / "data" / "models" / "step1-lora-v3"
    if not force and (layout_dir / "model.pt").is_file() and (
        step1_dir / "adapter_config.json"
    ).is_file():
        print("Веса уже на месте; передайте --force для повторного скачивания.")
        return

    with tempfile.TemporaryDirectory(prefix="gf-models-") as tmp:
        tmp_dir = Path(tmp)
        sums_path = tmp_dir / "SHA256SUMS.txt"
        _download(f"{base}/SHA256SUMS.txt", sums_path)
        sums = _parse_sums(sums_path.read_text(encoding="utf-8"))

        for asset in ASSETS:
            target = tmp_dir / asset
            print(f"Скачиваю {asset}...")
            _download(f"{base}/{asset}", target)
            expected = sums.get(asset)
            if expected and _sha256(target) != expected:
                raise RuntimeError(f"Не совпала SHA-256 для {asset}")

        layout_dir.mkdir(parents=True, exist_ok=True)
        (layout_dir / "model.pt").write_bytes((tmp_dir / "layout-model.pt").read_bytes())
        (layout_dir / "model.json").write_bytes((tmp_dir / "layout-model.json").read_bytes())
        with tarfile.open(tmp_dir / "step1-lora-v3.tar.gz", "r:gz") as tar:
            tar.extractall(root / "data" / "models", filter="data")
    print(f"Готово: веса из {tag} разложены в {root / 'data' / 'models'}.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Скачать веса моделей GenFacade из GitHub Releases."
    )
    parser.add_argument(
        "--tag", default=DEFAULT_TAG, help=f"Тег релиза (по умолчанию {DEFAULT_TAG})"
    )
    parser.add_argument("--root", type=Path, default=Path("."), help="Корень репозитория")
    parser.add_argument("--force", action="store_true", help="Перезаписать существующие веса")
    args = parser.parse_args(argv)
    download_models(args.root.resolve(), tag=args.tag, force=args.force)


if __name__ == "__main__":  # pragma: no cover
    main()
