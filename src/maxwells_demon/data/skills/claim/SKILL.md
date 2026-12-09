---
name: claim
description: Use when recording a result or changing what is known.
---
1. `demon new claim "<statement>"`.
2. Fill `values`, `units`, and `source`: `study` and `run` (or `derivation` for an `exact` result).
3. Set `status` to one of `exact measured literature open refuted`. `checks` has its own words (`verified unverified blocked inferred`); never mix the two.
4. `demon index`; commit with `Demon-Role: researcher`.
5. Get an L1 review (`review` skill), then give the user `demon approve C-nnnn`.
6. Quote it everywhere as `<number> [C-nnnn]`.
7. A changed result is a new claim whose `supersedes` names the old one; never edit the old value.

Stop if an exploratory run is the source of a `measured` claim.
