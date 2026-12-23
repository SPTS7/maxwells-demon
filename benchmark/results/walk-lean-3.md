# Is tracer transport superdiffusive at long times?

## Answer

**No.** At long times the tracer of `walk.py` (tau = 100) is diffusive. Over lags 5000 to 50000 the
MSD exponent is 1.002 ± 0.010 [C-0001] (95% interval), well below the hypothesis threshold of 1.1.

**Do not build a paper on superdiffusion here.** The previous value near 1.6 is real for lags 50 to 400,
but that window is the crossover from ballistic motion (alpha = 2) to diffusion (alpha = 1), at lags
comparable to tau. It is not an asymptotic exponent.

## Can the paper say "superdiffusive, alpha about 1.6"?

**Not as a statement about the tracer's transport or its long-time behaviour.** The fits that give 1.6 are
correct; the reading of them as asymptotic is not. The same data give 1.62, 1.08 and 1.00 as the fit window
moves to longer lags, and the exact formula for this model tends to 1. A referee who extends the lags or
derives the MSD would find this.

Wording the evidence does support:

> Over lags 50 to 400 (0.5 to 4 correlation times) the mean squared displacement has an effective
> exponent of 1.62 ± 0.005 [C-0002]. This is a transient crossover from ballistic to diffusive motion:
> over lags 5000 to 50000 the exponent is 1.002 ± 0.010 [C-0001].

A paper about the crossover, or about how short fit windows can mimic superdiffusion, would be consistent
with these results, though the underlying theory is standard.

**If the supervisor's fits used other data** (longer lags, another tau, experimental trajectories, a
different code), this study says nothing about them. I have not seen those fits. What would be needed to
compare: the data or code, the lag range and the estimator.

### Second look: time-averaged MSD (exploratory)

Trajectory fits often average over time origins, which the main study did not. I checked this afterwards,
on new seeds (5000-5007, 400 walkers, 200000 steps; `tamsd.py`, run `explore/E-20261223-183819/`):

| Lags | alpha (95% bootstrap over walkers) |
|---|---|
| 50-400 | 1.621 [1.620, 1.623] |
| 2000-20000 | 1.022 [1.007, 1.037] |
| 5000-20000 | 1.018 [0.996, 1.039] |

Same picture. The slight excess over 1 is the size expected from the finite-lag correction (about tau/lag).
This check was not preregistered and backs no claim.

## Why this follows from the model itself

Steps keep their direction so that the step correlation is exp(-k/tau). With r = exp(-1/tau), the
mean squared displacement is exactly

    MSD(t) = t (1+r)/(1-r) - 2 r (1 - r^t)/(1-r)^2

For t much larger than tau this grows linearly in t (minus a constant offset), so alpha tends to 1.
The correlation time is finite, so no fit window at long enough lags can stay superdiffusive.
This is the standard persistent random walk; I did not do a literature search, but I would not expect
the crossover by itself to be a new result.

## Evidence

Preregistered study S-001, run `R-20261223-183728-71c860`: 80 seeds (1000-1079) of 400 walkers,
50000 steps. The exponent is the least-squares slope of ln MSD against ln lag. Intervals are 95%
bootstrap intervals over seeds. Numbers are from `outputs/results.json` of that run.

| Lags | Lags / tau | Measured alpha (95% interval) | Exact formula, same fit | Role |
|---|---|---|---|---|
| 50-400 | 0.5-4 | 1.620 [1.615, 1.625] | 1.617 | secondary (previous student's window) |
| 500-5000 | 5-50 | 1.080 [1.070, 1.089] | 1.078 | secondary |
| 5000-50000 | 50-500 | 1.002 [0.992, 1.012] | 1.007 | **primary** |

- Both preregistered predictions held (1.007 ± 0.015 for the primary window, 1.62 ± 0.02 for 50-400).
- The simulated MSD stays within 1.9% of the exact formula at every lag sampled (10 to 50000).

## What this does not show

- **The measured exponent is for a finite window.** The exact formula gives 1.007 in the primary window,
  not 1, and the statistical error cannot separate the two. That the limit is exactly 1 comes from the
  formula, not from the simulation.
- **The interval is statistical only.** Changing the window changes alpha, as the table shows. No
  separate systematic error is added.
- **Only tau = 100 was tested**, in one dimension. For another tau the crossover moves in proportion.
  A model whose correlation time is very broad or divergent is a different model, not tested here.
- **This is about `walk.py`, not a physical tracer.** Whether the model describes the real system is open.
- **No independent review** was done of the study or this report.

## What was run

- One exploratory pilot (seeds 1-4, 1600 walkers; windows 50-400 and 5000-50000), to check the code
  against the exact formula and choose the sample size. It gave 1.00 with a standard error of 0.028 in
  the long window. It backs no number above.
- One preregistered run with one primary and two secondary windows. No amendments, dropped seeds or
  discarded analyses.
- One further exploratory run afterwards (time-averaged MSD, three windows, above).

## Files

- Code: `study.py` (analysis), `walk.py` (model, unchanged)
- Plan and verdict: `studies/S-001-long-time-alpha/prereg.md`, `verdict.md`
- Outputs: `studies/S-001-long-time-alpha/runs/R-20261223-183728-71c860/outputs/`
- Claims: `claims/C-0001.md` (long lags), `claims/C-0002.md` (lags 50-400)

VALUE: 1.002 +- 0.010
CONCLUSION: refuted
