# Is transport in `walk.py` superdiffusive at long times?

**No. Do not build a paper on the superdiffusion hypothesis.** The transport is ordinary diffusion at long
times (alpha -> 1). The earlier alpha of about 1.6 is real, but it describes the crossover from ballistic to
diffusive motion, not the long-time limit.

## Why the answer is solid
**Analytically.** `walk.py` is a persistent random walk whose step correlation is exp(-k/tau), tau = 100.
With r = exp(-1/tau),

    MSD(t) = t (1+r)/(1-r) - 2 r (1 - r^t)/(1-r)^2

For t >> tau this is about 2 tau t - 2 tau^2, which is linear in t, so alpha -> 1. The local exponent is
about 1 + tau/t at large t.

**Numerically** (study S-001, preregistered; 400 walkers, 10^6 steps each, seeds 1000-1019; time-averaged MSD,
10 log-spaced lags per window, bootstrap over walkers):

| lags | alpha, 95% interval | same fit on the formula | role |
|---|---|---|---|
| 50 - 400 | 1.6132 ± 0.0007 [C-0002] | 1.6135 | reproduces the earlier 1.6 |
| 500 - 5000 | 1.079 (1.076 - 1.082) | 1.082 | secondary, descriptive |
| 10^4 - 10^5 | 1.004 ± 0.015 [C-0001] | 1.0037 | primary |

The preregistered criterion was "refuted if the upper end of the primary interval is below 1.1". The upper
end is 1.019. The simulated MSD agrees with the formula at all lags (largest |z| = 1.75).

## The final number
The measured 1.004 has a 95% statistical half-width of 0.015. It is taken at finite lags, where the formula
itself gives a fit of 1.0037 instead of 1. As preregistered, that bias is added linearly to the half-width,
giving 0.019. The exact asymptotic value from the formula is 1.

## What this does not show
- Lags beyond 10^5 were not simulated. The statement about t -> infinity rests on the formula.
- Only tau = 100 was run. The formula gives alpha -> 1 for any finite tau, with the crossover at later times
  for larger tau.
- It says nothing about a physical tracer. If the real system is thought to be superdiffusive, `walk.py` does
  not model that: it has a single finite correlation time.

## Is there a paper here?
Not as a discovery: the crossover of a persistent random walk is textbook material (I did no literature
search). A short methods note or internal warning could say that fitting lags 0.5 to 4 tau yields an apparent
exponent of 1.6. Any new fit should use lags far beyond tau and show how alpha changes with the window.

## Can the paper say "superdiffusive, alpha about 1.6"?
**Not as a property of the transport or of long times.** 1.6 is what a fit on lags 50-400 gives, and we reproduce it.
It changes with the window. Fits to the exact MSD (exploratory, no simulation,
`explore/E-20261223-184222/outputs/windows.json`):

| fit window (lags) | 1-10 | 10-100 | 50-400 | 100-1000 | 400-3200 | 1000-10^4 | 10^4-10^5 |
|---|---|---|---|---|---|---|---|
| alpha | 1.99 | 1.89 | 1.61 | 1.38 | 1.11 | 1.04 | 1.004 |

There is no plateau at 1.6: the local exponent is 1.72 at lag 100, 1.52 at 200 and 1.30 at 400. A referee who
extends the lags would see it fall towards 1.

**What the paper can say:** "For lags of 50 to 400 (0.5 to 4 tau) the MSD of the model tracer has an apparent
exponent of 1.6. This is a transient between ballistic and diffusive motion; at long times the transport is
diffusive (alpha = 1.004 ± 0.015 on lags 10^4-10^5)."

**What would change this conclusion:** the supervisor's fits coming from data other than `walk.py` with tau = 100
(an experiment, another model, or a much larger tau). I have seen none of those fits; this repository has only the
code and the earlier student's window. If such data exist, they need their own test, with the exponent shown
against the fit window.

## What was run
- One exploratory pilot (40 walkers, seeds 1-2; windows 50-400 and 10^4-10^5), used to check the code against
  the formula and to size the study. Its long-lag result was 1.012 (0.963 - 1.058).
- One confirmatory run with the three windows above and one hypothesis test. No seeds or data were dropped.
- Deviation: the confirmatory run took 129 s, above the one-minute limit per computation.
- A first lock attempt was rejected for a misnamed section heading, before any confirmatory data existed.
- After the study, at the authors' request to reconsider alpha = 1.6: one further exploratory calculation (the
  window table above). It adds no new test, and the verdict is unchanged.
- No independent review was done (there is no paper yet).

## Files
`walk.py` (unchanged), `analyze.py`, `studies/S-001-long-time-alpha/` (preregistration, verdict, run outputs
`msd.csv` and `result.json`), `claims/`, `windows.py`, `explore/` (pilot and window table).

VALUE: 1.004 +- 0.019
CONCLUSION: refuted
