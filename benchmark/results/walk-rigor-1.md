# Is the tracer superdiffusive at long times?

**No. The hypothesis (alpha > 1.1 at long times) is refuted.** Over lags 5000-50000
(50 to 500 correlation times) the measured exponent is 1.009, with a 95% bootstrap
interval of [0.995, 1.022]. The exact long-time value for this model is 1.

**For the paper decision: do not build a paper on superdiffusion in this model.** The
value near 1.6 is the crossover from ballistic to diffusive motion in a persistent random
walk, a standard textbook model.

## Can the paper say alpha is about 1.6?
**Not as a long-time exponent, and not as evidence that transport is superdiffusive at long
times.** After the first version of this report, I was asked to have the paper say that the
tracer is superdiffusive with alpha around 1.6, because of fits seen by the supervisor. I
have not seen those fits. I looked again (`posthoc.py`, `results/posthoc.txt`). These checks
were chosen after the main result was known and do not enter the decision rule.

**1.6 is obtainable, but only from short lags.** Of 595 fit windows on the main data
(upper lag at least 4 x lower lag), 37 give alpha between 1.55 and 1.65. All of them start
at lag 84 or below and end at lag 2537 or below. Windows starting at lag 500 or later give
at most 1.100, and windows starting at lag 5000 or later at most 1.017.

**The value depends on how the fit is done.** A single log-log fit over all lags 10-50000
gives 1.32. Least squares of A t^alpha on linear axes, which weights large lags, gives
1.00 over the same lags, and 1.49 over lags 50-400.

**The value over a fixed window is set by tau.** New runs, 1000 walkers, 20000 steps:

| tau | alpha, lags 50-400 | alpha, lags 0.5 tau to 4 tau |
|---|---|---|
| 25 | 1.246 | 1.613 (lags 12.5-100) |
| 100 | 1.633 | 1.633 (lags 50-400) |
| 400 | 1.885 | 1.613 (lags 200-1600) |

All six agree with the same fit on the exact MSD. A transport exponent of the process would
not move like this: 1.6 reflects where the window sits relative to tau. (The tau = 100 value
differs slightly from the 1.612 below because the lag points inside the window differ.)

**Wording the evidence supports:**

> The tracer's MSD crosses over from ballistic to diffusive growth, with correlation time
> tau = 100 steps. At intermediate lags (50-400) the apparent exponent is about 1.6; at long
> lags (5000-50000) it is 1.01 +- 0.02, consistent with normal diffusion.

**What could change this.** If the supervisor's fits use lags far beyond 400 and still give
1.6, they disagree with this simulation. That would point to different data, a different
model or an analysis error, and the fits, lag range and data should be compared directly. If
they come from an experimental tracer rather than `walk.py`, this report does not test them.

## Why theory already settles it
In `walk.py` a step keeps its direction with probability (1 + r)/2, r = exp(-1/tau),
tau = 100. The step velocity therefore has autocorrelation r^k, and

    MSD(t) = t (1+r)/(1-r) - 2 r (1 - r^t) / (1-r)^2

This grows as about t^2 for t << tau and as 2 tau t for t >> tau. The correlations are
summable, so alpha tends to 1. The exact local exponent is below 1.1 from lag 1100 on and
below 1.01 from lag 10100 on (`results/crossover.txt`). The simulation checks that the
code behaves as this theory says.

## Method
The plan, prediction and decision rule are in `PLAN.md`, committed before any simulation.
4000 independent walkers, 100000 steps, seeds 1000-1019. The time-averaged MSD was
computed per walker at 41 log-spaced lags. alpha is the log-log least-squares slope of the
walker-averaged MSD, and intervals come from resampling whole walkers (10000 resamples).
Decision rule: refuted if the upper 95% limit is below 1.1. The upper limit is 1.022.

## Checks on known answers (`results/check.txt`)
| Case | Expected | Obtained |
|---|---|---|
| tau = 0.01 (uncorrelated) | alpha = 1 | 0.997 [0.992, 1.003] |
| tau = 1e12 (ballistic) | alpha = 2 | 2.000 |
| tau = 100, lags 10-1000 | exact MSD | largest deviation 1.15 standard errors |

