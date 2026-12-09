---
name: run-experiment
description: Use when running a simulation or analysis for a study.
---
1. Check `library/REGISTRY.md` before writing code; import what exists.
2. The script reads its inputs from the file in `DEMON_PARAMS` and writes outputs only into `DEMON_RUN_DIR`.
3. Commit the code.
4. `demon run <sid> -- <cmd>`; for a look-around, `demon run <sid> --exploratory -- <cmd>` (never confirms anything).
5. A reported cache hit is the result: do not rerun.
6. Write `analysis/<run_id>.md` with the numbers that matter, units and uncertainties, so later sessions never open raw outputs.
7. As needed: `sanity-check`, `convergence`, `uncertainty`, `fitting`.

Stop if a run would use more runs or samples than the stopping rules allow.
