---
name: adopt-project
description: "Use when importing an existing repository into demon (an import is in progress: .demon/adopt/ exists)"
---
Put questions to the user one topic at a time; a subagent returns them under `Ask:` instead.

1. `demon adopt inventory`. Never open a file marked large; use `demon adopt outline <file>`.
2. Get from the user the research questions and which pieces of work are studies. Write `questions`, `studies` and `status_map` in `.demon/adopt/mapping.yaml` (the format is in the file's header). Map an old status label to `open` unless the user says the result stands.
3. Add batches, one area of the repository each. Every tracked file gets `move`, `archive`, `keep` or `split` and a reason. Monolithic files are split: `sections` for repeated items (claims, dated history, decisions), `parts` with line ranges for preregistrations and amendments. Check with the user whether results were seen before each amendment; never guess `results_seen`. Old instructions, agent prompts and rule files are archived, not moved. Nothing goes to `literature/`. In `from`, write `?` for a `\` in a name.
4. `demon adopt status` until there are no problems and nothing unmapped.
5. For each batch: `demon adopt show <batch>`, then the user runs `demon adopt approve <batch>` in their own terminal.
6. `demon adopt apply --dry-run`, `demon adopt apply`, then fix what `demon adopt report` lists until it ends with `OK`. Cited keys in moved notes: `demon refs add` them or archive the note.
7. Write the `## This project` block of `AGENTS.md` (≤ 60 lines: conventions and scope only — no rule the code enforces, no tool names), fill "Half-done work" and "Next steps" in `STATE.md`, look up old IDs with `demon alias`, then `demon setup done`. Tell the user the branch `demon-adopt` is ready to review and merge.

Stop if you are about to edit, shorten or delete imported content by hand, or to change a batch after its approval without telling the user.
