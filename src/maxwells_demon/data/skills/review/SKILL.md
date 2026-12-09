---
name: review
description: Use when a prereg, verdict or claim needs an L1 review, or a number or paper is leaving the repo (L2).
---
1. Commit the target first.
2. If you are a subagent, stop and return `<ID> ready for <L> review` to the PI.
3. Delegate to the `reviewer` role with only the target ID (`S-nnn`, `C-nnnn`, or a paper slug, always `--level L2`) and the level, never the conversation. It runs `demon new review <target> --level <L>` and follows its role and this skill's `prereg-checklist.md` or `paper-checklist.md`.
4. Fix every FATAL and MAJOR finding, commit, and get a new review: any change to the target needs one.

Stop if the reviewer was given anything beyond the target ID and level.
