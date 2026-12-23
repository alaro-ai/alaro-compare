"""Starts the comparison tool's MCP server from this folder with nothing installed, the way an AI assistant's plugin
runs it: python3 server.py. It needs Python and nothing else."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

_SOURCE = Path(__file__).resolve().parent / "src"


def main() -> int:
    sys.path.insert(0, str(_SOURCE))
    cli = importlib.import_module("alaro_compare.cli")
    return cli.main(["mcp", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
