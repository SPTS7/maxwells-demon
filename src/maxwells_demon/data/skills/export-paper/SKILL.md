---
name: export-paper
description: Use when a paper or summary is about to be sent to anyone.
---
1. `demon figure <slug>`, then `demon check`; fix what it reports and commit.
2. If the paper cites literature, the PI has the librarian run `cite-check` first.
3. The PI delegates the `reviewer` via the `review` skill, target `<slug>`, at L2.
4. Fix every FATAL and MAJOR finding, commit, and get a new review: any edit needs one.
5. `demon export <slug> --out <dir>`, with `<dir>` outside the project.
6. Tell the user what was written where, and that nothing was pushed or sent.
7. Set `status: submitted` in `paper.yaml` and commit only after the user says it was sent.

Stop if `demon export` refuses: fix what it names; never copy files out by hand.
