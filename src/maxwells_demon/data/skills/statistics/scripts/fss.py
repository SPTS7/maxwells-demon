"""Finite-size extrapolation: weighted fit of f(L) = f_inf + a * L**(-omega).

At fixed omega the model is linear in (f_inf, a): weighted least squares. With omega free,
omega is scanned on a grid and chi2(omega) profiled. f_inf and a are strongly correlated
with omega, so the error on f_inf is the spread of f_inf (plus its own error) over every
omega with chi2 <= chi2_min + 1, not the error at the best omega alone.

fit(L, f, sigma, omega=None) -> dict. omega free needs >= 5 sizes (so the drop-smallest
refit still has 4); omega fixed (from theory: say so) needs >= 4.

Command line: a JSON object on stdin, a JSON result on stdout.
  {"L": [...], "f": [...], "sigma": [...], "omega": null, "omega_min": 0.05, "omega_max": 5}
Prints {"f_inf", "f_inf_err", "a", "omega", "omega_lo", "omega_hi", "omega_free", "chi2",
"dof", "chi2_dof", "chi2_p", "drop_smallest": {"sizes", "f_inf", "f_inf_err", "shift",
"shift_err", "significant"}, "warning"?},
or {"error": "..."} with exit status 1. Needs numpy.
"""
import json
import math
import sys

import numpy as np


def _arrays(L, f, sigma):
    L, f, s = (np.asarray(v, dtype=float) for v in (L, f, sigma))
    if L.ndim != 1 or f.shape != L.shape or s.shape != L.shape:
        raise ValueError("L, f and sigma must be 1-d lists of equal length")
    if not all(np.all(np.isfinite(v)) for v in (L, f, s)):
        raise ValueError("L, f and sigma must be finite")
    if np.any(L <= 0) or np.any(s <= 0):
        raise ValueError("every L and sigma must be > 0")
    if np.unique(L).size != L.size:
        raise ValueError("sizes must be distinct")
    order = np.argsort(L)
    return L[order], f[order], s[order]


def chi2_sf(chi2: float, dof: int) -> float:
    """P(chi-squared with dof degrees of freedom >= chi2), Wilson-Hilferty approximation."""
    if dof <= 0:
        return float("nan")
    a = 2 / (9 * dof)
    z = ((chi2 / dof) ** (1 / 3) - (1 - a)) / math.sqrt(a)
    return 0.5 * math.erfc(z / math.sqrt(2))


def _linear(L, f, s, omega):
    """(f_inf, a, f_inf_err, chi2) at fixed omega."""
    X = np.column_stack([np.ones_like(L), L ** (-omega)]) / s[:, None]
    y = f / s
    cov = np.linalg.inv(X.T @ X)
    beta = cov @ X.T @ y
    chi2 = float(np.sum((y - X @ beta) ** 2))
    return float(beta[0]), float(beta[1]), float(math.sqrt(cov[0, 0])), chi2


def _core(L, f, s, omega, grid):
    if omega is not None:
        f_inf, a, err, chi2 = _linear(L, f, s, omega)
        return {"f_inf": f_inf, "f_inf_err": err, "a": a, "omega": float(omega),
                "omega_lo": float(omega), "omega_hi": float(omega), "chi2": chi2,
                "dof": L.size - 2, "edge": False}
    rows = np.array([_linear(L, f, s, w) for w in grid])
    chi2 = rows[:, 3]
    best = int(np.argmin(chi2))
    ok = chi2 <= chi2[best] + 1
    lo = float(np.min(rows[ok, 0] - rows[ok, 2]))
    hi = float(np.max(rows[ok, 0] + rows[ok, 2]))
    return {"f_inf": float(rows[best, 0]),
            "f_inf_err": max(float(rows[best, 2]), (hi - lo) / 2),
            "a": float(rows[best, 1]), "omega": float(grid[best]),
            "omega_lo": float(grid[ok].min()), "omega_hi": float(grid[ok].max()),
            "chi2": float(chi2[best]), "dof": L.size - 3,
            "edge": bool(ok[0] or ok[-1])}


def fit(L, f, sigma, omega=None, omega_min: float = 0.05, omega_max: float = 5.0) -> dict:
    L, f, s = _arrays(L, f, sigma)
    need = 4 if omega is not None else 5
    if L.size < need:
        raise ValueError(f"need at least {need} sizes with omega "
                         f"{'fixed' if omega is not None else 'free'}, got {L.size}")
    if omega is not None and not (math.isfinite(omega) and omega > 0):
        raise ValueError(f"omega must be > 0, got {omega}")
    if not 0 < omega_min < omega_max:
        raise ValueError("need 0 < omega_min < omega_max")
    grid = np.linspace(omega_min, omega_max, 1000)
    out = _core(L, f, s, omega, grid)
    drop = _core(L[1:], f[1:], s[1:], omega, grid)
    out["omega_free"] = omega is None
    out["chi2_dof"] = out["chi2"] / out["dof"] if out["dof"] > 0 else float("nan")
    shift = drop["f_inf"] - out["f_inf"]
    # The two fits share all but one size, so the shift's own error is roughly the
    # quadrature difference of their errors; only a shift beyond 2 of those is a signal.
    shift_err = math.sqrt(max(drop["f_inf_err"] ** 2 - out["f_inf_err"] ** 2, 0.0))
    if shift_err == 0.0:  # degenerate (omega profile wider with all sizes): be conservative
        shift_err = drop["f_inf_err"]
    out["drop_smallest"] = {"sizes": L[1:].tolist(), "f_inf": drop["f_inf"],
                            "f_inf_err": drop["f_inf_err"], "shift": shift,
                            "shift_err": shift_err,
                            "significant": bool(abs(shift) > 2 * shift_err)}
    out["chi2_p"] = chi2_sf(out["chi2"], out["dof"])
    warnings = []
    if out.pop("edge"):
        warnings.append("omega is not constrained inside the scanned range: fix it from "
                        "theory or add sizes")
    drop.pop("edge")
    if out["drop_smallest"]["significant"]:
        warnings.append("dropping the smallest size shifts f_inf by more than twice the "
                        "shift's error: the sizes are not asymptotic; add a larger L")
    if out["dof"] > 0 and out["chi2_p"] < 0.01:
        warnings.append(f"chi2/dof = {out['chi2_dof']:.3g}, p = {out['chi2_p']:.2g}: "
                        f"the model does not fit")
    if warnings:
        out["warning"] = "; ".join(warnings)
    return out


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        omega = req.get("omega")
        out = fit(req["L"], req["f"], req["sigma"], None if omega is None else float(omega),
                  float(req.get("omega_min", 0.05)), float(req.get("omega_max", 5.0)))
    except (ValueError, KeyError, TypeError, np.linalg.LinAlgError,
            json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
