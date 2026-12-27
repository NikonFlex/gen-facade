"""Локальная студия LUME."""

import argparse
from pathlib import Path

import uvicorn

from lume import studio

parser = argparse.ArgumentParser(prog="python -m lume.studio")
parser.add_argument("--db", type=Path, default=Path("studio.sqlite"))
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=18765)
args = parser.parse_args()
uvicorn.run(studio.create_live_app(args.db), host=args.host, port=args.port)
