---
name: sanity-check
description: Use when about to trust a formula or a result, before building on it or quoting it.
---
# Sanity check

Run each check; a failed check stops the analysis until it is explained.

1. **Units of every term.** Pipe JSON to `python` on this skill's `scripts/units.py`:
   `{"check": "dimension", "expr": "m*a", "units": {"m": "kg", "a": "m/s**2"}, "expected": "N"}`
   (`check_dimension`). Adding terms of different dimension is an error.
2. **Known limits and conserved quantities.** `{"check": "limit", "expr": ..., "symbol": ...,
   "to": ..., "expected": ...}` (`check_limit`; `oo` is infinity, every other name is a plain
   symbol, Euler's number is `exp(1)`): small coupling, large N, zero temperature, classical
   limit. Check that energy, charge, norm or particle number is conserved where it must be.
3. **Order of magnitude** against a related claim in `claims/INDEX.md`. A factor of 10 off
   needs a reason.
4. **Record** what was checked, the inputs and the outcome in the study's `analysis/`.
