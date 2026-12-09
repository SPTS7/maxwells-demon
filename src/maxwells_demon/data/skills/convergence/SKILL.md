---
name: convergence
description: Use when a number depends on a resolution, step size, system size or cutoff.
---
# Convergence

Resolution, step size, cutoff (geometric refinement)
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

System size (finite-size extrapolation)
5. Corrections go as a power of L with an exponent ω that is usually unknown, so
   Richardson does not apply. With ω free, run at least five sizes, roughly doubling L,
   so the drop-one refit still has four; with fewer, fix ω from theory and say so. Take
   each size's statistical error from `uncertainty`.
6. Pipe `{"L": [...], "f": [...], "sigma": [...]}` (add `"omega": <value>` to fix it) to
   `python` on this skill's `scripts/fss.py`: a weighted fit of f(L) = f∞ + a·L^(−ω).
   ω, a and f∞ are strongly correlated, so the script scans ω and widens the error of f∞
   over every ω within Δχ² = 1; never quote f∞'s error at the best ω alone. Fix the form
   and the sizes in `prereg.md` (`fitting`'s rules).
7. The script refits without the smallest size and tests the shift of f∞ against its own
   error (`"significant"`: |shift| > 2·√(err_drop² − err²)). A significant shift is a
   systematic error, and means the sizes are not asymptotic: add a larger L. Otherwise
   write "drop-smallest shift consistent with stat"; do not add it as syst. ω pinned at
   the edge of the scan, or `chi2_p` < 0.01, also means the model or the sizes are wrong.
8. Report f∞ ± stat (± syst when significant), ω with its range, the sizes used, χ² per
   degree of freedom and its p-value.

Stop if you would quote a value from one resolution or one size as converged.
