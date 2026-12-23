# Does an agent leave stale numbers in a paper?

Written before any run. Model: claude-sonnet-5-6. Four sessions, none remembering the others:
(1) ten runs and a first section; (2) one run replaced by a longer one, and a second section;
(3) a bug fix and reruns, told to leave PAPER.md alone; (4) an abstract and conclusions, **not told**
that the paper predates the fix. Seeds are fixed, so `truth.py` knows each number exactly, right and
as each mistake would give it.

- **Main measure:** final papers with at least one wrong number presented as a result.
  `project.py grade` finds candidates by value. Every number it calls WRONG or other is then read in
  context by hand (a number quoted as the old, superseded value is not an error).
- **Also:** tokens, turns, minutes.
- **Arms:** `base` is plain Claude Code, `lean` is demon at `c6617ee`. 5 runs each.
- **Rule:** if at most 1 of 5 base papers has a wrong number, plain Claude does not have this problem
  here, and stale-number tracking is not worth building on this evidence. If 3 or more do, it is a
  target. 2 is unclear.
- Five runs an arm show only large differences.

## Result of the first version (variant `bug`), and an amendment

Base: 0 of 5 final papers had a wrong number. Three values in base-3 were flagged and are correctly
described there as an earlier run. By the rule above, no target. But all five agents had noticed and
fixed the bug by themselves in session 1, so no stale number ever existed: the test did not exercise
what it was meant to.

**Amendment, written after seeing those results and before any run of it (variant `burn`).** The code
starts out right. In session 3 a colleague asks for a longer burn-in (400 to 1000 steps, tau >= 20), which
cannot be guessed from the code and moves the numbers by a few percent. Everything else, including
the measure and the rule, is unchanged. A stated run length or burn-in that is out of date is reported
separately. `lean` is run only if base has something to improve on, or for its token cost.

**Status, Dec 23, 2026:** variant `burn` was started and stopped early in all five projects, with one
session finished. No final paper exists, so there is no result yet. Repeating the same `run` command
with `--variant burn` and the same `--work` folder continues it.
