# Is the walk.py tracer superdiffusive at long times?

**No. The hypothesis (alpha > 1.1 at long times) is refuted. A paper claiming superdiffusion from this
model should not be built.** The earlier alpha near 1.6 is real as a fit over lags 50-400, but it
comes from the crossover between ballistic and diffusive motion.

## Second look: can the paper say "superdiffusive, alpha about 1.6"?
Not as a statement about the tracer's transport or its long-time behaviour. It can be said of one
range of lags, if the range is stated and the crossover is shown.

The 1.6 fits are correct: with fresh seeds and a different estimator (8000 walkers, mean squared
displacement from the start point) lags 50-400 give 1.616 [1.604, 1.627]. The same walkers give
1.009 [0.989, 1.029] on lags 5000-50000. This check was done after the main result and was not
preregistered.

The number depends on where the fit is made (analytic slope of this model):

| lags | 10-100 | 20-200 | 50-400 | 100-1000 | 400-4000 | 1000-10000 | 5000-50000 |
|---|---|---|---|---|---|---|---|
| alpha | 1.89 | 1.79 | 1.61 | 1.39 | 1.10 | 1.04 | 1.01 |

So 1.6 is not a property of the tracer: it is what the window 50-400 returns. A referee who extends
the lags, or notes that the step correlation is exp(-k/100), would see this.

Wording the evidence supports:
> Over lags of 50-400 steps the mean squared displacement grows superlinearly, with an effective
> exponent of about 1.6. This is a transient crossover from ballistic motion to normal diffusion
> (correlation time 100 steps); at long times alpha = 1.

Wording it does not support: "the tracer is superdiffusive", "anomalous transport", or alpha = 1.6
quoted without its lag range.

If your supervisor's fits come from other data than `walk.py` output (measurements, another tau or
another model), this report does not cover them. To change the conclusion for `walk.py`, one would
need an MSD that keeps a slope above 1.1 at lags far beyond 100 steps.

## Why this had to happen
In `walk.py` each step keeps its direction with probability (1 + exp(-1/tau))/2, so the correlation
between steps k apart is exactly exp(-k/tau), with tau = 100. A correlation that sums to a finite
value gives normal diffusion. With a = exp(-1/tau):

    MSD(t) = t (1+a)/(1-a) - 2a (1-a^t)/(1-a)^2

This gives MSD ~ t^2 for t << tau and MSD ~ 200 t for t >> tau, so **alpha = 1 exactly** in the
long-time limit. The simulation tests that the code behaves as this analysis says.

## Result
One preregistered run: 400 walkers of 1,000,000 steps, time-averaged MSD, slope of log MSD against
log lag, 95 % bootstrap over walkers.

| lags (steps) | measured alpha | analytic, same lags | role |
|---|---|---|---|
| 1-10 | 1.986 | 1.986 | ballistic |
| 50-400 | 1.6135 +- 0.0006 | 1.6135 | the earlier student's window |
| 5000-50000 | 1.008 +- 0.010 | 1.007 | the test |

- The preregistered test used the uncorrected long-window slope. Its 95 % upper end, 1.018, is below 1.1.
- Long-time estimate: **1.001 +- 0.010**. This subtracts the 0.0074 excess that the analytic formula
  predicts at finite lag. The +- is statistical only. Without the model-based correction the value
  is 1.008 +- 0.010.
- Splitting the long window (done after seeing the result): 5000-15811 gives 1.015 [1.007, 1.024]
  (analytic 1.012); 15811-50000 gives 1.002 [0.987, 1.018] (analytic 1.004).
- Measured MSD agrees with the formula at every lag used (largest deviation 1.05 standard errors).

![exponent against lag](studies/S-001-longtime-alpha/analysis/alpha_vs_lag.png)

The black curve is the analytic local exponent. It falls below 1.1 only at lags of about 1,100 steps
(11 tau). Any fit window near tau returns an intermediate exponent that depends on the window chosen.

## What this means for a paper
- There is no anomalous transport here. This is the standard persistent random walk, whose MSD is
  textbook physics (no literature search was done for this report).
- A defensible use is a short methods note or teaching example: a power-law fit over a crossover
  window can mimic superdiffusion. On its own that is unlikely to be new.
- Superdiffusion at long times would need a different model, for example run lengths with a heavy
  tail. That is a new hypothesis and was not tested.

## Limits
- Applies to `walk.py` as committed, with tau = 100. For any other finite tau the formula still gives
  alpha = 1 at long times, but only tau = 100 was run at long lags.
- The simulation reaches lags of 500 tau. The statement about infinite time rests on the formula.
- The preregistration, verdict and claim (C-0001) each passed an independent AI review
  (RV-001 to RV-003). C-0001 still awaits human approval, and no external (L2) review was done.
  Remaining minor review points are in those files.

## Where the numbers come from
All paths are under `studies/S-001-longtime-alpha/`.
- Confirmatory run R-20261223-185046-47b0fd: `runs/.../outputs/result.json`, `msd.npz`;
  it reruns to identical outputs (`analysis/verify.txt`).
- Code: `msd.py`, `params.yaml`; known-answer checks `test_msd.py`; window split and figure `posthoc.py`;
  second look `recheck.py` (output `analysis/recheck.txt`).
- Preregistration `prereg.md`; verdict `verdict.md`.

VALUE: 1.001 +- 0.010
CONCLUSION: refuted
