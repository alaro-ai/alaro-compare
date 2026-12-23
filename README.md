# Alaro Compare

Compare two versions of a document on your computer with Alaro Compare. It reads Word documents (.docx) and PDFs, and the two versions may be one of each. You get back:

- a redline PDF that marks what changed,
- a Word document with the changes as tracked changes, to accept or reject in Word,
- the list of changes as JSON.

The two documents are sent to the Alaro Compare service at https://compare.alaro.ai to be compared. No sign-up. No documents stored.

You can use it in three ways: as a plugin for Claude Code or Codex, as a command in a terminal, or as a local MCP server for another AI assistant. It needs Python 3.9 or later and nothing else.

## Install the plugin in Claude Code

```sh
claude plugin marketplace add alaro-ai/alaro-compare
claude plugin install alaro-compare@alaro
```

## Install the plugin in Codex

```sh
codex plugin marketplace add alaro-ai/alaro-compare
```

Then enter `/plugins` in Codex, install Alaro Compare from the Alaro marketplace, and start a new session.

## What the plugin does

The plugin gives the assistant the `compare_documents` tool and a short skill on when and how to use it. Name the two versions of a document and ask the assistant to compare them.

The plugin starts the tool's server with `python3 server.py` from its own folder, which runs the code in `src/` with nothing else installed, so the assistant must be able to start `python3`. The server sends the two documents to https://compare.alaro.ai, or to the address in `ALARO_COMPARE_URL`, and saves what comes back beside the later version. It fetches nothing else and installs nothing.

## Run it in a terminal

You need [uv](https://docs.astral.sh/uv/).

```sh
uvx --from git+https://github.com/alaro-ai/alaro-compare alaro-compare "lease v1.docx" "lease v2.docx"
```

The earlier version comes first. This saves `lease v2 redline.pdf`, `lease v2 redline.docx` and `lease v2 changes.json` beside the later version, then prints where it saved them and the changes it found. It never writes over a file that is already there. It adds a number to the new file's name instead.

| Option | What it does |
| --- | --- |
| `--out FOLDER` | Saves the results in FOLDER instead. |
| `--no-moves` | Shows text that moved as a deletion and an insertion. |
| `--changed-pages-only` | Leaves the pages with no change out of the redline PDF. |
| `--no-settings-page` | Leaves out the redline PDF's last page, which lists the settings used. |
| `--url URL` | Sends the documents to another Alaro Compare service, such as `https://compare.example.com`. The environment variable `ALARO_COMPARE_URL` does the same. |

When the service refuses the documents, the command prints why and what to change, and ends with exit code 1.

## Use it from another AI assistant

`alaro-compare mcp` runs a local MCP server over standard input and output. Its one tool, `compare_documents`, takes the full paths of the two versions, saves the results as the command does, and answers where it saved them and the changes it found.

For an assistant that reads its MCP servers from an `mcpServers` setting:

```json
{
  "mcpServers": {
    "alaro-compare": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/alaro-ai/alaro-compare", "alaro-compare", "mcp"]
    }
  }
}
```

When the assistant cannot find `uvx`, give its full path, which `which uvx` prints, as the command.

## Without this package

An assistant that can run commands needs nothing installed. This one command compares two files and saves the three results in `redline.zip`:

```sh
curl --fail-with-body -sS -o redline.zip -F original=@old.docx -F modified=@new.docx -F output=zip https://compare.alaro.ai/api/v1/compare
```

https://compare.alaro.ai/agents.txt gives its options, its limits and what comes back.

## What is in this repository

| File | What it is |
| --- | --- |
| `.claude-plugin/plugin.json` and `.mcp.json` | The plugin for Claude Code |
| `plugin.json` and `mcp.json` | The plugin for Codex, in the Agent Plugins format |
| `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` | A marketplace of this one plugin, for Claude Code and for Codex |
| `skills/compare-documents/SKILL.md` | The skill both assistants read |
| `server.py` | Starts the MCP server from this folder |
| `src/alaro_compare/` | The command and the MCP server |
| `tests/` | Their tests, against a stand-in for the service |

## License

MIT. See [LICENSE](LICENSE).
