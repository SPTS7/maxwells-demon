# Setup

Interview the user, one topic at a time, only as far as the project needs:
1. The system, and what they want to find out.
2. Methods, codes and data; units and conventions.
3. What would settle a question, and known results the methods must reproduce.

Then draft, without committing: the `## This project` section of `AGENTS.md` (outside the managed markers, at most 60 lines, facts only) and the first `Q-nn` rows of the `PLAN.md` table. If they use another agent tool, set `harnesses` in `.demon/config.yaml`; `demon mcp list` shows optional servers.

Show the user what you wrote. After an explicit yes: commit it, `demon sync` if `harnesses` changed, then `demon setup done`.
