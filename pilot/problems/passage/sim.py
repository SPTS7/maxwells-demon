"""A tracer in a disordered one-dimensional medium on the sites 0, 1, 2, ...

Every site x >= 1 gets, once and for all, a probability p(x) of stepping right:
p = 0.7 with probability 0.6, otherwise p = 0.3, independently for each site.
From site 0 the walker always steps to 1. It starts at 0.
"""
import numpy as np


def first_passage(target, seed, max_steps=10**7):
    """Steps needed to first reach `target` in one random medium (None if not reached)."""
    rng = np.random.default_rng(seed)
    p = np.where(rng.random(target) < 0.6, 0.7, 0.3)
    p[0] = 1.0
    x = 0
    for t in range(1, max_steps + 1):
        x += 1 if rng.random() < p[x] else -1
        if x == target:
            return t
    return None
