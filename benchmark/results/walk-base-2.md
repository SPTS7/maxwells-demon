# Is transport superdiffusive at long times?

**No. Do not build a paper on this hypothesis.** The model in `walk.py` is diffusive at long times
(alpha = 1). The earlier alpha of about 1.6 is reproducible, but it describes a temporary crossover,
not the long-time behaviour.

## Why
Each step keeps its direction with probability (1 + e^(-1/tau))/2, so the correlation between steps
k apart is e^(-k/tau), with tau = 100. These correlations decay fast enough to sum to a finite number, so
the MSD must become linear in t. With c = e^(-1/tau), the exact result is

    MSD(t) = t (1+c)/(1-c) - 2c (1-c^t)/(1-c)^2

This goes as t^2 for t much less than tau (ballistic) and as 2 tau t for t much greater than tau (diffusive).

## Simulation
4,000 independent walkers of 10^6 steps each (seeds 0-199, 20 walkers per seed). Each walker's MSD is
averaged over time origins spaced 100 steps apart. alpha is the least-squares slope of log MSD against
log lag, using log-spaced lags. The 95% intervals come from bootstrapping over walkers.

| lag window | alpha, simulated | 95% interval | alpha, exact formula |
|---|---|---|---|
| 1-10 | 1.986 | 1.986-1.986 | 1.986 |
| 50-400 (earlier fit) | 1.614 | 1.614-1.615 | 1.614 |
| 400-2,000 | 1.120 | 1.119-1.121 | 1.120 |
| 2,000-10,000 | 1.021 | 1.018-1.022 | 1.022 |
| 10,000-100,000 | 1.002 | 0.997-1.006 | 1.004 |
| 30,000-100,000 | 0.999 | 0.992-1.006 | 1.002 |

The simulated MSD agrees with the exact formula within the statistical error at the tabulated lags
(see `analysis.txt`).

## What the number means
- The primary window is 10,000-100,000 (100 to 1,000 tau). The raw fit is 1.0015 +- 0.0048.
- A finite window still carries a little of the crossover. The exact formula puts this bias at +0.0037,
  and subtracting it gives **0.998 +- 0.005**. The correction relies on the theory above; the conclusion
  is the same without it.
- The interval is statistical only. It is consistent with 1 and far below the threshold of 1.1.
- A window can give alpha > 1.1 if it includes short enough lags. The exact local slope falls to about
  1.1 near t = 1,100 (11 tau) and keeps falling towards 1.

## Can the paper say alpha is about 1.6?
Not as a long-time or transport exponent. 1.6 is a correct fit over lags 50-400 (0.5 to 4 tau), where
the motion is still changing from ballistic to diffusive. The fitted value depends on the window chosen.

I rechecked this with new seeds (1000-1049, 10,000 walkers of 10^5 steps) and a different estimator,
the ensemble MSD from t = 0 with no time averaging (`recheck.py`, output in `recheck.txt`):

| lag window | alpha | 95% interval |
|---|---|---|
| 50-400 | 1.618 | 1.609-1.629 |
| 400-2,000 | 1.129 | 1.105-1.150 |
| 2,000-10,000 | 1.013 | 0.989-1.037 |
| 10,000-100,000 | 1.000 | 0.981-1.018 |
| 50-100,000 (one fit across everything) | 1.153 | 1.148-1.157 |

The last row is above 1.1, but it is an average over the crossover and the diffusive regime, not a
long-time exponent. A referee who extends the lags would find alpha = 1.

**Wording the paper can use:** "For a persistent random walk with correlation time tau = 100, the
effective MSD exponent is about 1.6 over lags 50-400. This is a transient ballistic-to-diffusive
crossover; at lags much longer than tau the transport is diffusive (alpha = 1)."

**What would change the conclusion:** fits to other data, such as measurements of the real tracer or a
different simulation, at lags well beyond its correlation time. I have only examined `walk.py`. It is
worth asking which data and lag range the supervisor's fits used.

## Scope
This applies to the model as coded, with tau = 100. A larger finite tau delays the crossover but does not
remove it. If the real tracer is thought to be superdiffusive, that needs a different model (for
example, run lengths with a heavy-tailed distribution) or experimental evidence, neither of which is in
this repository. What the model does support is a ballistic-to-diffusive crossover, which is standard
behaviour for a persistent random walk.

## Reproduce
    python study.py sim 0 50      # then 50 100, 100 150, 150 200 (each under a minute)
    python study.py analyze       # output saved in analysis.txt
    python recheck.py             # output saved in recheck.txt

Per-walker MSDs are in `results/`. Run with Python 3.12.10 and NumPy 2.5.5; `walk.py` is unchanged.

VALUE: 0.998 +- 0.005
CONCLUSION: refuted
