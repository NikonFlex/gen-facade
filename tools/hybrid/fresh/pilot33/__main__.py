"""python3 -m tools.hybrid.fresh.pilot33 tmp/gf33/site [--verify]"""

import argparse
from pathlib import Path

from .release import publish, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.verify:
        verify(args.site)
        print("Состав и архив совпали с описью")
    else:
        report = publish(args.site, args.count, args.workers)
        print(args.site, report["accepted"], report["attempts"])


if __name__ == "__main__":
    main()
