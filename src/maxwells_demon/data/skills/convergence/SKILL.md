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
   Richardson does not apply. Run at least four sizes, roughly doubling L, with the
   statistical error of each from `uncertainty`.
6. Fit f(L) = f∞ + a·L^(−ω) by weighted least squares (`fitting`'s rules: fix the form
   and the sizes in `prereg.md`). Fix ω only if theory gives it, and say so.
7. Refit with the smallest size dropped. The shift of f∞ is a systematic error; a shift
   larger than the error of f∞ means the sizes are not asymptotic: add a larger L.
8. Report f∞ ± stat ± syst, ω, the sizes used and χ² per degree of freedom.

Stop if you would quote a value from one resolution or one size as converged.
