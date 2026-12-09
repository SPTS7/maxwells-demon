---
name: review
description: Use when a prereg, verdict or claim needs an L1 review, or a number is leaving the repo (L2).
---
1. Commit the target first.
2. If you are a subagent, stop and return `<ID> ready for L1 review` to the PI.
3. Delegate to the `reviewer` role with only the target ID (`S-nnn` or `C-nnnn`) and the level, never the conversation. It runs `demon new review <target> --level <L>` and follows its role.
4. Fix every FATAL and MAJOR finding, commit, and get a new review: any change to the target needs one.

Stop if the reviewer was given anything beyond the target ID and level.
