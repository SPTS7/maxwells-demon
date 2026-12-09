"""Error bar of the mean of ONE autocorrelated series (a Monte Carlo chain, a time series).

Two independent estimates; report the blocking one and check the other agrees:
- blocking (Flyvbjerg-Petersen): average neighbours pairwise, level after level; the standard
  error of the mean rises with block size until blocks are independent, then stays flat. The
  plateau level is chosen automatically (Jonsson 2018, Phys. Rev. E 98, 043304): the first
  level from which the blocked series shows no lag-1 correlation at the 99 % level.
- tau_int (Sokal windowing): tau = 1/2 + sum_t rho(t) up to the first window W >= c * tau(W).
  err**2 = 2 tau var / N, and the series holds about N / (2 tau) independent samples.

analyse(x, min_blocks=32) -> dict; tau_int(x, c=5.0) -> (tau, tau_err, window).
Discard burn-in before calling. "plateau": false means the series is too short for its
autocorrelation: run longer; the error given is then a lower bound.

Command line: a JSON object on stdin, a JSON result on stdout.
  {"x": [...], "min_blocks": 32, "c": 5.0}
Prints {"mean", "err", "plateau", "plateau_block_size", "tau_int", "tau_int_err",
"tau_int_blocking", "n", "n_eff", "err_naive", "levels", ...}, or {"error": "..."} with
exit status 1. Needs numpy.
"""
import json
import math
import sys

import numpy as np

_Z99 = 2.3263478740408408  # one-sided 99 % normal quantile


def _series(x, min_blocks: int) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    if x.ndim != 1:
        raise ValueError(f"x must be a 1-d series, got shape {x.shape}")
    if min_blocks < 2:
        raise ValueError(f"min_blocks must be >= 2, got {min_blocks}")
    if x.size < 2 * min_blocks:
        raise ValueError(f"series too short: {x.size} values, need at least {2 * min_blocks}")
    if not np.all(np.isfinite(x)):
        raise ValueError("x contains NaN or infinity")
    if np.ptp(x) == 0:
        raise ValueError("x is constant: no fluctuations to estimate an error from")
    return x


def _chi2_99(dof: int) -> float:
    """Wilson-Hilferty approximation to the 99 % quantile of chi-squared."""
    a = 2 / (9 * dof)
    return dof * (1 - a + _Z99 * math.sqrt(a)) ** 3


def tau_int(x, c: float = 5.0) -> tuple[float, float, int]:
    """Integrated autocorrelation time, its statistical error and the summation window."""
    x = _series(x, 2)
    n = x.size
    d = x - x.mean()
    f = np.fft.rfft(d, 2 * n)
    acov = np.fft.irfft(f * np.conj(f))[:n] / n
    rho = acov / acov[0]
    tau = 0.5
    window = n // 2
    for w in range(1, n // 2):
        tau += rho[w]
        if w >= c * tau:
            window = w
            break
    tau = max(tau, 0.5)  # rounding can push a white-noise sum just below 1/2
    return float(tau), float(tau * math.sqrt(2 * (2 * window + 1) / n)), int(window)


def analyse(x, min_blocks: int = 32, c: float = 5.0) -> dict:
    x = _series(x, min_blocks)
    n = x.size
    var = float(np.var(x, ddof=1))
    levels, stats = [], []
    y = x
    while y.size >= 2:
        m = y.size
        d = y - y.mean()
        s2 = float(np.dot(d, d) / m)
        gamma = float(np.dot(d[:-1], d[1:]) / m)
        stats.append(m * ((m - 1) * s2 / m**2 + gamma) ** 2 / s2**2 if s2 > 0 else 0.0)
        err = math.sqrt(s2 / (m - 1)) if m > 1 else math.nan
        levels.append({"block_size": n // m if m else 0, "n_blocks": m, "err": err})
        y = 0.5 * (y[0:m - m % 2:2] + y[1:m - m % 2:2])
    # Block sizes are exact powers of two: n // m is only approximate after truncation.
    for k, lv in enumerate(levels):
        lv["block_size"] = 2**k
    tail = np.cumsum(stats[::-1])[::-1]  # tail[k] = sum of M_j for j >= k
    chosen = len(levels) - 1
    for k in range(len(levels)):
        if tail[k] < _chi2_99(len(levels) - k):
            chosen = k
            break
    err = levels[chosen]["err"]
    plateau = levels[chosen]["n_blocks"] >= min_blocks
    tau, dtau, window = tau_int(x, c)
    out = {
        "mean": float(x.mean()), "err": err, "plateau": plateau,
        "plateau_block_size": levels[chosen]["block_size"],
        "tau_int": tau, "tau_int_err": dtau, "window": window,
        "tau_int_blocking": n * err**2 / (2 * var),
        "n": int(n), "n_eff": n / (2 * tau), "err_naive": math.sqrt(var / n),
        "levels": [lv for lv in levels if lv["n_blocks"] >= min_blocks],
    }
    if not plateau:
        out["warning"] = (f"no plateau with >= {min_blocks} blocks: the series is too short "
                          f"for its autocorrelation (tau_int ~ {tau:.3g}); run longer, and "
                          f"treat err as a lower bound")
    return out


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        out = analyse(req["x"], int(req.get("min_blocks", 32)), float(req.get("c", 5.0)))
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
