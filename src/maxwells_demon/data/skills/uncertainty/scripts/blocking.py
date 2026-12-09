"""Error bar of the mean of ONE autocorrelated series (a Monte Carlo chain, a time series).

Two estimates, combined conservatively:
- blocking (Flyvbjerg-Petersen): average neighbours pairwise, level after level; the standard
  error of the mean rises with block size until blocks are independent, then stays flat. The
  plateau level is chosen automatically (Jonsson 2018, Phys. Rev. E 98, 043304): the first
  level from which the blocked series shows no lag-1 correlation at the 99 % level.
- tau_int (Sokal windowing): tau = 1/2 + sum_t rho(t) up to the first window
  W >= c * max(tau(W), 1); err**2 = 2 tau var / N, about N / (2 tau) independent samples.
  An anticorrelated chain has tau < 1/2; it is reported, not clamped.
"err" is the larger of the two; it is calibrated (median within a few % of the truth) from
about 150 tau_int.

analyse(x, min_blocks=32, c=5.0, min_length_tau=150) -> dict;
tau_int(x, c) -> (tau, tau_err, window); tau_int_full adds window_found.
Discard burn-in before calling. "plateau": false (with a "warning") means no blocking
plateau with >= min_blocks blocks, the tau window never closed ("window_found": false), or
n < min_length_tau * (tau_int + 2 tau_err): run longer, and treat err as a lower bound
(then taken from the last level that still has >= min_blocks blocks). Above that length
err is a calibrated error bar.

Command line: a JSON object on stdin, a JSON result on stdout.
  {"x": [...], "min_blocks": 32, "c": 5.0, "min_length_tau": 150}
Prints {"mean", "err", "err_blocking", "err_tau", "plateau", "window_found", "tau_int",
"tau_int_err", "tau_int_blocking", "n", "n_eff", "err_naive", "levels", ...}, or
{"error": "..."} with exit status 1. Needs numpy.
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


def tau_int_full(x, c: float = 5.0) -> tuple[float, float, int, bool]:
    """(tau_int, its statistical error, the summation window, whether the window was found).

    Sokal windowing: the first W with W >= c * max(tau(W), 1). The floor of 1 keeps the
    window from closing at W = 1 on an anticorrelated chain, whose tau is below 1/2 and is
    reported as such (never clamped). window_found is False when no W up to N/2 qualifies:
    the chain is far too short for its autocorrelation, and tau is a lower bound."""
    if not (isinstance(c, (int, float)) and math.isfinite(c) and c > 0):
        raise ValueError(f"c must be a positive number, got {c}")
    x = _series(x, 2)
    n = x.size
    d = x - x.mean()
    f = np.fft.rfft(d, 2 * n)
    acov = np.fft.irfft(f * np.conj(f))[:n] / n
    rho = acov / acov[0]
    w = np.arange(1, n // 2)
    taus = 0.5 + np.cumsum(rho[1:n // 2])
    ok = w >= c * np.maximum(taus, 1.0)
    found = bool(ok.any())
    k = int(np.argmax(ok)) if found else len(w) - 1
    tau, window = float(taus[k]), int(w[k])
    dtau = abs(tau) * math.sqrt(2 * (2 * window + 1) / n)
    return tau, float(dtau), window, found


def tau_int(x, c: float = 5.0) -> tuple[float, float, int]:
    """Integrated autocorrelation time, its statistical error and the summation window."""
    tau, dtau, window, _ = tau_int_full(x, c)
    return tau, dtau, window


def analyse(x, min_blocks: int = 32, c: float = 5.0, min_length_tau: float = 150.0) -> dict:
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
        levels.append({"block_size": 2 ** len(levels), "n_blocks": m,
                       "err": math.sqrt(s2 / (m - 1))})
        y = 0.5 * (y[0:m - m % 2:2] + y[1:m - m % 2:2])
    tail = np.cumsum(stats[::-1])[::-1]  # tail[k] = sum of M_j for j >= k
    chosen = len(levels) - 1
    for k in range(len(levels)):
        if tail[k] < _chi2_99(len(levels) - k):
            chosen = k
            break
    listed = [lv for lv in levels if lv["n_blocks"] >= min_blocks]
    block_ok = levels[chosen]["n_blocks"] >= min_blocks
    # Without a trustworthy plateau, only the last level with enough blocks is usable, and
    # only as a lower bound.
    err_block = levels[chosen]["err"] if block_ok else listed[-1]["err"]
    tau, dtau, window, found = tau_int_full(x, c)
    err_tau = math.sqrt(max(2 * tau, 0.0) * var / n)
    # Blocking alone runs low on short chains; never report less than the tau_int estimate.
    err = max(err_block, err_tau)
    # Judge length against tau + 2 dtau, so a chain near the threshold is not a coin flip.
    long_enough = n >= min_length_tau * max(tau + 2 * dtau, 0.5)
    plateau = block_ok and found and long_enough
    out = {
        "mean": float(x.mean()), "err": err, "err_blocking": err_block, "err_tau": err_tau,
        "plateau": plateau, "plateau_block_size": levels[chosen]["block_size"],
        "tau_int": tau, "tau_int_err": dtau, "window": window, "window_found": found,
        "tau_int_blocking": n * err_block**2 / (2 * var),
        "n": int(n), "n_eff": n / (2 * tau) if tau > 0 else float("inf"),
        "err_naive": math.sqrt(var / n), "levels": listed,
    }
    reasons = []
    if not block_ok:
        reasons.append(f"no blocking plateau with >= {min_blocks} blocks")
    if not found:
        reasons.append("the tau_int window was never reached")
    if not long_enough:
        reasons.append(f"n = {n} is under {min_length_tau:g} (tau_int + 2 err) "
                       f"(tau_int ~ {tau:.3g} +- {dtau:.2g})")
    if reasons:
        out["warning"] = ("; ".join(reasons) + ": run longer; treat err as a lower bound")
    return out


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        out = analyse(req["x"], int(req.get("min_blocks", 32)), float(req.get("c", 5.0)),
                      float(req.get("min_length_tau", 150.0)))
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
