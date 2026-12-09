---
name: sync
description: Use when demon was upgraded, `.demon/agents`, `.demon/skills` or `.demon/mcp.yaml` changed, or `demon check` reports `sync-current` or `toolkit-version`.
---
If demon was upgraded: run `demon migrate --dry-run`, read the plan, then `demon migrate` (it migrates, syncs and commits).

Otherwise:
1. Run `demon sync --dry-run` and read the diff.
2. Run `demon sync` (it commits its own change).

Stop if you are about to edit a generated file by hand: change its source under `.demon/` and sync.
