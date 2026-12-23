from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest
from alaro_compare.cli import main

from .service import StandInService, refusal


class TestMain:
    def test_compares_with_the_options_chosen_and_prints_where_each_file_is(
        self,
        service: StandInService,
        documents: tuple[Path, Path],
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        arguments = [str(path) for path in documents]

        ended = main([*arguments, "--url", service.url, "--no-moves", "--changed-pages-only", "--no-settings-page"])

        assert ended == 0
        [sent] = service.sent
        assert sent.fields == {
            "detect_moves": "false",
            "changed_pages_only": "true",
            "settings_page": "false",
            "output": "zip",
        }
        printed = capsys.readouterr().out
        assert f"  {tmp_path / 'lease v2 redline.pdf'}\n" in printed
        assert "  2. insertion: June\n" in printed

    def test_saves_in_the_folder_it_is_given(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        folder = tmp_path / "out"

        ended = main([*(str(path) for path in documents), "--out", str(folder), "--url", service.url])

        assert ended == 0
        assert (folder / "lease v2 redline.docx").is_file()

    def test_prints_the_refusal_and_ends_with_one(
        self, service: StandInService, documents: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        message = "The modified document is protected with a password, so remove the password and try again."
        service.answer = refusal(422, "password_protected", message)

        ended = main([*(str(path) for path in documents), "--url", service.url])

        assert ended == 1
        assert capsys.readouterr() == ("", f"{message}\n")

    def test_sends_to_the_service_the_environment_names(
        self, service: StandInService, documents: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ALARO_COMPARE_URL", service.url)

        ended = main([str(path) for path in documents])

        assert ended == 0
        assert len(service.sent) == 1

    def test_serves_the_mcp_server_on_standard_input_and_output(
        self, service: StandInService, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        answers = io.StringIO()
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"jsonrpc": "2.0", "id": 7, "method": "ping"}\n'))
        monkeypatch.setattr(sys, "stdout", answers)

        ended = main(["mcp", "--url", service.url])

        assert ended == 0
        assert json.loads(answers.getvalue()) == {"jsonrpc": "2.0", "id": 7, "result": {}}
