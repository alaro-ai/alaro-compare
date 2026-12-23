from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from alaro_compare.mcp_server import PROTOCOL_VERSIONS, TOOL_NAME, serve

from .service import StandInService, refusal


def _exchanged(url: str, *lines: str) -> list[dict[str, Any]]:
    answers = io.StringIO()
    serve(io.StringIO("".join(f"{line}\n" for line in lines)), answers, url=url)
    return [json.loads(line) for line in answers.getvalue().splitlines()]


def _request(request_id: int, method: str, params: dict[str, Any] | None = None) -> str:
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    return json.dumps(message)


def _called(url: str, arguments: dict[str, Any]) -> dict[str, Any]:
    [answer] = _exchanged(url, _request(3, "tools/call", {"name": TOOL_NAME, "arguments": arguments}))
    return answer["result"]


class TestServe:
    @pytest.mark.parametrize(
        ("asked", "answered"),
        [("2025-06-18", "2025-06-18"), ("2024-11-05", "2024-11-05"), ("2099-01-01", PROTOCOL_VERSIONS[0])],
        ids=["one-it-speaks", "the-oldest-it-speaks", "one-it-does-not-know"],
    )
    def test_starts_in_the_version_asked_for_when_it_speaks_it_and_offers_its_tools(
        self, asked: str, answered: str
    ) -> None:
        [answer] = _exchanged(
            "https://compare.test",
            _request(1, "initialize", {"protocolVersion": asked, "capabilities": {}, "clientInfo": {"name": "a"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        )

        assert answer["id"] == 1
        assert answer["result"]["protocolVersion"] == answered
        assert answer["result"]["capabilities"] == {"tools": {}}
        assert answer["result"]["serverInfo"]["name"] == "alaro-compare"

    def test_lists_its_one_tool_with_the_two_paths_it_needs(self) -> None:
        [answer] = _exchanged("https://compare.test", _request(2, "tools/list"))

        [tool] = answer["result"]["tools"]
        assert tool["name"] == TOOL_NAME
        assert tool["inputSchema"]["required"] == ["original_path", "modified_path"]
        assert sorted(tool["inputSchema"]["properties"]) == [
            "changed_pages_only",
            "detect_moves",
            "modified_path",
            "original_path",
            "output_folder",
            "settings_page",
        ]

    def test_compares_the_two_documents_and_answers_where_the_results_are_and_the_changes(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        original, modified = documents

        result = _called(
            service.url,
            {
                "original_path": str(original),
                "modified_path": str(modified),
                "output_folder": str(tmp_path / "out"),
                "detect_moves": False,
            },
        )

        assert result["isError"] is False
        [content] = result["content"]
        assert content["type"] == "text"
        assert f"  {tmp_path / 'out' / 'lease v2 redline.docx'}\n" in content["text"]
        assert "  1. deletion: May\n" in content["text"]
        [sent] = service.sent
        assert sent.fields == {
            "detect_moves": "false",
            "changed_pages_only": "false",
            "settings_page": "true",
            "output": "zip",
        }

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            ({"modified_path": "/b.pdf"}, "original_path must be the full path of a file or folder."),
            (
                {"original_path": "/a.docx", "modified_path": "/b.pdf", "detect_moves": "no"},
                "detect_moves must be true or false.",
            ),
        ],
        ids=["no-original", "moves-not-a-boolean"],
    )
    def test_answers_arguments_it_cannot_use_as_an_error_the_assistant_reads(
        self, service: StandInService, arguments: dict[str, Any], message: str
    ) -> None:
        result = _called(service.url, arguments)

        assert result == {"content": [{"type": "text", "text": message}], "isError": True}
        assert service.sent == []

    def test_answers_a_folder_it_cannot_save_in_as_an_error_and_goes_on_serving(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        not_a_folder = tmp_path / "notes.txt"
        not_a_folder.write_text("A file, not a folder.")
        arguments = {
            "original_path": str(documents[0]),
            "modified_path": str(documents[1]),
            "output_folder": str(not_a_folder),
        }

        refused, pinged = _exchanged(
            service.url,
            _request(3, "tools/call", {"name": TOOL_NAME, "arguments": arguments}),
            _request(4, "ping"),
        )

        assert refused["result"]["isError"] is True
        assert refused["result"]["content"][0]["text"].startswith(f"The results cannot be saved in {not_a_folder} (")
        assert pinged == {"jsonrpc": "2.0", "id": 4, "result": {}}

    def test_answers_the_service_refusal_as_an_error_the_assistant_reads(
        self, service: StandInService, documents: tuple[Path, Path]
    ) -> None:
        message = "The original document is a PDF with no text to compare, such as a scan."
        service.answer = refusal(422, "scanned_pdf", message)

        result = _called(service.url, {"original_path": str(documents[0]), "modified_path": str(documents[1])})

        assert result == {"content": [{"type": "text", "text": message}], "isError": True}

    @pytest.mark.parametrize(
        ("line", "code"),
        [
            pytest.param("not json", -32700, id="not-json"),
            pytest.param("[1, 2]", -32600, id="not-a-request"),
            pytest.param(_request(4, "resources/list"), -32601, id="a-method-it-does-not-have"),
            pytest.param(_request(5, "tools/call", {"name": "delete_files"}), -32602, id="a-tool-it-does-not-have"),
        ],
    )
    def test_answers_a_message_it_cannot_follow_with_its_json_rpc_error(self, line: str, code: int) -> None:
        [answer] = _exchanged("https://compare.test", line)

        assert answer["error"]["code"] == code
        assert answer["error"]["message"]

    def test_answers_a_ping_and_nothing_to_a_notification_or_an_empty_line(self) -> None:
        answers = _exchanged(
            "https://compare.test",
            json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}),
            "",
            _request(6, "ping"),
        )

        assert answers == [{"jsonrpc": "2.0", "id": 6, "result": {}}]
