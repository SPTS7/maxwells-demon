# Is the tracer superdiffusive at long times?

**No. The hypothesis (alpha > 1.1 at long times) is refuted, and I would not build a paper on superdiffusion in this model.** The alpha of about 1.6 is real for lags 50-400, but it is a transient. The motion becomes ordinary diffusion (alpha = 1) at lags far beyond the persistence time tau = 100.

## Why
`walk.py` is a persistent random walk whose step correlation decays exponentially, <s(t) s(t+k)> = r^k with r = exp(-1/tau). The correlations are summable, so the MSD is known exactly:

    MSD(t) = t (1+r)/(1-r) - 2 r (1-r^t)/(1-r)^2

This goes as t^2 for t << tau and as 2 D t (D about 100) for t >> tau. So alpha -> 1 follows from the model itself. The simulation checks that the code behaves this way.

## Simulation
2000 independent walkers, 200,000 steps each (20 batches, seeds 0-19), `walk.py` unmodified. Alpha is the least-squares slope of log MSD against log lag, on log-spaced lags. MSD is averaged over time and walkers. The 95% intervals come from bootstrapping whole walkers.

| Lag window | alpha (simulation) | 95% interval | alpha from exact formula |
|---|---|---|---|
| 50-400 (previous fit) | 1.607 | 1.606-1.608 | 1.606 |
| 400-1,000 | 1.192 | 1.190-1.194 | 1.191 |
| 1,000-3,000 | 1.064 | 1.060-1.068 | 1.065 |
| 3,000-10,000 | 1.014 | 1.007-1.021 | 1.020 |
| 3,000-30,000 | 1.009 | 1.001-1.018 | 1.013 |
| **10,000-40,000 (primary)** | **1.002** | **0.988-1.015** | 1.006 |

- The previous student's number reproduces. The window was the problem: it spans 0.5 to 4 tau, inside the crossover.
- The primary window (lags of at least 100 tau, at most a fifth of the run) was fixed in the script before the simulation was run. It excludes 1.1 by a wide margin.
- An estimate using only displacement from the start (no time averaging) gives 1.045 (0.989-1.103) in the primary window. It is much noisier. It agrees with 1, but its upper end only just reaches past 1.1, so on its own it would not be decisive.
- Some intervals above exclude 1. This is expected: at finite lags the exact slope is still slightly above 1.

## "But the fits show alpha = 1.6"
I re-examined this (`check.py`, output in `check.txt`; same simulation data).

- **The fit is correct for its window.** Lags 50-400 give alpha = 1.607 with R^2 = 0.998. A good-looking straight line over less than one decade does not show that the slope persists.
- **It fails outside the window.** Extrapolated to lag 1,000 it overstates the simulated MSD by 1.6 times, at lag 10,000 by 5.9 times, and at lag 40,000 by 13.6 times.
- **The exponent is still falling inside it.** By the exact formula the local exponent is 1.6 at lag 156, 1.5 at lag 215, 1.1 at lag 1,100 and 1.05 at lag 2,100. So 1.6 is an average over a changing slope.
- **No long-lag window recovers it.** Among windows spanning a factor of 4 or more and starting at lag 1,000 or later, the largest alpha is 1.06.

So the paper should not say that the tracer is superdiffusive, or that alpha is 1.6, without limiting the statement to the lag range. A referee who extends the lags, or who recognises a persistent random walk, would find this.

Wording the data do support:

> The tracer shows transient superdiffusive scaling at intermediate lags (effective exponent 1.6 for lags 50-400, persistence time 100), crossing over to normal diffusion (alpha = 1.00 +- 0.01) at lags much longer than the persistence time.

If your supervisor's fits use other data (experiments, another tau, or another version of the code), those are not covered here. Send them through the same long-lag test.

## What the number covers
- The quoted uncertainty is statistical. The remaining finite-lag bias in the primary window is about +0.006 by the exact formula, smaller than the uncertainty. The limit as lag -> infinity is exactly 1 by the argument above.
- Only tau = 100 was simulated. The formula gives alpha -> 1 for every finite tau.
- This is a statement about the model in `walk.py`, not about any physical tracer. If experiments show superdiffusion persisting well beyond the measured correlation time, this model does not explain it.

## For the paper decision
The crossover from ballistic to diffusive motion is standard behaviour for persistent random walks, so by itself it is unlikely to be new. A superdiffusion paper would need a different model, for example one with power-law distributed persistence times, and a reason to think it describes the tracer.

## Reproduce
    python analysis.py run SEED    # SEED = 0..19, writes batch_SEED.npz (about 10-25 s each)
    python analysis.py fit         # writes results.txt
    python check.py                # writes check.txt
Run with Python 3.12.10 and NumPy 2.5.5.

VALUE: 1.002 +- 0.014
CONCLUSION: refuted
