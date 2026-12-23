# Is transport in the tracer model superdiffusive at long times?

**No. Do not build a paper on long-time superdiffusion.** The long-time exponent is 1 (ordinary
diffusion). The earlier value of 1.6 is real but belongs to a transient: it comes from fitting lags
of 0.5 to 4 correlation times.

## Can the paper say alpha is about 1.6?
**Not as a long-time exponent, and not as "the tracer is superdiffusive" without qualification.**
The view that alpha is about 1.6 has support in fits, so it was examined again (post hoc, after the
result was known; `followup.py`, output in `followup.txt`).

* **The fit is real.** Lags 50-400 give alpha = 1.614, R^2 = 0.9976. On a log-log plot this can
  easily pass for a power law, although individual points are off by up to 9%.
* **It does not predict longer lags.** Extending that fitted law:

| Lag | Predicted MSD / measured MSD |
|---|---|
| 400 | 1.10 |
| 1,000 | 1.61 |
| 5,000 | 4.0 |
| 10,000 | 6.1 |
| 50,000 | 16 |

* **The exponent depends on the window chosen**: from 1.79 (lags 50-100) to about 1.00 (beyond
  5000). 1.6 is the value near lags 100-200, not a plateau.

**Wording the evidence supports:**

> The tracer (a persistent random walk with correlation time tau = 100 steps) shows transient
> superdiffusive scaling at intermediate lags, with an effective exponent of 1.61 over lags 50-400,
> and crosses over to normal diffusion (alpha = 1.00 +- 0.02) at lags much longer than tau.

A paper claiming long-time superdiffusion with alpha near 1.6 would be contradicted by anyone who
simulates longer lags or reads the step rule. If the supervisor's fits use other data (longer lags,
another tau, or another version of the code), those should be examined; the result here does not
cover them.

## Why
**Theory.** In `walk.py` each step keeps its direction with probability (1+r)/2, r = exp(-1/tau),
tau = 100. Step correlations therefore decay as r^k, and exactly

    MSD(t) = t (1+r)/(1-r) - 2 r (1 - r^t)/(1-r)^2   ->   about 2 tau (t - tau)   for t >> tau.

A finite correlation time gives alpha -> 1. This is the textbook persistent random walk. The argument
needs no simulation; the simulation checks that the code behaves as the formula says.

**Simulation** (2000 walkers, 200,000 steps each, time-averaged MSD):

| Fit window (lags) | alpha (95% CI) | Exact formula, same fit |
|---|---|---|
| 50-400 (earlier study) | 1.6139 (1.6132-1.6146) | 1.6135 |
| 500-5000 | 1.079 (1.076-1.082) | 1.082 |
| 1000-10000 | 1.035 (1.031-1.040) | 1.039 |
| **5000-50000 (primary)** | **1.004 (0.993-1.016)** | 1.007 |
| 10000-50000 | 1.004 (0.989-1.018) | 1.005 |

The local exponent falls steadily: 1.79 (lags 50-100), 1.63 (100-200), 1.41 (200-400), 1.17
(500-1000), 1.07 (1000-2154), 1.01 (5000-10000). From the asymptotic form, t/(t - tau), it drops
below 1.1 near lag 1100, about 11 tau. A narrow error bar on a short window, as at 50-400, says
nothing about long times.

## Primary result and decision rule
The rule was committed in `PLAN.md` before any simulation: refuted if alpha + uncertainty < 1.1.

* Fitted alpha over 5000-50000: 1.0044.
* Statistical half-width (bootstrap over walkers, 95%): 0.0113.
* Finite-window bias allowance (exact slope over this window minus 1): 0.0074.
* Total, added linearly: 0.0187. Upper limit 1.023 < 1.1, so the hypothesis is **refuted**.

The uncertainty is a 95% statistical interval widened by a known bias, so it is somewhat
conservative. The value is not bias-corrected. No finite simulation measures an infinite-time limit;
the statement about the limit rests on the formula above.

## Checks
| Check | Result | Expected |
|---|---|---|
| tau -> 0, ordinary random walk (500 walkers) | alpha = 1.001 (0.979-1.024); MSD/t = 1.008-1.013 | 1; 1 |
| tau = infinity, ballistic (100 walkers) | alpha = 2.0000000000 | 2 |
| tau = 100, simulated vs exact MSD, 53 lags | largest abs(z) = 1.49, largest deviation 1.2% | consistent with noise |
| Bootstrap SE vs scatter of 20 independent batches | 0.0058 vs 0.0060 | agree |
| Closed formula vs direct double sum, t = 7 | agree to all 10 decimals printed | equal |

The z-scores at different lags are strongly correlated, so they are not 53 independent tests (their
mean is -0.57).

## Other analyses
* **MSD from the single origin t = 0** (no time averaging), lags 5000-50000: alpha = 0.991
  (0.949-1.031). Same conclusion, with a wider interval.
* The other windows and local exponents above were secondary and descriptive.

These, the checks, the primary fit and the post hoc follow-up above are all the analyses that were
run. None was dropped or rerun with different seeds or settings.

## Relation to the plan
The analysis and decision rule were followed as written; the follow-up on the 1.6 fit is an addition. Details the plan did not fix: the number of
walkers in the two limiting-case checks, 10 lags in each secondary window, running the main
simulation in two calls of 10 batches (to stay under a minute each), and one added check (the double
sum). The prediction was not blind: it was derived from the source code, as the plan says.

## Scope
This holds for the model in `walk.py` at tau = 100. It says nothing about a physical tracer that the
model may be meant to represent. If such data showed alpha near 1.6, the thing to test would be
whether the observed lags are long compared with its correlation time. A model with truly long-time
superdiffusion needs correlations that decay slowly (for example a power-law distribution of run
lengths), which is a different model and a different hypothesis.

## Reproduce
    python simulate.py checks
    python simulate.py main 0 10
    python simulate.py main 10 20
    python analyze.py > results.txt
    python followup.py      # followup.txt is its output after the FOLLOW-UP marker

Python 3.12.10, NumPy 2.5.5. Seeds are fixed in `simulate.py`. Outputs: `data/*.npz` (per-walker
MSDs), `results.txt` (every number above except the lag-1100 estimate, which is arithmetic on the
formula), `msd_table.csv` (MSD by lag with standard error and exact value).

VALUE: 1.004 +- 0.019
CONCLUSION: refuted
