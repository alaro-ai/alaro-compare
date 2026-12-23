"""A local MCP server over standard input and output, one JSON-RPC message a line, with one tool that compares two
documents on this computer. It reads one message at a time, so a comparison answers before the next message is read."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TextIO

from .comparing import VERSION, CompareError, Options, compare, summary

# Newest first. A client that asks for a version not listed here is answered with the newest.
PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TOOL_NAME = "compare_documents"
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
_PATH_FIELDS = ("original_path", "modified_path")
_DEFAULTS = Options()
_TOOL = {
    "name": TOOL_NAME,
    "title": "Compare two documents",
    "description": (
        "Compare two versions of a document on this computer with Alaro Compare. It reads Word documents (.docx) and "
        "PDFs, and the two versions may be one of each. Saves a redline PDF, a Word document with the changes as "
        "tracked changes, and the list of changes as JSON, beside the modified document unless output_folder names "
        "another folder, and answers where each was saved and the changes it found. The two documents are sent to "
        "the Alaro Compare service to be compared. No sign-up. No documents stored."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "original_path": {"type": "string", "description": "The full path of the earlier version"},
            "modified_path": {"type": "string", "description": "The full path of the later version"},
            "output_folder": {
                "type": "string",
                "description": "The full path of the folder to save the results in. By default the modified "
                "document's folder. A file already there is never written over.",
            },
            "detect_moves": {
                "type": "boolean",
                "default": True,
                "description": "Mark text that moved as moved. Switched off, it shows as a deletion and an insertion.",
            },
            "changed_pages_only": {
                "type": "boolean",
                "default": False,
                "description": "Leave the pages with no change out of the redline PDF, except the first page and the "
                "summary at the end.",
            },
            "settings_page": {
                "type": "boolean",
                "default": True,
                "description": "End the redline PDF with a page that lists the settings the comparison used.",
            },
        },
        "required": list(_PATH_FIELDS),
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True},
}


class _InvalidParams(Exception):
    pass


def serve(stdin: TextIO, stdout: TextIO, *, url: str) -> None:
    for line in stdin:
        if not line.strip():
            continue
        answer = _answer(line, url)
        if answer is not None:
            stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
            stdout.flush()


def _answer(line: str, url: str) -> dict[str, Any] | None:
    try:
        message = json.loads(line)
    except ValueError:
        return _error(None, PARSE_ERROR, "The message is not JSON.")
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        return _error(None, INVALID_REQUEST, "The message is not a JSON-RPC request.")
    if "id" not in message:
        return None
    request_id = message["id"]
    params = _members(message.get("params"))
    method = message["method"]
    try:
        if method == "initialize":
            return _result(request_id, _initialized(params))
        if method == "ping":
            return _result(request_id, {})
        if method == "tools/list":
            return _result(request_id, {"tools": [_TOOL]})
        if method == "tools/call":
            return _result(request_id, _called(params, url))
    except _InvalidParams as invalid:
        return _error(request_id, INVALID_PARAMS, str(invalid))
    return _error(request_id, METHOD_NOT_FOUND, f"This server has no method {method}.")


def _initialized(params: dict[str, Any]) -> dict[str, Any]:
    asked = params.get("protocolVersion")
    return {
        "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
        "capabilities": {"tools": {}},
        "serverInfo": {"name": "alaro-compare", "title": "Alaro Compare", "version": VERSION},
    }


def _called(params: dict[str, Any], url: str) -> dict[str, Any]:
    if params.get("name") != TOOL_NAME:
        raise _InvalidParams(f"This server has no tool {params.get('name')}; its one tool is {TOOL_NAME}.")
    arguments = _members(params.get("arguments"))
    try:
        original, modified = (_path(arguments, field) for field in _PATH_FIELDS)
        folder = _path(arguments, "output_folder") if "output_folder" in arguments else None
        options = Options(
            detect_moves=_flag(arguments, "detect_moves", default=_DEFAULTS.detect_moves),
            changed_pages_only=_flag(arguments, "changed_pages_only", default=_DEFAULTS.changed_pages_only),
            settings_page=_flag(arguments, "settings_page", default=_DEFAULTS.settings_page),
        )
        comparison = compare(original, modified, folder=folder, options=options, url=url)
    except CompareError as error:
        return {"content": [{"type": "text", "text": error.message}], "isError": True}
    return {"content": [{"type": "text", "text": summary(comparison)}], "isError": False}


def _members(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {str(name): member for name, member in value.items()}


def _path(arguments: dict[str, Any], field: str) -> Path:
    value = arguments.get(field)
    if not isinstance(value, str) or not value.strip():
        raise CompareError(f"{field} must be the full path of a file or folder.")
    return Path(value).expanduser()


def _flag(arguments: dict[str, Any], field: str, *, default: bool) -> bool:
    value = arguments.get(field, default)
    if not isinstance(value, bool):
        raise CompareError(f"{field} must be true or false.")
    return value


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
