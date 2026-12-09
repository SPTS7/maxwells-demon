---
name: promote-routine
description: Use when code written in a study is needed a second time.
---
1. Move it to `library/<module>.py` with a one-line docstring (it becomes the registry line).
2. Add a test under `tests/`.
3. Run `demon index` (updates `library/REGISTRY.md`).
4. Import it from each open study that used it; delete that copy. Never edit code inside a closed study.
5. Commit.

Stop if the move would change what the routine computes: move first, change it in a later commit.
