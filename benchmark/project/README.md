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
