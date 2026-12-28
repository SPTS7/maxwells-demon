---
name: demon
description: Use when testing a hypothesis, running or recording an experiment, or turning a result into a claim in this project.
---
Run the commands yourself. The user never types them, except `demon approve`.

**Explore.** `demon run --explore -- <cmd>` records commit, diff and outputs in `explore/`. The script writes into `DEMON_RUN_DIR`. Set `DEMON_PARAMS` yourself if the script needs it. Use it to pilot, debug, and check the code on a known answer. When an idea is worth testing, open a study.

**Preregister.** Add the question to `PLAN.md` (`Q-nn`), then `demon new study <slug> --question Q-nn`. Put run inputs, including `seed`, in `params.yaml`; the script reads the file named by `DEMON_PARAMS` (keep it JSON, which is valid YAML, and `json.load` is enough). Fill `prereg.md`:
- Predictions: a number, units, tolerance and confidence, and its basis (derivation, claim, source, pilot). Say what the rival explanation predicts.
- Falsification criterion: a result that could really happen at your N.
- Analysis plan: one primary analysis: estimator, resampling unit, burn-in, cuts. Seeds and data not used in exploration.
- Stopping rule: a fixed N, from the pilot's variance, precise enough to resolve the tolerance.

Commit, have `reviewer` read the study (`<sid>`), fix its findings, then `demon lock <sid>`; new projects (`prereg: required`) refuse the lock without a passed review.

**Validate the code** before its first confirmatory run: it must reproduce a known answer (exact solution, limiting case, published value) within the error bar. Keep that check as a test under `tests/`. Never tune a parameter to make it pass.

**Run.** `demon run <sid> -- <cmd>` needs a clean tree. A reported cache hit is the result. A crash is not a result: fix it and rerun the same seeds. Never drop a seed because of its value.

**Change the plan.** Write `amendments/A-nn-YYYY-MM-DD.md` (what, why), commit, `demon lock <sid> --amendment <file>`, with `--results-seen` if you have seen any result.

**Judge.** Write `verdict.md`: each prediction against its tolerance, then the criterion, then every deviation and every other analysis you ran. If the interval reaches the criterion, the verdict is `inconclusive`. Commit, then `demon study close <sid> --verdict supported|refuted|inconclusive`. A refuted hypothesis gets a new study, never an amendment. Before explaining a surprise as physics, rule out units, code, convergence and error bars, in writing.

**Claim.** `demon new claim "<statement>" --run <run_id> --value "alpha=result.json#fit.alpha+-fit.err"`, one `--value` per number (`:unit` at the end if it has one), then commit. The numbers are read from the run's output, so have the script write every number you will quote to a JSON file. It is `measured` even if the study refuted its hypothesis: the status is about the statement. For a derivation, edit the file: `status: exact`, `source: {derivation: <file>}`. In text write `1.004 ± 0.011 [C-nnnn]`. A changed result is a new claim that `supersedes` the old one.

**`policy: each`** (or no `review.policy` in `.demon/config.yaml`): older projects review and approve every study and claim on its own. After `verdict.md`: `demon study analysed <sid> --verdict <v>`, `reviewer` on `<sid>`, `demon study reviewed <sid>`, `demon study close <sid>`, then the user runs `demon approve <sid>`; the same review and approval for each claim. End your commits to records with the trailer `Demon-Role: researcher`.

Numbers with error bars, fits or limits: `statistics`. Writing up, figures, sources, export: `paper`.
