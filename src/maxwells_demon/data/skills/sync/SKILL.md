---
name: sync
description: Use when demon was upgraded, `.demon/agents`, `.demon/skills` or `.demon/mcp.yaml` changed, or `demon check` reports `sync-current` or `toolkit-version`.
---
If demon was upgraded or migrations are pending: run `demon migrate --dry-run`, read the plan, `Ask:` the user, and on yes run `demon migrate --yes` (never migrate unasked; it also syncs and commits).

Otherwise:
1. Run `demon sync --dry-run` and read the diff.
2. Run `demon sync` (it commits its own change).

Stop if you are about to edit a generated file by hand: change its source under `.demon/` and sync.
