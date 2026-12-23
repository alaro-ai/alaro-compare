"""Sends two documents to Alaro Compare and saves what it answers, never over a file that is already there."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# A plugin runs the package from its own folder with nothing installed, so the version is written here, and a test
# keeps it the same as the version in pyproject.toml and in each plugin manifest.
VERSION = "0.1.0"
PUBLIC_URL = "https://compare.alaro.ai"
URL_VARIABLE = "ALARO_COMPARE_URL"
_COMPARE_PATH = "/api/v1/compare"
# It runs from source with nothing else installed, so it names its media types itself.
_ZIP = "application/zip"
_PDF = "application/pdf"
_JSON = "application/json"
_FILE_PART_TYPE = "application/octet-stream"
# The service stops a comparison after four minutes, so its answer comes before this.
_TIMEOUT_SECONDS = 300
_REDLINE_PDF = "redline.pdf"
_TRACKED_CHANGES = "redline.docx"
_CHANGES = "changes.json"
_LISTED_TEXT_CHARACTERS = 200
_WEB_SCHEMES = ("https://", "http://")


@dataclass(frozen=True)
class Options:
    detect_moves: bool = True
    changed_pages_only: bool = False
    settings_page: bool = True


@dataclass(frozen=True)
class Change:
    number: int
    kind: str
    text: str


@dataclass(frozen=True)
class Comparison:
    """The files saved, and the changes the comparison listed. An older service answers the redline PDF alone, and
    then there is no Word document and no list."""

    redline_pdf: Path
    tracked_changes: Path | None
    changes_json: Path | None
    changes: tuple[Change, ...]


class CompareError(Exception):
    """The comparison was refused or could not be made. The message says what to do about it."""

    def __init__(self, message: str, *, code: str | None = None, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retry_after_seconds = retry_after_seconds


def compare(
    original: Path,
    modified: Path,
    *,
    folder: Path | None = None,
    options: Options | None = None,
    url: str = PUBLIC_URL,
) -> Comparison:
    """Saves the results in ``folder``, by default the modified document's own, named after the modified document.

    Raises:
        CompareError: a document cannot be read, the results cannot be saved, the service refused the documents, or
            the service could not be reached.
    """
    if not url.startswith(_WEB_SCHEMES):
        raise CompareError(f"The service address {url} does not start with https:// or http://, so check it.")
    body, content_type = _form(original, modified, options if options is not None else Options())
    # A folder the results cannot go in is refused before the documents are sent.
    target = folder if folder is not None else modified.parent
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise CompareError(_unsaved(target, error)) from None
    request = Request(
        f"{url.rstrip('/')}{_COMPARE_PATH}",
        data=body,
        method="POST",
        headers={
            "Content-Type": content_type,
            "Accept": f"{_ZIP}, {_PDF}, {_JSON}",
            "User-Agent": f"alaro-compare/{VERSION}",
        },
    )
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as answer:
            media_type = answer.headers.get_content_type()
            content = answer.read()
    except HTTPError as error:
        raise _refusal(error) from None
    except (OSError, HTTPException) as error:
        raise CompareError(f"Could not reach {url}: {_unreached(error)}.") from None
    try:
        return _saved(media_type, content, target, modified.stem)
    except OSError as error:
        raise CompareError(_unsaved(target, error)) from None


def summary(comparison: Comparison, *, listed: int = 100) -> str:
    lines = ["Saved:", f"  {comparison.redline_pdf}"]
    if comparison.tracked_changes is None or comparison.changes_json is None:
        lines.append("The service answered the redline PDF alone, with no Word document or list of changes.")
        return "\n".join(lines)
    lines += [f"  {comparison.tracked_changes}", f"  {comparison.changes_json}"]
    kinds = Counter(change.kind for change in comparison.changes)
    lines.append(
        f"{len(comparison.changes)} changes: {kinds['insertion']} insertions, {kinds['deletion']} deletions, "
        f"{kinds['movesource']} moved passages."
    )
    lines += [f"  {change.number}. {change.kind}: {_shortened(change.text)}" for change in comparison.changes[:listed]]
    unlisted = len(comparison.changes) - listed
    if unlisted > 0:
        lines.append(f"  {unlisted} more are in {comparison.changes_json}.")
    return "\n".join(lines)


def _form(original: Path, modified: Path, options: Options) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    fields = {
        "detect_moves": options.detect_moves,
        "changed_pages_only": options.changed_pages_only,
        "settings_page": options.settings_page,
    }
    parts = [
        _file_part(boundary, "original", _read(original, "original")),
        _file_part(boundary, "modified", _read(modified, "modified")),
        *(_field_part(boundary, name, str(value).lower()) for name, value in fields.items()),
        _field_part(boundary, "output", "zip"),
    ]
    return b"".join([*parts, f"--{boundary}--\r\n".encode()]), f"multipart/form-data; boundary={boundary}"


def _read(path: Path, side: str) -> tuple[str, bytes]:
    try:
        if not path.is_file():
            raise CompareError(f"The {side} document {path} is not a file, so check its path.")
        return path.name, path.read_bytes()
    except OSError as error:
        raise CompareError(
            f"The {side} document {path} could not be read ({_reason(error)}), so check it opens."
        ) from None


def _file_part(boundary: str, name: str, document: tuple[str, bytes]) -> bytes:
    filename, content = document
    # A form field's file name keeps its quotes and line breaks only percent-encoded.
    quoted = filename.replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{name}"; filename="{quoted}"\r\n'
        f"Content-Type: {_FILE_PART_TYPE}\r\n\r\n"
    )
    return head.encode() + content + b"\r\n"


def _field_part(boundary: str, name: str, value: str) -> bytes:
    return f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()


def _refusal(error: HTTPError) -> CompareError:
    retry_after = error.headers.get("Retry-After")
    try:
        refused = json.loads(error.read())
    except ValueError:
        refused = None
    message = refused.get("message") if isinstance(refused, dict) else None
    if not isinstance(message, str):
        return CompareError(f"The service answered {error.code} {error.reason}, so try again in a moment.")
    code = refused.get("code") if isinstance(refused, dict) else None
    return CompareError(
        message,
        code=code if isinstance(code, str) else None,
        retry_after_seconds=int(retry_after) if retry_after is not None and retry_after.isdigit() else None,
    )


def _saved(media_type: str, content: bytes, folder: Path, name: str) -> Comparison:
    if media_type == _PDF:
        return Comparison(
            redline_pdf=_written(content, folder / f"{name} redline.pdf"),
            tracked_changes=None,
            changes_json=None,
            changes=(),
        )
    if media_type != _ZIP:
        raise CompareError(f"The service answered {media_type}, which this version of alaro-compare cannot read.")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            redline_pdf, tracked_changes, changes = (
                archive.read(member) for member in (_REDLINE_PDF, _TRACKED_CHANGES, _CHANGES)
            )
        listed = tuple(_changes_in(json.loads(changes)))
    except (KeyError, ValueError, zipfile.BadZipFile):
        raise CompareError("The service's answer could not be read, so try again in a moment.") from None
    return Comparison(
        redline_pdf=_written(redline_pdf, folder / f"{name} redline.pdf"),
        tracked_changes=_written(tracked_changes, folder / f"{name} redline.docx"),
        changes_json=_written(changes, folder / f"{name} changes.json"),
        changes=listed,
    )


def _written(content: bytes, path: Path) -> Path:
    candidate = path
    number = 1
    while True:
        try:
            with candidate.open("xb") as file:
                file.write(content)
        except FileExistsError:
            number += 1
            candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
            continue
        return candidate


def _changes_in(node: Any) -> Iterator[Change]:
    if isinstance(node, list):
        for child in node:
            yield from _changes_in(child)
        return
    if not isinstance(node, dict):
        return
    if node.get("_type") == "change":
        yield Change(number=node["number"], kind=node["type"], text=_text_of(node.get("content", [])))
        return
    for child in node.values():
        yield from _changes_in(child)


def _text_of(node: Any) -> str:
    if isinstance(node, list):
        return "".join(_text_of(child) for child in node)
    if isinstance(node, dict):
        text = node.get("text")
        return text if isinstance(text, str) else _text_of(node.get("content", []))
    return ""


def _shortened(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= _LISTED_TEXT_CHARACTERS else f"{flat[: _LISTED_TEXT_CHARACTERS - 1]}…"


def _unreached(error: OSError | HTTPException) -> str:
    if isinstance(error, URLError):
        return str(error.reason)
    if isinstance(error, TimeoutError):
        return "it took too long to answer"
    return str(error) or type(error).__name__


def _unsaved(folder: Path, error: OSError) -> str:
    return f"The results cannot be saved in {folder} ({_reason(error)}), so choose another folder."


def _reason(error: OSError) -> str:
    return error.strerror or str(error) or type(error).__name__
