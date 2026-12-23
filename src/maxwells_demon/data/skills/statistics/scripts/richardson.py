"""Richardson extrapolation and the grid convergence index (Roache's GCI).

Three results f_coarse, f_medium, f_fine from resolutions h, h/r, h/r**2 (constant ratio r > 1).

Command line: a JSON object on stdin, a JSON result on stdout.
  {"f": [f_coarse, f_medium, f_fine], "r": 2, "p": null, "safety": 1.25}
"p" (optional) is the order to extrapolate with; by default the observed order is used.
Prints {"order": ..., "extrapolated": ..., "gci": ...}, or {"error": "..."} with exit status 1
(a non-monotone or diverging sequence is "not in the asymptotic range": report it as not
converged).
"""
import json
import math
import sys


def _finite(**values: float) -> None:
    for name, v in values.items():
        if not math.isfinite(v):
            raise ValueError(f"{name} is not finite: {v}")


def _check_r(r: float) -> None:
    _finite(r=r)
    if not r > 1:
        raise ValueError(f"refinement ratio must be > 1, got {r}")


def observed_order(f_coarse: float, f_medium: float, f_fine: float, r: float) -> float:
    """p = ln((fc - fm) / (fm - ff)) / ln r."""
    _check_r(r)
    _finite(f_coarse=f_coarse, f_medium=f_medium, f_fine=f_fine)
    if f_medium == f_fine:
        raise ValueError("not in the asymptotic range: f_medium == f_fine")
    ratio = (f_coarse - f_medium) / (f_medium - f_fine)
    if ratio <= 0:
        raise ValueError(
            f"not in the asymptotic range: differences {f_coarse - f_medium:g} and "
            f"{f_medium - f_fine:g} are not of the same sign (non-monotone sequence)"
        )
    if ratio <= 1:
        raise ValueError(
            f"not in the asymptotic range (diverging): the difference does not shrink "
            f"({f_coarse - f_medium:g} then {f_medium - f_fine:g})"
        )
    return math.log(ratio) / math.log(r)


def extrapolate(f_medium: float, f_fine: float, r: float, p: float) -> float:
    """ff + (ff - fm) / (r**p - 1)."""
    _check_r(r)
    _finite(f_medium=f_medium, f_fine=f_fine, p=p)
    if p <= 0:
        raise ValueError(f"order must be > 0, got {p}")
    return f_fine + (f_fine - f_medium) / (r**p - 1)


def gci(f_medium: float, f_fine: float, r: float, p: float, safety: float = 1.25) -> float:
    """safety * |ff - fm| / (|ff| * (r**p - 1)): relative error band on the fine result."""
    _check_r(r)
    _finite(f_medium=f_medium, f_fine=f_fine, p=p, safety=safety)
    if p <= 0:
        raise ValueError(f"order must be > 0, got {p}")
    if f_fine == 0:
        raise ValueError("GCI is relative to f_fine, which is 0")
    return safety * abs(f_fine - f_medium) / (abs(f_fine) * (r**p - 1))


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        fc, fm, ff = (float(v) for v in req["f"])
        r = float(req["r"])
        order = observed_order(fc, fm, ff, r)
        p = order if req.get("p") is None else float(req["p"])
        safety = float(req.get("safety", 1.25))
        out = {
            "order": order,
            "p_used": p,
            "extrapolated": extrapolate(fm, ff, r, p),
            "gci": gci(fm, ff, r, p, safety),
            "f_fine": ff,
            "r": r,
        }
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
