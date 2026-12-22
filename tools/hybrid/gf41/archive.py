"""Публичные измерения, без моделей и исходных ручных листов."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path("outputs")
SITE = ROOT/"site"
FILES = [
    "site/control.json", "site/night.html", "site/scope.json", "site/recovery.json",
    "final431/design.json",
    "night/combo.json", "night/combo411.json", "night/combo-stats.json",
    "night/combo-axes.json", "night/combo-order.json",
    "night/recovery.json", "night/recovery-probe.json", "night/local-revert.json",
    "rescue/series/rescue.json",
    "night/scope.json", "night/undo-probe.json", "night/object-gate.json",
    "night/action-audit.json", "night/rich.json", "night/paired.json", "site/pairs-control.json",
    "night/advice.json", "night/crossed.json", "advice/series/advice.json",
    "rich/series/loss.json", "rich/series/turns/adapter.json", "rich/series/challenge/adapter.json",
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
    for folder in ("dialogue", "contrast", "router", "challenge", "scope"):
        paths.extend(sorted((ROOT/folder/"series").glob("*.json")))
    for arm in ("initial", "adapted"):
        paths.extend(sorted((ROOT/"night").glob(f"{arm}-*.json")))
    paths.extend(sorted((ROOT/"repeat").glob("*.json")))
    paths.extend(sorted((ROOT/"paired/series").glob("*/*/*.json")))
    paths.extend(sorted((ROOT/"crossed/series").glob("*.json")))
    paths.extend(sorted((ROOT/"check431").glob("*.json")))
    dest = SITE/"second.zip"
    with ZipFile(dest.with_suffix(".part"), "w", compression=ZIP_DEFLATED) as z:
        for uid in json.loads((ROOT/"night/manifest.json").read_text())["ids"]:
            z.write(ROOT/f"night/{uid}-with_openings-adapted-0.sheet")
            z.write(ROOT/f"fresh/external/houses/{uid[3:]}/observed.json")
        z.write(Path("tools/hybrid/gf41/rescue-input.json"))
        for path in paths:
            z.write(path)
        for name in ("neon-holdout", "neon-pairs", "neon-scope", "neon-object"):
            z.write(Path(f"tmp/{name}.json"))
        for doc in ("second", "second-protocol"):
            z.write(Path(f"docs/hybrid/gf40/{doc}.md"))
    dest.with_suffix(".part").replace(dest)


if __name__ == "__main__":
    build()
