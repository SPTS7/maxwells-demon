---
name: uncertainty
description: Use when attaching an error bar or confidence interval to a number.
---
# Uncertainty

1. The resampling unit is the one in the study's locked `prereg.md` analysis plan:
   independent runs or seeds, never correlated samples within one run (time steps,
   sweeps, neighbouring sites).
2. Pipe `{"values": [...], "units": [...], "stat": "mean", "level": 0.95, "seed": 0}` to
   `python` on this skill's `scripts/bootstrap.py`; `units[i]` names the unit value i came
   from. Whole units are resampled together.
3. Report estimate, interval, level, the resampling unit and the number of units, e.g.
   "0.412 (95 % CI 0.398–0.427, cluster bootstrap over 24 seeds)".
4. With fewer than about 10 units, report the values or their spread (min–max, standard
   deviation over units), not an interval.
