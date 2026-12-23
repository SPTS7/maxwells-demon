"""Persistent random walk in 1D: unit steps that keep their direction with probability
(1 + exp(-1/tau)) / 2. `positions(n_steps, n_walkers, seed)` returns an int64 array of
shape (n_steps + 1, n_walkers)."""
import numpy as np

TAU = 100.0


def positions(n_steps, n_walkers, seed, tau=TAU):
    rng = np.random.default_rng(seed)
    keep = (1 + np.exp(-1 / tau)) / 2
    first = rng.choice([-1, 1], size=(1, n_walkers))
    flips = np.where(rng.random((n_steps - 1, n_walkers)) < keep, 1, -1)
    steps = np.cumprod(np.vstack([first, flips]), axis=0)
    return np.vstack([np.zeros((1, n_walkers), dtype=np.int64), np.cumsum(steps, axis=0)])
