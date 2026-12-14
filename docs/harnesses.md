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

## OpenCode (`opencode`)

Established from the official documentation on 2026-12-14.

| | Fact | Source |
|---|---|---|
| (a) Instructions | Reads `AGENTS.md` from the workspace up to the project root automatically (falls back to `CLAUDE.md` only where there is no `AGENTS.md`). Nothing to configure. | https://opencode.ai/docs/rules/ |
| (b) Skills | Project `.opencode/skills/<id>/SKILL.md` (also reads `.claude/skills/` and `.agents/skills/`). The ID comes from the folder; front matter `name` and `description` (the description is needed for the model to see the skill). | https://opencode.ai/docs/skills/ |
| (c) MCP | `opencode.json` (or `.jsonc`) at the project root, `"$schema": "https://opencode.ai/config.json"`. V2 shape `mcp.servers.<name>`. Local: `{"type": "local", "command": [cmd, ...args], "environment": {"KEY": "{env:KEY}"}}`; remote: `{"type": "remote", "url": ...}`. `{env:NAME}` is expanded, `$NAME` is not. A flat V1 `mcp` object (server entries directly under `mcp`) is **not rewritten**, and an `opencode.jsonc` with no `opencode.json` is **not edited** (comments would be lost): demon's servers are printed as notes instead. | https://opencode.ai/docs/mcp-servers/ , https://opencode.ai/docs/config/ |
| (d) Hooks | Only JS/TS plugins in `.opencode/plugins/`; demon's shell `demon hook` commands do not fit. **Not rendered.** | https://opencode.ai/docs/plugins/ |
| (e) Subagents | `.opencode/agents/<name>.md` with `description`, `mode: subagent` and, in V2, a `permissions` list of `{action, resource, effect}`. The docs say the V1 fields (`tools` map, `permission`) must not be used in V2 configs, and installed versions may still be V1: which an installed opencode accepts is **unverified**, so roles are rendered as `role-<name>` skills. | https://opencode.ai/docs/agents/ , https://opencode.ai/docs/permissions/ , https://opencode.ai/docs/tools/ |

## pi (`pi`)

Established from the official documentation on 2026-12-14.

| | Fact | Source |
|---|---|---|
| (a) Instructions | Reads `AGENTS.md` (also `CLAUDE.md`) in the working directory and its parents, without project trust. Nothing to configure. | https://github.com/earendil-works/pi/tree/main/packages/coding-agent (README.md, docs/configuration.md) |
| (b) Skills | Project `.pi/skills/<name>/SKILL.md` (Agent Skills spec). `name`: lowercase letters, digits, hyphens, no leading, trailing or double hyphen, at most 64 characters; `description` at most 1024 characters; a skill without a description is not loaded. A test checks every shipped skill and every `role-<name>` against these limits. | docs/skills.md (same repository), https://pi.dev/ |
| (c) MCP | Built in. Project `.pi/mcp.json`, top key `mcpServers`. Stdio `{"command": "<exe>", "args": [...], "env": {"KEY": "${KEY}"}}`; HTTP `{"url": "<url>"}`. `${NAME}` is expanded in `env` and `headers`. Server names: letters, digits, `_`, `-` only (demon's names already fit). | docs/mcp.md, docs/settings.md |
| (d) Project trust | pi loads project `.pi/skills`, `.pi/mcp.json` (and `.agents/skills`) only after the user trusts the project (prompt at start, or `/trust`). `AGENTS.md` loads without trust. `demon sync` prints a note saying so while `pi` is a harness. | docs/security.md |
| (e) Hooks | TypeScript extensions only (`.pi/extensions/`; `tool_call` can block). **Not rendered.** | docs/extensions.md |
| (f) Subagents | None, by design: roles are rendered as `role-<name>` skills. | README.md |

Overlap: OpenCode also reads `.claude/skills/` and `.agents/skills/`, and pi also reads
`.agents/skills/`. With `claude-code`, `generic` or `antigravity` selected as well, the same
skills are found twice (same names, same text). pi keeps the first and warns; what OpenCode
does with a duplicate name is **unverified**. Select only the harnesses you use.

Not covered by the documentation read: whether an installed opencode is V1 or V2 (demon
handles both MCP shapes as described above); neither tool is installed on the development
machine, so both adapters are tested by file layout only.

## What demon renders

| Harness | Instruction file | Skills | Roles | MCP | Hooks |
|---|---|---|---|---|---|
| `gemini-cli` | `AGENTS.md` via `context.fileName` in `.gemini/settings.json` | `.gemini/skills/` | `role-<name>` skills | `mcpServers` in `.gemini/settings.json` | none (unverified) |
| `antigravity` | `AGENTS.md` (read unprompted) | `.agents/skills/` | `role-<name>` skills | `.agents/mcp_config.json`; servers needing env vars in notes | none (unverified) |
| `opencode` | `AGENTS.md` (read unprompted) | `.opencode/skills/` | `role-<name>` skills (subagent format unverified) | `mcp.servers` in `opencode.json`; V1 or `.jsonc` configs get notes | none (plugins are JS/TS) |
| `pi` | `AGENTS.md` (read without trust) | `.pi/skills/` | `role-<name>` skills (pi has no subagents) | `mcpServers` in `.pi/mcp.json` | none (extensions are TypeScript) |

Shared files (`.gemini/settings.json`, `.agents/mcp_config.json`, `opencode.json`, `.pi/mcp.json`) are merged, not
replaced: demon adds its own MCP servers (recorded by name in `.demon/generated.json`)
and, for Gemini CLI, `AGENTS.md` to `context.fileName`. Dropping a harness removes
demon's servers again; `AGENTS.md` stays in `context.fileName` (it is harmless and
cannot be told apart from a user's own entry). `opencode.json` and `.pi/mcp.json` that
hold nothing else are deleted when their harness is dropped; `opencode.json` gets `$schema`
only if absent.
