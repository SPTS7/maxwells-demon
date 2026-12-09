---
name: setup-project
description: "Use when `.demon/config.yaml` has `setup: pending`."
---
If `.demon/adopt/` exists and setup is pending, follow the `adopt-project` skill instead (`demon adopt guide` prints it).

Ask one topic at a time, in this order (a subagent returns unanswered topics under `Ask:` to the PI); wait for each answer, and ask a follow-up only where the answer is too vague to write down.

1. The physics and the questions: the system, what is unknown, what the user wants to find out.
2. Methods: simulation, analytic, data analysis; codes and languages already in use.
3. Data sources: where inputs come from, sizes, access, licences.
4. Conventions: units, sign conventions, notation the user insists on.
5. What counts as a result: the precision, comparison or proof that would settle a question; and known results the methods must reproduce (exact solutions, standard benchmarks, published values).
6. Collaborators and harnesses: who else works here, and which agent tools they use.

Then draft, without committing yet:

7. The `## This project` block of `AGENTS.md`, outside the `<!-- demon:managed start -->` … `<!-- demon:managed end -->` markers, at most 60 lines: facts from the answers above, in the user's terms.
8. The first rows of the `PLAN.md` questions table, `Q-01` onward, one per question the user named.
9. `harnesses` in `.demon/config.yaml`, from topic 6.
10. MCP servers: run `demon mcp list`, offer the presets that fit the methods and data, and note in the draft the ones the user accepts.
11. Project roles or skills under `.demon/agents` or `.demon/skills`, only if the user asked for one.

Then:

12. Show the user every file you wrote or changed, in full or as a diff, and wait for an explicit yes before any commit; apply their corrections and show again. A subagent (the `setup` role) never talks to the user: it stops here and returns the file list with `Ask: approve these changes?`; the PI shows the files, relays the answer, and re-delegates with the approval.
13. After the yes, run `demon sync --no-commit` (applies a `harnesses` change).
14. Commit `AGENTS.md`, `PLAN.md`, the changed `.demon/` files and every file the sync wrote (see `git status`) in one commit with `--trailer "Demon-Role: setup"`.
15. `demon mcp add <preset>` for each accepted preset (each one syncs and commits).
16. Run `demon setup done`.

Stop if you are about to commit anything the user has not seen and approved.
