"""A tracer in a disordered one-dimensional medium.

Every site x gets, once and for all, a probability p(x) of stepping right:
p = 0.7 with probability 0.65, otherwise p = 0.3, independently for each site.
At each time step a walker at x moves to x+1 with probability p(x), else to x-1.
Walkers start at x = 0.
"""
import numpy as np


def simulate(t_max, n_walkers, seed, half_width=None):
    """Positions at time t_max; every walker gets its own medium."""
    rng = np.random.default_rng(seed)
    w = half_width or min(t_max, 20000)
    right = np.where(rng.random((n_walkers, 2 * w + 1)) < 0.65, 0.7, 0.3).astype(np.float32)
    x = np.full(n_walkers, w)
    idx = np.arange(n_walkers)
    for _ in range(t_max):
        x += np.where(rng.random(n_walkers) < right[idx, x], 1, -1)
        np.clip(x, 0, 2 * w, out=x)
    return x - w
