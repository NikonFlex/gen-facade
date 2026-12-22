"""Публичные измерения, без моделей и исходных ручных листов."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path("outputs")
SITE = ROOT/"site"
FILES = [
    "night/challenge-stats.json", "night/replay-stats.json", "site/challenge.json",
    "night/heights.json", "night/heights-ci.json", "night/damage.json",
    "night/manifest.json", "night/rows.json", "night/first-exam.json", "night/all-exam.json",
    "night/unseen-exam.json", "night/axes.json", "night/diversity.json", "night/delta.json",
    "night/repairs.json", "night/selection.json", "site/night.json", "site/repair.json",
    "adapt/series/loss.json", "adapt/series/adapter.json", "focus/series/focus.json",
    "selection/series/selection.json", "repair/series/choices.json",
]


def build():
    paths = [ROOT/k for k in FILES]
    for folder in ("dialogue", "contrast", "router", "challenge"):
        paths.extend(sorted((ROOT/folder/"series").glob("*.json")))
    for arm in ("initial", "adapted"):
        paths.extend(sorted((ROOT/"night").glob(f"{arm}-*.json")))
    dest = SITE/"second.zip"
    with ZipFile(dest.with_suffix(".part"), "w", compression=ZIP_DEFLATED) as z:
        for path in paths:
            z.write(path)
        for doc in ("second", "second-protocol"):
            z.write(Path(f"docs/hybrid/gf40/{doc}.md"))
    dest.with_suffix(".part").replace(dest)


if __name__ == "__main__":
    build()
