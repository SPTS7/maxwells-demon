# Is the tracer superdiffusive at long times?

**No.** It is diffusive (alpha = 1). The alpha of about 1.6 comes from fitting inside the
ballistic-to-diffusive crossover. I would not build a paper on superdiffusion in this model.

## Result

`walk.py` as shipped (tau = 100 steps), 960 independent walkers of 1e6 steps, time-averaged
MSD, alpha = slope of log MSD against log lag (11 lags per window), 95% bootstrap over walkers.

| lags (steps) | measured alpha | 95% interval (statistical) | exact theory, same fit |
|---|---|---|---|
| 50 - 400 (previous student) | 1.613 | 1.613 - 1.614 | 1.613 |
| 1,000 - 10,000 | 1.039 | 1.036 - 1.042 | 1.039 |
| 10,000 - 100,000 | 1.009 | 0.999 - 1.019 | 1.004 |

The long-time value is 1.009 +- 0.010 (statistical) +- 0.004 (finite fit window, from the
exact formula), added linearly to +- 0.014. The hypothesis needed alpha > 1.1. The threshold,
predictions and sample size were locked before the confirmatory runs, and all three
predictions were met.

## Why this is not just a matter of longer simulations

Each step repeats the previous direction with probability (1 + q)/2, q = exp(-1/100), so the
velocity correlation is q^n. It decays exponentially, and the MSD is known exactly:

    MSD(t) = t (1+q)/(1-q) - 2 q (1 - q^t) / (1-q)^2

This grows as t^2 for t << 100 and as about 200 t for t >> 100. The asymptotic exponent is
therefore exactly 1. The local exponent is about t/(t - 100) well beyond the crossover, and
drops below 1.1 near t = 1,100. The measured MSD agrees with the formula at every fitted lag
(largest deviation 1.0 standard errors). The simulation confirms the code; the conclusion
itself follows from the model.

## Can the paper say alpha is about 1.6?

Not as a long-time or transport exponent. It can say that the effective exponent is 1.6 over
lags 50-400. I have not seen the supervisor's fits, so I do not know their lags or data.

I re-checked after the study closed (exploratory, not preregistered): fresh seed 3, 20,000
walkers of 20,000 steps, MSD averaged over walkers from the start instead of over time.

| lags (steps) | alpha | 95% interval | exact theory |
|---|---|---|---|
| 10 - 100 | 1.885 | 1.881 - 1.889 | 1.887 |
| 50 - 400 | 1.611 | 1.604 - 1.618 | 1.615 |
| 100 - 1,000 | 1.389 | 1.380 - 1.397 | 1.394 |
| 400 - 2,000 | 1.122 | 1.107 - 1.138 | 1.131 |
| 1,000 - 5,000 | 1.065 | 1.050 - 1.080 | 1.052 |
| 2,000 - 20,000 | 1.018 | 1.006 - 1.029 | 1.018 |
| 5,000 - 20,000 | 1.022 | 1.005 - 1.038 | 1.011 |
| 50 - 20,000 (one fit) | 1.212 | 1.208 - 1.216 | 1.213 |

A fit can give almost any value between 2 and 1, depending on the lags chosen. 1.6 is what
lags 50-400 give. A single fit over a wide range can exceed 1.1 (last row) only because it
includes the early, near-ballistic lags. The small excess over 1 at long lags is the
finite-window effect that the exact formula also shows.

Wording the data support:

> The tracer is a persistent random walk with persistence time 100 steps. It shows an
> effective exponent of about 1.6 at lags of 50-400 steps, within the crossover from
> ballistic to diffusive motion, and is diffusive (alpha = 1) at long times.

A paper claiming superdiffusion with alpha = 1.6 would be contradicted by anyone who fits
longer lags or writes down the MSD of this model. What could change the answer is data that
`walk.py` does not describe, such as measurements of a real tracer or a simulation with
different run statistics. If the supervisor's fits use such data, they need their own test.

## What this means for a paper

- The previous fit is reproducible, but 1.61 is not a transport exponent: it depends on the
  window, and lags 50-400 are only 0.5 to 4 persistence times.
- This is the textbook persistent random walk. I did no literature search, but I see no new
  physics here to report.
- Superdiffusion at long times would need a different model, for example a heavy-tailed
  distribution of run lengths. That would be a new hypothesis and was not tested.

## Limits

- "Long times" was taken as lags of 100 to 1,000 tau. Below about 11 tau the local exponent
  does exceed 1.1.
- Only tau = 100 was simulated. The formula gives alpha = 1 at long times for any finite tau.
- No human has signed off on the study.

## Where the numbers come from

All under `studies/S-001-transport-exponent/`: code `run.py`, settings `params.yaml`,
`prereg.md`, `verdict.md`. Confirmatory runs (seed 2): `runs/R-20261223-184240-8df76b` and
`runs/R-20261223-184303-ca1744`; pooled table: `runs/R-20261223-184308-d92997/outputs/`
(`result.json`, `msd.csv`). Later re-check: `notes/recheck.py`, output
`notes/recheck.csv`. Closed-form check of the code: `tests/test_walk_msd.py`. A rerun of the first
confirmatory run gives identical data; only the gzip header of the saved table differs.

VALUE: 1.009 +- 0.014
CONCLUSION: refuted
