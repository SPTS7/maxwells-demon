"""Cluster bootstrap: resample whole units (runs, seeds, samples) with replacement.

bootstrap_ci(values, units) -> (estimate, lo, hi), a percentile interval.
units[i] names the independent unit value i belongs to; every value of a drawn unit
is kept together, so correlated values inside a unit do not shrink the interval.

Command line: a JSON object on stdin, a JSON result on stdout.
  {"values": [...], "units": [...], "stat": "mean", "n_boot": 2000, "level": 0.95, "seed": 0}
"stat" is one of mean, median, std. Prints {"estimate", "lo", "hi", "level", "n_units", ...},
or {"error": "..."} with exit status 1. Needs numpy.
"""
import json
import sys

import numpy as np


def bootstrap_ci(values, units, stat=np.mean, n_boot: int = 2000, level: float = 0.95,
                 seed: int = 0) -> tuple[float, float, float]:
    values = np.asarray(values, dtype=float)
    units = np.asarray(units)
    if values.ndim != 1 or units.shape != values.shape:
        raise ValueError(f"values and units must be 1-d of equal length, got {values.shape} and {units.shape}")
    if not 0 < level < 1:
        raise ValueError(f"level must be in (0, 1), got {level}")
    if n_boot < 1:
        raise ValueError(f"n_boot must be >= 1, got {n_boot}")
    if values.size == 0:
        raise ValueError("no values")
    if not np.all(np.isfinite(values)):
        raise ValueError("values contain NaN or infinity")
    _, inverse = np.unique(units, return_inverse=True)
    groups = [values[inverse == k] for k in range(inverse.max() + 1)]
    if len(groups) < 2:
        raise ValueError(f"need at least 2 distinct units to resample, got {len(groups)}")
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        drawn = rng.integers(0, len(groups), size=len(groups))
        boots[b] = stat(np.concatenate([groups[k] for k in drawn]))
    tail = 100 * (1 - level) / 2
    lo, hi = np.percentile(boots, [tail, 100 - tail])
    return float(stat(values)), float(lo), float(hi)


_STATS = {"mean": np.mean, "median": np.median, "std": lambda v: np.std(v, ddof=1)}


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        name = req.get("stat", "mean")
        if name not in _STATS:
            raise ValueError(f"unknown stat {name!r}: use one of {', '.join(_STATS)}")
        level = float(req.get("level", 0.95))
        n_boot = int(req.get("n_boot", 2000))
        seed = int(req.get("seed", 0))
        est, lo, hi = bootstrap_ci(req["values"], req["units"], _STATS[name], n_boot, level, seed)
        out = {"estimate": est, "lo": lo, "hi": hi, "level": level, "stat": name,
               "n_units": len(np.unique(np.asarray(req["units"]))), "n_values": len(req["values"]),
               "n_boot": n_boot, "seed": seed}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
