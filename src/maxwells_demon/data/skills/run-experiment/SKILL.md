---
name: run-experiment
description: Use when running a simulation or analysis for a study.
---
1. Check `library/REGISTRY.md` before writing code; import what exists.
2. The script reads its inputs from the file in `DEMON_PARAMS` and writes outputs only into `DEMON_RUN_DIR`.
3. Commit the code; it lives in the repo (`library/` or the study folder) and is exported automatically with a paper.
4. `demon run <sid> -- <cmd>`; for a look-around, `demon run <sid> --exploratory -- <cmd>` (never confirms anything).
5. A reported cache hit is the result: do not rerun. To check a run reproduces: `demon run --verify <run_id>` (works from any checkout with the full history).
6. Write `analysis/<run_id>.md` with the numbers that matter, units and uncertainties, so later sessions never open raw outputs.
7. As needed: `sanity-check`, `convergence`, `uncertainty`, `fitting`; a disagreement: `discrepancy`. Before the first confirmatory run: `validate-code`.
8. A crashed or killed run is not a result: fix the cause and rerun the same seeds; never drop a seed because of its value.

Stop if a run would use more runs or samples than the stopping rules allow.
