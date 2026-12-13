---
name: claim
description: Use when recording a result or changing what is known.
---
1. `demon new claim "<statement>"`.
2. Fill `values` with the preregistered uncertainty (e.g. `ci95: [lo, hi]` or `<name>_err`), `units`, and `source`: `study` and `run`; `derivation` for `exact`; `ref: <key>` for `literature`. The librarian runs `cite-check`, never the claim's author; a subagent returns `<C-id> ready for cite-check` to the PI.
3. Set `status` to one of `exact measured literature open refuted`. `checks` is a separate map of key to `verified unverified blocked inferred`; never mix the two. A claim's status is about its own statement, not its study's verdict: a measurement from a refuted study is `measured`, and `refuted` marks a claim found false.
4. `demon index`; commit with `--trailer "Demon-Role: <your role>"`.
5. For `measured`, `exact` or `refuted`: get an L1 review (`review` skill; a subagent returns to the PI there), then give the user the exact line `demon approve C-nnnn` (a subagent returns that line to the PI).
6. Only once approved, quote it as `<number> [C-nnnn]`.
7. A changed result is a new claim whose `supersedes` names the old one; set `superseded_by` on the old one and leave its values alone.

Stop if an exploratory run is the source of a `measured` claim.
