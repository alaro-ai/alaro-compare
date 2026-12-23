"""The folder is also a plugin for Claude Code and for Codex: these check that its manifests agree with the package and
that the server they start runs from the folder with nothing installed."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from alaro_compare.comparing import VERSION
from alaro_compare.mcp_server import TOOL_NAME

from .service import StandInService

_PLUGIN = Path(__file__).resolve().parents[1]
_NAME = "alaro-compare"
_SKILL = "compare-documents"
_STARTED_SECONDS = 60


def _read(relative: str) -> dict[str, Any]:
    return json.loads((_PLUGIN / relative).read_text())


def _request(request_id: int, method: str, params: dict[str, Any]) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})


class TestManifests:
    def test_each_names_the_plugin_and_the_package_version(self) -> None:
        [declared] = re.findall(r'^version = "([^"]+)"$', (_PLUGIN / "pyproject.toml").read_text(), re.MULTILINE)
        claude, portable = _read(".claude-plugin/plugin.json"), _read("plugin.json")

        assert declared == VERSION == claude["version"] == portable["version"]
        assert claude["name"] == portable["name"] == _NAME
        for marketplace in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            [entry] = _read(marketplace)["plugins"]
            assert entry["name"] == _NAME

    def test_each_names_the_licence_in_the_folder(self) -> None:
        [declared] = re.findall(r'^license = "([^"]+)"$', (_PLUGIN / "pyproject.toml").read_text(), re.MULTILINE)
        claude, portable = _read(".claude-plugin/plugin.json"), _read("plugin.json")

        assert declared == claude["license"] == portable["license"] == "MIT"
        assert (_PLUGIN / "LICENSE").read_text().startswith("MIT License\n")

    def test_each_image_a_manifest_names_is_in_the_plugin(self) -> None:
        interface = _read("plugin.json")["extensions"]["com.openai"]["interface"]

        for image in (_read(".claude-plugin/plugin.json")["icon"], interface["logo"], interface["composerIcon"]):
            assert (_PLUGIN / image).is_file(), image

    def test_the_skill_names_the_tool_the_server_offers(self) -> None:
        skill = (_PLUGIN / "skills" / _SKILL / "SKILL.md").read_text()

        assert f"\nname: {_SKILL}\n" in skill
        assert f"`{TOOL_NAME}`" in skill


class TestServer:
    @pytest.mark.parametrize(
        ("configuration", "root"),
        [(".mcp.json", "${CLAUDE_PLUGIN_ROOT}"), ("mcp.json", "${PLUGIN_ROOT}")],
        ids=["claude-code", "agent-plugins"],
    )
    def test_starts_from_the_plugin_folder_with_nothing_installed_and_compares(
        self, configuration: str, root: str, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        [server] = _read(configuration)["mcpServers"].values()
        assert server["command"] == "python3"
        arguments = [argument.replace(root, str(_PLUGIN)) for argument in server["args"]]
        folder = server.get("cwd", str(tmp_path)).replace(root, str(_PLUGIN))
        original, modified = documents
        messages = [
            _request(
                1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "a"}}
            ),
            _request(
                2,
                "tools/call",
                {"name": TOOL_NAME, "arguments": {"original_path": str(original), "modified_path": str(modified)}},
            ),
        ]

        # -I and -S leave out the test's packages, alaro-compare among them, as on a computer with nothing installed.
        finished = subprocess.run(
            [sys.executable, "-I", "-S", *arguments],
            input="".join(f"{message}\n" for message in messages),
            capture_output=True,
            text=True,
            check=True,
            timeout=_STARTED_SECONDS,
            cwd=folder,
            env={**os.environ, "ALARO_COMPARE_URL": service.url},
        )

        started, compared = (json.loads(line) for line in finished.stdout.splitlines())
        assert started["result"]["serverInfo"] == {"name": _NAME, "title": "Alaro Compare", "version": VERSION}
        assert compared["result"]["isError"] is False
        assert (tmp_path / "lease v2 redline.pdf").is_file()
        [sent] = service.sent
        assert sent.user_agent == f"{_NAME}/{VERSION}"
