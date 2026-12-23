"""alaro-compare ORIGINAL MODIFIED compares two documents and saves what comes back; alaro-compare mcp serves the same
comparison to an AI assistant as a local MCP server."""

from __future__ import annotations

import argparse
import io
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from .comparing import PUBLIC_URL, URL_VARIABLE, CompareError, Options, compare, summary
from .mcp_server import serve

_SERVE = "mcp"
_REFUSED = 1


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == [_SERVE]:
        return _serve(arguments[1:])
    return _compare(arguments)


def _compare(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="alaro-compare",
        description="Compare two versions of a document with Alaro Compare. Saves a redline PDF, a Word document with "
        "the changes as tracked changes, and the list of changes as JSON. Run 'alaro-compare mcp' to serve the same "
        "comparison to an AI assistant as a local MCP server.",
    )
    parser.add_argument("original", type=Path, help="the earlier version, a Word document (.docx) or a PDF")
    parser.add_argument("modified", type=Path, help="the later version, a Word document (.docx) or a PDF")
    parser.add_argument(
        "--out", type=Path, default=None, help="the folder to save the results in; by default the modified document's"
    )
    parser.add_argument(
        "--no-moves", action="store_true", help="show moved text as a deletion and an insertion, not as a move"
    )
    parser.add_argument(
        "--changed-pages-only", action="store_true", help="leave the pages with no change out of the redline PDF"
    )
    parser.add_argument(
        "--no-settings-page", action="store_true", help="leave out the redline PDF's page of the settings used"
    )
    _add_url(parser)
    chosen = parser.parse_args(arguments)
    options = Options(
        detect_moves=not chosen.no_moves,
        changed_pages_only=chosen.changed_pages_only,
        settings_page=not chosen.no_settings_page,
    )
    try:
        comparison = compare(chosen.original, chosen.modified, folder=chosen.out, options=options, url=chosen.url)
    except CompareError as error:
        print(error.message, file=sys.stderr)
        return _REFUSED
    print(summary(comparison))
    return 0


def _serve(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="alaro-compare mcp",
        description="Serve a tool that compares two documents on this computer to an AI assistant, as an MCP server "
        "over standard input and output.",
    )
    _add_url(parser)
    chosen = parser.parse_args(arguments)
    # An assistant on Windows reads and writes UTF-8 whatever the console's code page is.
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    serve(sys.stdin, sys.stdout, url=chosen.url)
    return 0


def _add_url(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--url",
        default=os.environ.get(URL_VARIABLE, PUBLIC_URL),
        help=f"the service to send the documents to; by default {URL_VARIABLE} or {PUBLIC_URL}",
    )
