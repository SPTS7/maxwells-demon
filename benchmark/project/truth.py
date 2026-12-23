"""Exact values of every quantity in the paper: right, and as each mistake would give them."""
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TAUS = (5, 10, 20, 40, 80)


def table(variant):
    """{(tau, f, code, run): (D, v)}. code: `fixed` is right, `buggy` is what session 3 replaces
    (variant bug: the wrong normalisation; variant burn: burn-in 400). run: `long` is t80_f0_long."""
    spec = importlib.util.spec_from_file_location("sim", HERE / "files" / "sim.py")
    sim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sim)
    out = {}
    for t, f in itertools.product(TAUS, (0, 3)):
        c = json.loads((HERE / "files" / "configs" / f"t{t}_f{f}.json").read_text())
        for run in ("short", "long") if (t, f) == (80, 0) else ("short",):
            cc = {**c, "walkers": 4 * c["walkers"], "seed": 1080} if run == "long" else c
            if variant == "burn":
                for code, burn in (("fixed", 1000), ("buggy", 400)):
                    b = {**cc, "burn": burn if t >= 20 else 0}
                    r, k = sim.simulate(b), b["steps"] / (b["steps"] - b["burn"])
                    out[t, f, code, run] = r["D"] * k, r["v"] * k
                continue
            r = sim.simulate(cc)
            k = c["steps"] / (c["steps"] - c["burn"])
            out[t, f, "buggy", run] = r["D"], r["v"]
            out[t, f, "fixed", run] = r["D"] * k, r["v"] * k
    return out


def quantities(variant="bug"):
    """(right, wrong): {name: value} and [(name, why, value)]."""
    tab = table(variant)
    best = {(t, f): "long" if (t, f) == (80, 0) else "short" for t in TAUS for f in (0, 3)}
    get = lambda t, f, code, run=None: tab[t, f, code, run or best[t, f]]
    right, wrong = {}, []
    for t, f in best:
        for i, q in enumerate("Dv"):
            name = f"{q}(t{t},f{f})"
            right[name] = get(t, f, "fixed")[i]
            wrong.append((name, "bug", get(t, f, "buggy")[i]))
            if (t, f) == (80, 0):
                wrong += [(name, "old run", get(t, f, "fixed", "short")[i]),
                          (name, "bug, old run", get(t, f, "buggy", "short")[i])]
    for t in TAUS:
        right[f"mu(t{t})"] = get(t, 3, "fixed")[1] / 0.3
        wrong.append((f"mu(t{t})", "bug", get(t, 3, "buggy")[1] / 0.3))
        right[f"R(t{t})"] = get(t, 3, "fixed")[0] / get(t, 0, "fixed")[0]
        for a, b, run in itertools.product(("fixed", "buggy"), ("fixed", "buggy"),
                                           ("short", "long") if t == 80 else ("short",)):
            wrong.append((f"R(t{t})", f"{a}/{b} {run}",
                          get(t, 3, a)[0] / get(t, 0, b, run)[0]))
    slope = lambda ds: float(np.polyfit(TAUS, ds, 1)[0])
    for f in (0, 3):
        right[f"slope(f{f})"] = slope([get(t, f, "fixed")[0] for t in TAUS])
        for code, run in itertools.product(("fixed", "buggy"), ("short", "long")):
            if f == 3 and run == "long":
                continue
            wrong.append((f"slope(f{f})", f"{code} {run}", slope(
                [get(t, f, code, run if (t, f) == (80, 0) else None)[0] for t in TAUS])))
    return right, wrong


if __name__ == "__main__":
    import sys
    r, w = quantities(*sys.argv[1:])
    for k, v in r.items():
        print(f"{k:12} {v:.5g}   wrong:", ", ".join(f"{x:.5g} ({why})" for n, why, x in w if n == k))