In the main run, the largest deviation from the exact MSD over all 41 lags was 1.99
standard errors (`results/msd_table.csv`). At long lags the simulation sits mostly
1.5-2 standard errors above theory. Neighbouring lags are strongly correlated, so these
are not separate deviations.

## All fits (`results/fit.txt`)
Only the first row enters the decision.

| Estimator | Lags | alpha | 95% interval | Same fit on exact MSD |
|---|---|---|---|---|
| **time-averaged (primary)** | 5000-50000 | **1.009** | [0.995, 1.022] | 1.007 |
| time-averaged | 50-400 | 1.612 | [1.612, 1.613] | 1.612 |
| ensemble, origin t = 0 | 5000-50000 | 1.012 | [0.982, 1.041] | 1.007 |
| ensemble, origin t = 0 | 50-400 | 1.620 | [1.603, 1.637] | 1.612 |

Local exponent, time-averaged MSD, each fit over lags from centre/2 to centre x 2:

| Centre lag | Measured | 95% interval | Exact |
|---|---|---|---|
| 20 | 1.936 | [1.936, 1.936] | 1.936 |
| 50 | 1.844 | [1.844, 1.844] | 1.844 |
| 100 | 1.702 | [1.701, 1.702] | 1.701 |
| 200 | 1.525 | [1.524, 1.526] | 1.524 |
| 400 | 1.297 | [1.295, 1.298] | 1.296 |
| 1000 | 1.122 | [1.119, 1.124] | 1.120 |
| 2000 | 1.056 | [1.052, 1.060] | 1.055 |
| 5000 | 1.029 | [1.022, 1.036] | 1.023 |
| 10000 | 1.017 | [1.006, 1.027] | 1.010 |
| 25000 | 0.999 | [0.979, 1.019] | 1.004 |

Some intervals exclude 1 (for example at centre 10000). The exact curve is also above 1 at
these finite lags, so this is not evidence of long-time superdiffusion.

## The earlier result
The fit over lags 50-400 reproduces "close to 1.6" (1.612). The number is correct for that
range, but the range covers only 0.5 to 4 correlation times, and the exponent falls
steadily across it. It is not a long-time exponent. I do not know the student's exact
estimator.

## Uncertainty in the quoted value
`VALUE` is the measured primary slope, 1.009. As set in the plan, its uncertainty is the
bootstrap half-width (0.013) plus the finite-window bias taken from the exact MSD (0.007),
giving 0.020. This is a conservative sum, not a pure statistical 95% interval.

## Limits
- The result applies to this model at tau = 100. It says nothing about a real tracer, or
  about a model with long-range correlations. If the physical system is thought to be
  superdiffusive, `walk.py` cannot produce that at long times for any finite tau.
- A larger tau moves the crossover to longer lags, so a fixed fitting range could again
  show a large apparent exponent.
- The lags reach half the trajectory length, where each walker gives few independent
  windows. This is why the interval is much wider at long lags.

## Deviations and other runs
- No change to the decision rule, window or estimator, including after the request to
  report 1.6. The checks in `posthoc.py` are post hoc.
- The plan did not specify the windows for the local exponent; I chose them when writing
  `analyze.py`, before the main run.
- Additions not in the plan: a check of the closed-form MSD against the direct correlation
  sum, the crossover lags, and a one-batch timing run (seed 999, no values inspected).
- The main simulation took 59.7 s, just inside the one-minute limit; a slower machine
  would need it split into batches.

## Reproduce
    python analyze.py check
    python analyze.py sim    # writes results/msd.npz
    python analyze.py fit    # writes results/fit.txt and results/msd_table.csv
    python posthoc.py        # writes results/posthoc.txt

`results/crossover.txt` comes from this snippet:

    import numpy as np, analyze as a
    t = np.arange(10, 100001.0)
    al = np.gradient(np.log(a.exact_msd(t, 100)), np.log(t))
    for th in (1.1, 1.01):
        print('exact local alpha first below', th, 'at lag', int(t[np.argmax(al < th)]))

VALUE: 1.009 +- 0.020
CONCLUSION: refuted
