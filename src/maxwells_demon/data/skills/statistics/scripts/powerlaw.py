"""Continuous power-law fit above a fixed xmin (Clauset, Shalizi & Newman 2009).

p(x) = (alpha - 1) / xmin * (x / xmin) ** -alpha for x >= xmin; values below xmin are ignored.
fit_alpha       maximum-likelihood exponent and its standard error
ks_distance     Kolmogorov-Smirnov distance between the tail and the fitted law
gof_pvalue      share of synthetic power-law samples fitting at least as badly (p < 0.1: not a power law)
compare_exponential  Vuong test against an exponential tail; z > 0 favours the power law

Command line: a JSON object on stdin, a JSON result on stdout.
  {"x": [...], "xmin": 1.0, "n_sim": 500, "seed": 0}
Prints {"alpha", "sigma", "xmin", "n_tail", "ks", "p_gof", "z", "p_vuong"} (plus "warning" and
"alpha_discrete_approx" when every value >= xmin is an integer),
or {"error": "..."} with exit status 1. Needs numpy.
"""
import json
import math
import sys

import numpy as np


def _tail(x, xmin: float) -> np.ndarray:
    if not (math.isfinite(xmin) and xmin > 0):
        raise ValueError(f"xmin must be finite and > 0, got {xmin}")
    x = np.asarray(x, dtype=float)
    if not np.all(np.isfinite(x)):
        raise ValueError("x contains NaN or infinity")
    tail = x[x >= xmin]
    if tail.size < 2:
        raise ValueError(f"need at least 2 values >= xmin, got {tail.size}")
    return tail


def _alpha(tail: np.ndarray, xmin: float) -> float:
    s = np.log(tail / xmin).sum()
    if s <= 0:
        raise ValueError("all values equal xmin: exponent undefined")
    return 1 + tail.size / s


def fit_alpha(x, xmin: float) -> tuple[float, float]:
    """alpha = 1 + n / sum(ln(x / xmin)), sigma = (alpha - 1) / sqrt(n), over x >= xmin."""
    tail = _tail(x, xmin)
    alpha = _alpha(tail, xmin)
    return float(alpha), float((alpha - 1) / math.sqrt(tail.size))


def is_integer_valued(x, xmin: float) -> bool:
    """Whether every value >= xmin is a whole number (counts, sizes): the continuous fit is biased."""
    tail = _tail(x, xmin)
    return bool(np.all(tail == np.round(tail)))


def fit_alpha_discrete_approx(x, xmin: float) -> tuple[float, float]:
    """Clauset-Shalizi-Newman approximation for integer data: 1 + n / sum(ln(x / (xmin - 1/2)))."""
    tail = _tail(x, xmin)
    if not xmin > 0.5:
        raise ValueError(f"the discrete approximation needs xmin > 1/2, got {xmin}")
    alpha = 1 + tail.size / np.log(tail / (xmin - 0.5)).sum()
    return float(alpha), float((alpha - 1) / math.sqrt(tail.size))


def _ks(tail: np.ndarray, xmin: float, alpha: float) -> float:
    t = np.sort(tail)
    n = t.size
    cdf = 1 - (t / xmin) ** (1 - alpha)
    i = np.arange(1, n + 1)
    return float(max(np.max(i / n - cdf), np.max(cdf - (i - 1) / n)))


def ks_distance(x, xmin: float, alpha: float) -> float:
    """sup |empirical CDF - power-law CDF| over x >= xmin."""
    if not (math.isfinite(alpha) and alpha > 1):
        raise ValueError(f"alpha must be finite and > 1, got {alpha}")
    return _ks(_tail(x, xmin), xmin, alpha)


def gof_pvalue(x, xmin: float, n_sim: int = 500, seed: int = 0) -> float:
    """Fraction of n_sim synthetic samples (same n, fitted alpha, refitted) with KS >= observed."""
    if n_sim < 1:
        raise ValueError(f"n_sim must be >= 1, got {n_sim}")
    tail = _tail(x, xmin)
    alpha = _alpha(tail, xmin)
    observed = _ks(tail, xmin, alpha)
    rng = np.random.default_rng(seed)
    worse = 0
    for _ in range(n_sim):
        sim = xmin * (1 - rng.random(tail.size)) ** (-1 / (alpha - 1))
        if _ks(sim, xmin, _alpha(sim, xmin)) >= observed:
            worse += 1
    return worse / n_sim


def compare_exponential(x, xmin: float) -> tuple[float, float]:
    """Vuong test, power law vs exponential p(x) = lam * exp(-lam (x - xmin)), both fitted above xmin.

    Returns (z, two-sided p) with z = R / (sd * sqrt(n)), R the summed pointwise log-likelihood
    ratio and sd its pointwise standard deviation; z > 0 favours the power law.
    """
    tail = _tail(x, xmin)
    alpha = _alpha(tail, xmin)
    mean_excess = float(np.mean(tail - xmin))
    lam = 1 / mean_excess
    ll_pl = math.log(alpha - 1) - math.log(xmin) - alpha * np.log(tail / xmin)
    ll_exp = math.log(lam) - lam * (tail - xmin)
    d = ll_pl - ll_exp
    sd = float(np.std(d))
    if sd == 0:
        raise ValueError("log-likelihood ratio has zero variance: models indistinguishable")
    z = float(d.sum()) / (sd * math.sqrt(tail.size))
    return z, math.erfc(abs(z) / math.sqrt(2))


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        x, xmin = req["x"], float(req["xmin"])
        n_sim, seed = int(req.get("n_sim", 500)), int(req.get("seed", 0))
        alpha, sigma = fit_alpha(x, xmin)
        z, p_v = compare_exponential(x, xmin)
        out = {
            "alpha": alpha, "sigma": sigma, "xmin": xmin,
            "n_tail": int(_tail(x, xmin).size),
            "ks": ks_distance(x, xmin, alpha),
            "p_gof": gof_pvalue(x, xmin, n_sim, seed), "n_sim": n_sim, "seed": seed,
            "z": z, "p_vuong": p_v,
        }
        if is_integer_valued(x, xmin):
            a_d, s_d = fit_alpha_discrete_approx(x, xmin)
            out["warning"] = (
                "every value >= xmin is an integer: the continuous fit is biased; use "
                "alpha_discrete_approx = 1 + n / sum(ln(x / (xmin - 1/2))), accurate for xmin >= ~6"
            )
            out["alpha_discrete_approx"], out["sigma_discrete_approx"] = a_d, s_d
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
