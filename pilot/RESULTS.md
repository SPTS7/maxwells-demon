# Pilot results, Dec 26, 2026

12 runs, Claude Sonnet subagents, scored by the rules in [PREREG.md](PREREG.md). None repeated.

| Problem | Exact | A | B | C | D (challenger) |
|---|---|---|---|---|---|
| drift | 0 | 0 | 0 | 0 | 0 |
| passage (log10) | 9.389 | 9.3891 | 9.38914 | 9.38914 | 9.3891 |
| survival (log10) | -9.308 | -9.308454 | -9.308454 | -9.308454 | -9.308454 |

- Wrong answers among the nine plain runs: 0.
- Contradictions between any two runs: 0.
- A against D: all three established; no right claim disputed.
- Total tokens per run: solvers 48k to 53k, challengers 52k to 56k.

**Reading.** The problems were too easy. Every run recognised the theory or derived it from the
code, and none relied on naive simulation. With no wrong answer, the pilot says nothing on
whether a blind challenger catches errors.

Limits: subagents in one container, not Claude Code started on its own; the folder and no-web
rules were instructions, not enforced, and were not audited.
