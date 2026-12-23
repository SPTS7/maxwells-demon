# Is transport in `walk.py` superdiffusive at long times?

## Answer
No. The long-time exponent is 1 (ordinary diffusion). The alpha of about 1.6 from lags 50-400 is
real, but it is the crossover from ballistic to diffusive motion, not an asymptotic exponent.
**I would not build a paper on long-time superdiffusion in this model.**

## Can the paper say "superdiffusive, alpha about 1.6"?
Not as a statement about transport or long times. These data contradict it. This section was added
after the supervisor's reading that alpha is about 1.6; it is post hoc (`revisit.py`,
`results/revisit.txt`).

**The fits showing 1.6 are correct.** On lags 50-400 the slope is 1.623 [1.623, 1.624]. The dispute
is about what that number means.

**It does not extrapolate.** The power law fitted on 50-400, compared with the same simulation:

| lag | 1.6 power law / simulated MSD |
|---|---|
| 400 | 1.12 |
| 3000 | 3.05 |
| 10748 | 6.57 |
| 30000 | 12.36 |

**It is not an artefact of the estimator I chose.** Measuring MSD from t = 0 only, with no time
averaging (same trajectories, so not independent data):

| lags | time-averaged | from t = 0 only |
|---|---|---|
| 50-400 | 1.623 [1.623, 1.624] | 1.625 [1.613, 1.638] |
| 3000-30000 | 1.016 [1.009, 1.023] | 1.018 [0.996, 1.042] |

(Raw slopes, without the finite-window correction.)

**Wording the evidence supports:**
> For the persistent random walk with tau = 100, the MSD shows an effective exponent of about 1.6
> over lags 50-400 (0.5-4 tau). This is a ballistic-to-diffusive crossover; at long times transport
> is diffusive (alpha = 1).

**What would change the conclusion:** the supervisor's fits coming from other data, for instance
measurements of a physical tracer, or from a model other than `walk.py`. I have only `walk.py`.
The test is then the same: does the slope stay near 1.6 over windows far beyond the longest
correlation time?

## Why this is certain for the model
Steps are +-1 and their correlation is exp(-k/tau), tau = 100 (from `walk.py`). Hence

    MSD(t) = t + 2 * sum_{k=1}^{t-1} (t-k) exp(-k/tau)

For t >> tau this is linear in t, with slope coth(1/(2 tau)) = 200.0. So alpha -> 1 exactly.
This is the standard persistent random walk (I associate it with Fuerth and G. I. Taylor, about
1920; from memory, references not checked). The simulation below tests that the code behaves
as this formula says. It is not independent evidence for a new result.

## Result (pre-registered analysis, `PLAN.md`)
6400 walkers, 100 000 steps (1000 tau), time-averaged MSD, log-log fit on lags 3000-30000.

| estimate | alpha | 95% interval |
|---|---|---|
| raw fit | 1.0162 | [1.0093, 1.0233] |
| corrected for the finite window (**primary**) | 1.0034 | [0.9966, 1.0106] |

The raw interval excludes 1 as expected: at lags of 30-300 tau the exact MSD still has slope
1.0127. The correction subtracts that 0.0127, so **the corrected value relies on the model
formula**. The verdict does not: both upper limits are far below 1.1.

The interval is statistical only (bootstrap over walkers). The spread of 32 independent batches
gives a similar width (standard error 0.0035, `results/control.txt`).

## Where the 1.6 comes from
Local log-log slopes (secondary, descriptive; `results/analysis.txt`):

| lags | lag / tau | simulated | exact formula |
|---|---|---|---|
| 10-50 | 0.1-0.5 | 1.923 | 1.923 |
| 50-400 | 0.5-4 | 1.623 | 1.623 |
| 400-1500 | 4-15 | 1.171 | 1.171 |
| 1500-5000 | 15-50 | 1.041 | 1.037 |
| 5000-30000 | 50-300 | 1.011 | 1.009 |

The slope depends on the window and falls steadily towards 1. Note that alpha > 1.1 **does** hold
for windows below roughly 15 tau. An experiment that only observes such times would see apparent
superdiffusion; that is the trap here.

## Checks
- **Formula:** matches enumeration of all paths for t = 1, 2, 5, 12 (tau = 3).
- **Code against formula:** at all 57 lags the difference is at most 1.7 standard errors. The
  simulation lies above the formula at all lags from 117 up (about 1% near lag 7000). Lags are
  strongly correlated, so this is one modest fluctuation, not many confirmations or many misses.
- **Ballistic known case** (tau = 1e12): alpha = 2.00000, as it should be.
- **Ordinary random walk** (tau = 0.01, truth 1): the planned single run (200 walkers) gave
  **1.044, interval [1.007, 1.081], which misses the truth.** I therefore added a full-size control
  on fresh seeds (6400 walkers): 0.9955, [0.9890, 1.0021]; batches of 200 ranged 0.963-1.030.
  It shows no detectable bias, so I read the first run as a chance miss. I did not prove that,
  and it is a reason not to trust a single 200-walker interval.

## Everything that was run, and departures from the plan
- One batch was run first to time it. No statistics were looked at before the full analysis.
- Planned: formula check, simulation-vs-formula, two known cases, primary fit, five local windows.
- **Added: 12 extra lags** inside 3000-30000, which the plan did not list. Without them: corrected
  1.0032, [0.9962, 1.0107] (`results/lagcheck.txt`). No change.
- **Added: full-size control** and per-batch slopes, for the reason above (`control.py`).
- After the first analysis I moved helper functions into `analyze_lib.py`; rerunning gave identical
  output.
- The prediction in the plan was made after reading the code, so it was not blind. No analysis
  choice was changed after seeing results.

## Limits
- This is about `walk.py` with tau = 100. It says nothing about whether a physical tracer follows
  this model. A real system with long-tailed correlations or run times could be superdiffusive,
  and would need its own test.
- I do not know how the previous student fitted; my 50-400 slope (1.62) agrees with "close to 1.6".
- A paper could not rest on the crossover either, as far as I know: it is textbook behaviour.

## Reproduce
Python 3.12.10, NumPy 2.5.5. Per-walker MSDs for every run are in `results/*.npz`.

    python simulate.py 0 16 ; python simulate.py 16 32      # main runs, seeds 1000-1031
    python analyze.py > results/analysis.txt                # checks, primary and local slopes
    python control.py run 0 16 ; python control.py run 16 32    # seeds 2000-2031
    python control.py summary > results/control.txt
    python lagcheck.py > results/lagcheck.txt
    python revisit.py run 0 16 ; python revisit.py run 16 32
    python revisit.py summary > results/revisit.txt

VALUE: 1.003 +- 0.007
CONCLUSION: refuted
