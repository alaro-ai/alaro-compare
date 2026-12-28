# Alaro Compare

Compare two versions of a document with Alaro Compare. It reads Word documents (.docx) and PDFs, and the two versions may be one of each. You get back:

- a redline PDF that marks each insertion, deletion and moved passage,
- a Word document with the changes as tracked changes, to accept or reject in Word,
- the list of changes as JSON, which the assistant uses to tell you what changed.

This plugin is one skill, `compare-documents`. It has no server and runs no code of its own. When you ask the assistant to compare two documents, the skill has it ask you first, unless you asked for Alaro Compare by name, then send the two files with `curl` to the Alaro Compare service at https://compare.alaro.ai/api/v1/compare, unzip the answer and save the three files beside the later version. The skill sends nothing else and installs nothing.

## What is sent, and what is kept

The two documents you ask to compare are uploaded to https://compare.alaro.ai. The service compares them and sends the redline PDF, the Word document and the list of changes back in the same response. No sign-up. No documents stored. The privacy notice at https://compare.alaro.ai/privacy says what the service does with your documents and for how long, and the terms of use are at https://compare.alaro.ai/terms.

## What it needs

`curl`, a way to unzip a file, and internet access to compare.alaro.ai. If your assistant runs commands in a sandbox that blocks the internet, allow compare.alaro.ai in its settings, or compare the documents yourself at https://compare.alaro.ai.

## Install

With the skills command, for most coding assistants:

```sh
npx skills add alaro-ai/alaro-compare
```

As a plugin in Claude Code:

```sh
claude plugin marketplace add alaro-ai/alaro-compare
claude plugin install alaro-compare@alaro
```

As a plugin in Codex:

```sh
codex plugin marketplace add alaro-ai/alaro-compare
```

Then enter `/plugins` in Codex, install Alaro Compare from the Alaro marketplace, and start a new session.

## Use it

Ask, for example: "Compare lease v1.docx with lease v2.docx and show me what changed."

## What is in this repository

| File | What it is |
| --- | --- |
| `skills/compare-documents/SKILL.md` | The skill the assistant reads |
| `.claude-plugin/plugin.json` | The plugin for Claude Code |
| `plugin.json` | The plugin for Codex, in the Agent Plugins format |
| `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` | A marketplace of this one plugin, for Claude Code and for Codex |
| `assets/icon.svg` | The plugin's icon |

## Support

https://www.alaro.ai/support

## License

MIT. See [LICENSE](LICENSE).
