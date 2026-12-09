---
name: sanity-check
description: Use when about to trust a formula or a result, before building on it or quoting it.
---
# Sanity check

Run each check; a failed check stops the analysis until it is explained.

1. **Units of every term.** `scripts/units.py`, `check_dimension(expr, units, expected)`:
   `{"check": "dimension", "expr": "m*a", "units": {"m": "kg", "a": "m/s**2"}, "expected": "N"}`
   piped as JSON to `python scripts/units.py`. Adding terms of different dimension is an error.
2. **Known limits and conserved quantities.** `check_limit(expr, symbol, to, expected)`
   (`"check": "limit"`, `"to": "oo"` for infinity): small coupling, large N, zero
   temperature, classical limit. Check that energy, charge, norm or particle number is
   conserved where it must be.
3. **Order of magnitude** against a related claim in `claims/INDEX.md`. A factor of 10 off
   needs a reason.
4. **Record** what was checked, the inputs and the outcome in the study's `analysis/`.
