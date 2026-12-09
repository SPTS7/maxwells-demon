---
name: record-decision
description: Use when the user makes or must make a choice that shapes the work.
---
1. Run `demon new decision <slug>`; it prints the file.
2. Write the context and the options, each with its main cost.
3. A subagent stops here: commit with `--trailer "Demon-Role: <your role>"` and return the choice under `Ask:` to the PI.
4. Put the outcome, only in the user's words, in the front-matter `outcome:`; set `status: decided` only once the user has decided.
5. Cite the decision ID from `PLAN.md` or the study it affects.
6. Commit with `--trailer "Demon-Role: <your role>"`.

Stop if you are about to write an outcome the user has not stated.
