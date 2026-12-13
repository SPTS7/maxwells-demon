# Harness facts

Established from each tool's own documentation on 2026-12-13. Anything the
documentation did not settle is marked **unverified**, and the adapters degrade
safely there. Neither tool is installed on the development machine, so the
adapters are tested by file layout only.

Note: the Gemini CLI documentation carries a banner saying Gemini CLI "was replaced
by Antigravity CLI on June 18th, 2026". Both adapters ship; `gemini-cli` is kept for
projects still using it.

## Gemini CLI

| | Fact | Source |
|---|---|---|
| (a) Instructions | Reads `GEMINI.md` by default. It does **not** read `AGENTS.md` unless `context.fileName` in `settings.json` lists it (example: `{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}`). | https://geminicli.com/docs/cli/gemini-md/ |
| (b) Skills | Workspace skills in `.gemini/skills/<name>/SKILL.md`, with `.agents/skills/` as an alias. YAML front matter `name` (should match the directory) and `description`. | https://geminicli.com/docs/cli/skills/ , https://geminicli.com/docs/cli/creating-skills/ |
| (c) MCP | Top-level `mcpServers` in `.gemini/settings.json` (project scope). Stdio: `command`, `args`, `env` (values expand `$VAR` / `${VAR}`). HTTP streaming: `httpUrl`. | https://geminicli.com/docs/tools/mcp-server/ |
| (d) Hooks | Yes: `hooks` in `settings.json`; events `SessionStart`, `BeforeTool`, `AfterTool`, `BeforeAgent`, `AfterAgent` and others; JSON on stdin and stdout, exit 2 blocks. The payload and output fields differ from Claude Code's and the full payload is **unverified**, so demon's `demon hook` commands are **not rendered** for this harness. | https://geminicli.com/docs/hooks/ |
| (e) Subagents | Yes: `.gemini/agents/<name>.md`, front matter `name`, `description`, optional `tools`, `model`. Omitting `tools` inherits every tool. The tool-name vocabulary is **unverified**, so roles are rendered as `role-<name>` skills, not subagents (a role's tool limits cannot be expressed safely). | https://geminicli.com/docs/core/subagents/ |

## Antigravity (`agy`)

| | Fact | Source |
|---|---|---|
| (a) Instructions | Reads `AGENTS.md` or `GEMINI.md` (workspace up to repository root) automatically, always on, no setting needed. | https://antigravity.google/docs/rules |
| (b) Skills | `<workspace>/.agents/skills/<name>/SKILL.md` (App, CLI, IDE). Front matter: `description` required, `name` optional (defaults to the folder name). | https://antigravity.google/docs/skills |
| (c) MCP | Workspace `.agents/mcp_config.json` (global `~/.gemini/config/mcp_config.json`). Root `mcpServers`; stdio `command`, `args`, `env`, `cwd`; remote `serverUrl` (or `url`), Streamable HTTP only. Whether `${VAR}` in `env` values is expanded is **unverified**: servers that need env vars are listed in notes, not written to the file. | https://antigravity.google/docs/mcp |
| (d) Hooks | Yes: `.agents/hooks.json`, keyed by hook name, events `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`; JSON on stdin/stdout, camelCase fields, exit codes undocumented. The `demon hook` commands speak Claude Code's payload, so they are **not rendered**; compatibility is **unverified**. | https://antigravity.google/docs/hooks |
| (e) Subagents | Yes: `.agents/agents/<name>.md`, front matter `name`, `description`, `tools` (string list), `model` (`inherit`, `flash`, `pro`). The docs warn that a misspelled tool name "may cause the subagent process to hang", and the full tool-name list is **unverified**, so roles are rendered as `role-<name>` skills. | https://antigravity.google/docs/subagents |

Other pages consulted: https://antigravity.google/docs/cli/plugins , https://antigravity.google/docs/cli/features
(neither gives more than the pages above).

## What demon renders

| Harness | Instruction file | Skills | Roles | MCP | Hooks |
|---|---|---|---|---|---|
| `gemini-cli` | `AGENTS.md` via `context.fileName` in `.gemini/settings.json` | `.gemini/skills/` | `role-<name>` skills | `mcpServers` in `.gemini/settings.json` | none (unverified) |
| `antigravity` | `AGENTS.md` (read unprompted) | `.agents/skills/` | `role-<name>` skills | `.agents/mcp_config.json`; servers needing env vars in notes | none (unverified) |

Shared files (`.gemini/settings.json`, `.agents/mcp_config.json`) are merged, not
replaced: demon adds its own MCP servers (recorded by name in `.demon/generated.json`)
and, for Gemini CLI, `AGENTS.md` to `context.fileName`. Dropping a harness removes
demon's servers again; `AGENTS.md` stays in `context.fileName` (it is harmless and
cannot be told apart from a user's own entry).
