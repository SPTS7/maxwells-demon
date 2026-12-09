---
name: amend-prereg
description: Use when a locked prediction or analysis plan has to change.
---
1. Never edit `prereg.md` after the lock.
2. Write `amendments/A-nn-YYYY-MM-DD.md`: what changes, why, and whether any result was seen first.
3. Commit, then `demon lock <sid> --amendment <file>`; add `--results-seen` if any result was seen.

Stop if a result was seen and the amendment would not say so.
