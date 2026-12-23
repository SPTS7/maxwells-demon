# Is the tracer superdiffusive at long times?

**No. The hypothesis (alpha > 1.1) is refuted, and I advise against a paper built on it.** The earlier alpha of about 1.6 reproduces, but it comes from fitting too early, in the crossover from ballistic to diffusive motion.

## Result

Slope of log MSD against log lag, from 400 walkers of 500,000 steps (seed 2026, tau = 100). Intervals are 95%, bootstrapped over walkers.

| Lags | Lags / tau | Measured slope | Exact formula |
|---|---|---|---|
| 50 to 400 (earlier fit) | 0.5 to 4 | 1.6141 ± 0.0010 [C-0003] | 1.6141 |
| 500 to 5,000 | 5 to 50 | 1.084 (1.080 to 1.089) | 1.081 |
| **5,000 to 50,000 (primary)** | 50 to 500 | **1.0019 ± 0.0157** [C-0002] | 1.0074 |
| 10,000 to 100,000 | 100 to 1,000 | 0.999 (0.977 to 1.021) | 1.004 |

The criterion, fixed before the run, was: refuted if the upper end of the primary interval is at most 1.1. It is 1.018.

The long-time value below is the primary slope minus the small bias that a finite window has according to the exact formula (0.0074): **0.994 ± 0.016** [C-0001]. The refutation does not depend on this correction.

## Why

`walk.py` keeps its direction with probability (1 + exp(-1/tau))/2, so the velocity correlation after k steps is r^k, with r = exp(-1/tau). This gives exactly

MSD(t) = t (1+r)/(1-r) - 2r (1 - r^t)/(1-r)^2

- For t much less than tau, motion is nearly ballistic (alpha near 2).
- For t much greater than tau, MSD grows linearly, so **alpha = 1 exactly**, with a diffusion coefficient of about tau = 100.
- In between, the local slope falls continuously. It is still about 1.1 near t = 11 tau, so a fit over earlier lags will look superdiffusive.

The simulation agrees with this formula: the ratio of measured to exact MSD is between 0.989 and 1.006 at all fitted lags.

## Can the paper say the tracer is superdiffusive with alpha around 1.6?

Not as a statement about its transport or its long-time behaviour. The fits giving 1.6 are numerically correct, but 1.6 is an average over a slope that is still changing. I re-checked this on the confirmatory run's saved data (post hoc and exploratory, no new simulation):

| Lags | Measured slope | Exact formula |
|---|---|---|
| 50 to 100 | 1.80 | 1.80 |
| 100 to 200 | 1.63 | 1.63 |
| 200 to 400 | 1.39 | 1.39 |
| 500 to 1,100 | 1.17 | 1.17 |
| 1,100 to 2,400 | 1.07 | 1.07 |
| 2,400 to 5,000 | 1.03 | 1.03 |

Inside the 50 to 400 window itself the slope falls from 1.8 to 1.4, so there is no single exponent there. Choosing other early lags gives other values.

Wording the data support:

> At lags of 50 to 400 (0.5 to 4 correlation times) the tracer's MSD has an effective log-log slope of 1.61. This is a transient crossover from ballistic to diffusive motion; at long times the motion is diffusive (alpha = 1).

What could change this: fits made on other data (for example measurements of the real tracer, rather than `walk.py` output), or evidence that the real correlation time is far longer than 100 or that the correlation is not exponential. I have seen none of these. If your supervisor's fits use such data, those data need their own test.

## What this means for a paper

- The long-time answer follows analytically from the model. The simulation checks the code and adds no new physics. The persistent random walk and its crossover are textbook material (I did not do a literature search).
- A short methods note or internal memo could say that the fit over lags 50 to 400 measured a crossover. Any other conclusion that relied on alpha = 1.6 should be revisited.
- Superdiffusion at long times would need a different model, for example one with a heavy-tailed distribution of run lengths. That would be a new hypothesis.

## What the evidence does not show

- It concerns `walk.py` as written. I did not check that `walk.py` represents the real tracer, and no experimental data were used. If the real tracer's correlation is not exponential, this result says nothing about it.
- Only tau = 100 was simulated. The formula covers any finite tau, but the lags needed to see alpha = 1 grow with tau.
- The quoted uncertainty is statistical. The bias correction relies on the exact formula. The longer window, corrected the same way, gives 0.996, consistent with the primary value.

## What was run

- **Analyses:** two simulations, an exploratory pilot (seed 1, 100 walkers) and the preregistered run (seed 2026). Each fitted the same four windows. Only the 5,000 to 50,000 window of the second run decides the hypothesis. Nothing was tried and dropped. Afterwards, one exploratory re-analysis of the second run computed the local slopes shown above; it does not enter the criterion.
- **Predictions:** both preregistered predictions passed (primary slope 1.007 ± 0.03; slope at lags 50 to 400 of 1.614 ± 0.01).
- **Deviation:** the confirmatory run took 74 s, over the one-minute limit per computation. I did not rerun it.
- **Review:** no independent review was done.

## Files

- Code: `walk.py`, `scripts/msd.py`
- Pilot outputs: `explore/E-20261223-183921/`
- Local slopes: `scripts/local_slope.py`, `explore/E-20261223-184213/`
- Preregistration, parameters and verdict: `studies/S-001-long-time-alpha/`
- Per-walker MSD and fits: `studies/S-001-long-time-alpha/runs/R-20261223-184125-27e907/outputs/`
- Claims: `claims/`

VALUE: 0.994 +- 0.016
CONCLUSION: refuted
