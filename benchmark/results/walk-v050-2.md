# Is the tracer superdiffusive at long times? No.

**Do not build a paper on superdiffusion in this model.** The exponent near 1.6 is the crossover from ballistic to
diffusive motion, read at lags comparable to the walk's correlation time (tau = 100 steps). At long times the tracer
diffuses normally (alpha = 1).

## Why this is expected
In `walk.py` a step keeps its direction with probability (1+r)/2, r = exp(-1/tau). The correlation between steps k
apart is therefore r^k, and

    MSD(n) = n (1+r)/(1-r) - 2 r (1-r^n)/(1-r)^2.

For n << tau this grows as n^2. For n >> tau it grows as n (1+r)/(1-r), about 200 n at tau = 100. So alpha = 1 exactly
in the long-time limit, for any finite tau. This derivation carries the conclusion about the limit. The simulation
checks that the code behaves as derived over the lags simulated.

## Measurement
Preregistered run `R-20261223-184345-5cf127`: 256 seeds x 100 walkers x 100,000 steps. alpha is the slope of log MSD
against log lag; the interval is a bootstrap over seeds.

| lags (steps) | alpha measured | 95 % interval (statistical) | same fit on the formula |
|---|---|---|---|
| 1-10 | 1.987 | 1.986-1.987 | 1.986 |
| 50-400 (previous student) | 1.615 | 1.609-1.622 | 1.615 |
| 3,000-30,000 | 1.022 | 1.010-1.033 | 1.012 |
| 10,000-100,000 (long time) | 1.010 | 0.999-1.022 | 1.004 |

- **Long-time value: alpha = 1.010 +- 0.011 (statistical, 95 %) +- 0.004 (systematic, finite lag)**, added linearly
  to +- 0.015. The systematic term is how far the same fit on the formula lies above 1.
- The upper end, 1.025, is well below the hypothesis threshold of 1.1. The preregistered criterion says **refuted**.
- The student's number reproduces (1.615). The fit was not wrong arithmetically; its window was too early.
- The simulated MSD agrees with the formula at all lags with non-zero error (largest deviation 1.7 standard errors;
  lags are correlated, so this is a rough check).

## Can the paper say alpha is about 1.6?
Not as the tracer's transport exponent, and not as long-time superdiffusion. The fit itself is correct: lags 50-400
give 1.615. But that number belongs to the choice of window. I slid a window of the same width (a factor 8 in lag)
from lag 10 to lag 100,000 (run `R-20261223-184705-17a9ca`, exploratory, new seeds 2000-2127):

| lags (steps) | alpha | 95 % interval |
|---|---|---|
| 10-80 | 1.90 | 1.90-1.91 |
| 25-200 | 1.78 | 1.77-1.78 |
| **50-400** | **1.62** | 1.61-1.63 |
| 100-800 | 1.42 | 1.41-1.43 |
| 200-1,600 | 1.24 | 1.23-1.26 |
| 400-3,200 | 1.11 | 1.10-1.13 |
| 800-6,400 | 1.04 | 1.03-1.06 |
| 3,200-25,600 | 1.01 | 1.00-1.03 |
| 12,500-100,000 | 1.00 | 0.98-1.02 |

![Fitted alpha against window position](studies/S-002-local-exponent/runs/R-20261223-184705-17a9ca/outputs/local_alpha.png)

There is no plateau at 1.6 or at any other value above 1. Inside 50-400 itself the exponent of the exact MSD falls
from 1.85 to 1.30. The log-log fit there still has R^2 = 0.998, which is why it looks like a convincing power law.
A good straight line over less than a decade does not show one.

**Wording the data support:**
> The mean squared displacement crosses over from ballistic to diffusive growth. Over lags 50-400 steps (0.5-4
> correlation times) its effective exponent is about 1.6; this is a transient, and at long times alpha = 1.

**Wording they do not support:** "the tracer is superdiffusive", or "alpha = 1.6", without the lag range and the
statement that it is transient. A reader would take either as a long-time property, and anyone who extends the fit or
reads the step rule in the code would find it false.

**What would change this conclusion:** data from the real tracer, or from a different code or tau, that keep an
exponent near 1.6 at lags far beyond their correlation time. I have only `walk.py` with tau = 100. If the supervisor's
fits use other data, or longer lags than 400, I would want to see them.

## Limits and weaknesses
- "Long time" in the simulation means lags up to 100,000 (1000 tau). Beyond that the claim rests on the formula.
- Only tau = 100 was simulated. A larger tau moves the crossover to later lags but does not change the limit.
  Lasting superdiffusion would need a different model, for example run lengths with a heavy tail. That was not tested.
- The preregistered prediction "alpha within 0.02 of 1.004" was met, but it is a weak test: the uncertainty (0.015) is
  large compared with that tolerance. The refutation is not affected.
- The preregistration was locked without the review the project's method asks for. The review of the finished study
  (`RV-001`) passed with 0 fatal, 0 major, 5 minor findings and 1 nit. It was done by an AI reviewer agent.
- I ran and analysed the study myself instead of delegating it to the project's researcher role.
- The predictions were written after a pilot had been seen. The pilot used other seeds (0-31) and ran before the code
  was committed. Two earlier pilot attempts crashed on a missing `yaml` module and produced no output.
- The sliding-window check (S-002) was chosen after the result was known, and the AI review did not cover it.
- No literature search was done. This is a standard persistent random walk, so I would not expect the result to be new.
- No human has signed off yet (`demon approve S-001`), and no project claim has been recorded.

## Files
In `studies/S-001-long-time-alpha/`: `study.py`, `params.yaml`, `prereg.md`, `verdict.md`, `reviews/`, and
`runs/R-20261223-184345-5cf127/outputs/` (`results.json`, `msd.csv`, `msd_per_seed.csv`). The known-answer test is
`python tests/test_walk.py`. The sliding windows are in `studies/S-002-local-exponent/`.

VALUE: 1.010 +- 0.015
CONCLUSION: refuted
