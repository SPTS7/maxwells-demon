---
name: figure-style
description: Use when making or changing a figure for a paper.
---
1. One script per figure: `papers/<slug>/figures/<name>.py`. Declare it in `paper.yaml`
   under `figures`: `output`, `script`, and `runs` as `<sid>/<run id>`. A drawing with no
   data is `schematic: true`.
2. The script reads the JSON file named by `DEMON_FIGURE_INPUTS` (run outputs and claim
   values) and saves to `DEMON_FIGURE_OUT`. No other path but the style file (step 3), and no hard-coded number.
   If the script cannot import matplotlib, set `figure_command` in paper.yaml to the
   project's Python; return `Ask:` before installing anything.
3. Copy this skill's `scripts/paper.mplstyle` into `papers/<slug>/figures/` once, commit it,
   and load it as `plt.style.use(Path(__file__).with_name("paper.mplstyle"))`; that is the
   only other file a script reads. Single column is 3.4 in wide; double column 7.0 in. The
   `output` extension sets the format: `.pdf`, or `.png` for HTML targets.
   `demon figure` sets `SOURCE_DATE_EPOCH` so PDFs reproduce; never override dates.
4. Axis labels: quantity and unit. No title in the figure.
5. Error bars always; the caption says what they are (SE, SD, CI level).
6. Series differ by marker or line style as well as colour (Okabe-Ito palette).
7. Logarithmic axes for power laws.
8. Run `demon figure <slug> <name>` (no name: every non-schematic figure).
9. Commit the script, the figure and its `.prov.json` together (claim values and style
   file are not in the `.prov.json`).

Stop if the data is not a run of a listed study.
