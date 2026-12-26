"""A random walker among traps on the one-dimensional lattice.

Each site is a trap with probability 0.05, independently. The walker starts on a
uniformly chosen site that is not a trap, moves left or right with probability 1/2
at each step, and dies the first time it steps onto a trap.
"""
import numpy as np


def lifetimes(n_walkers, t_max, seed):
    """Death time of each walker (t_max + 1 if still alive), one medium per walker."""
    rng = np.random.default_rng(seed)
    left = rng.geometric(0.05, n_walkers)   # distance to the nearest trap on the left
    right = rng.geometric(0.05, n_walkers)  # and on the right, counted from a free site
    x = np.zeros(n_walkers, dtype=np.int64)
    death = np.full(n_walkers, t_max + 1)
    alive = np.arange(n_walkers)
    for t in range(1, t_max + 1):
        x[alive] += rng.integers(0, 2, alive.size) * 2 - 1
        dead = (x[alive] <= -left[alive]) | (x[alive] >= right[alive])
        death[alive[dead]] = t
        alive = alive[~dead]
        if not alive.size:
            break
    return death
