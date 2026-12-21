"""Один автономный пример из галереи 3.1."""

import argparse
from pathlib import Path

from tools.hybrid.fresh.rich33 import release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--site", type=Path, default=Path("tmp/gf31/site"))
    args = parser.parse_args()
    report = release.publish(args.site, args.out)
    print(report["id"], report["split"], report["errors"])


if __name__ == "__main__":
    main()
