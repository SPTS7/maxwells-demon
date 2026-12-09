---
name: save-state
description: Use when ending a session, switching topic, or asked to save.
---
1. Run `demon save` (rewrites the generated sections of `STATE.md`, adds a stub to `log/<yyyy-mm>.md`).
2. In `STATE.md`, write "Half-done work": file, command, and what comes next, exact enough to resume cold. Write "Next steps" as IDs (`S-nnn`, `Q-nn`, `D-nnnn`), not restated content.
3. Replace the log stub with at most 5 lines of what was done.
4. Run `demon check --fast`; fix what it reports.
5. Commit with `--trailer "Demon-Role: <your role>"`.

Stop if "Half-done work" would need the current conversation to make sense.
