---
name: convergence
description: Use when a number depends on a resolution, step size, system size or cutoff.
---
# Convergence

1. Run three resolutions at a constant ratio r > 1 (h, h/r, h/r²), each through
   `demon run <study> -- <cmd>`.
2. Pipe `{"f": [f_coarse, f_medium, f_fine], "r": 2}` to `python` on this skill's
   `scripts/richardson.py`. It returns the observed order, the extrapolated value and the
   GCI (relative error band on the finest result).
3. Report the observed order next to the expected order of the method. A large gap means
   the runs are not in the asymptotic range: refine further.
4. If the sequence is not monotone, or the differences do not shrink, the script reports
   "not in the asymptotic range": write "not converged", give the three values, and do not
   extrapolate.
