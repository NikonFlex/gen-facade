"""Один автономный пример из галереи 3.1."""

import argparse
from pathlib import Path

from tools.hybrid.fresh.rich33 import release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--site", type=Path, default=Path("tmp/gf31/site"))
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.compare:
        print(release.compare(args.out, args.compare))
        return
    if args.verify:
        print(release.confirm(args.out)["id"], "OK")
        return
    report = release.publish(args.site, args.out)
    print(report["id"], report["split"], report["errors"])


if __name__ == "__main__":
    main()
