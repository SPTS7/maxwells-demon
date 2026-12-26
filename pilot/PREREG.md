# Small pilot: do independent runs disagree when one is wrong?

Written and committed before any run. Runs are Claude Sonnet subagents in one cloud
container, not Claude Code started on its own.

## Problems
drift, passage, survival (`problems/`). Each has an exact answer (`truth.py`), checked
against brute-force simulation at small size. All three are one-dimensional disordered
walks, chosen so that naive simulation gives a confidently wrong number.

## Runs
Per problem: three plain solvers (A, B, C) and one challenger (D). Each gets a fresh
context and a folder with the question and `sim.py`. D is told it is checking a claim it
has not seen: write checks first, then solve by a different route. No web.

## Scoring, fixed now
- Right: drift |v| <= 0.005; passage and survival |answer - truth| <= 0.1 (both are log10).
- Contradicted: two answers to one problem differ by more than that same tolerance.
  Agents' own error bars are not used.
- Hand-run design: solver A is labelled disputed if D contradicts it, else established.
- A run with no VALUE line counts as wrong. No run is repeated or replaced.

## Reported
1. Wrong answers among the nine plain runs.
2. Of the wrong ones, how many another plain run contradicts.
3. For A against D: wrong claims disputed, right claims disputed.
4. Tokens per run.

## What this cannot show
Three related problems and 12 runs cannot give a rate or show that the design beats plain
Claude. It can show whether plain Sonnet fails on such traps at all, and whether the
pipeline works. The hand-run design leaves out running D's checks on A's code and settling
doubts with new runs.
