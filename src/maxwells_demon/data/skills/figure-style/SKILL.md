---
name: figure-style
description: Use when making or changing a figure for a paper.
---
# Figure style

1. One script per figure: `papers/<slug>/figures/<name>.py`. Declare it in `paper.yaml`
   under `figures`: `output`, `script`, and `runs` as `<sid>/<run id>`. A drawing with no
   data is `schematic: true`.
2. The script reads the JSON file named by `DEMON_FIGURE_INPUTS` (run outputs and claim
   values) and saves to `DEMON_FIGURE_OUT`. No other path, and no hard-coded number.
3. Start with `plt.style.use` on this skill's `scripts/paper.mplstyle`. Single column is
   3.4 in wide; for double column set the width to 7.0 in.
4. Axis labels carry the quantity and its unit. No title inside the figure.
5. Error bars always; the caption says what they are (standard error, SD, CI level).
6. Series differ by marker or line style as well as colour (the palette is Okabe-Ito).
7. Use logarithmic axes for power laws.
8. Run `demon figure <slug> <name>` (omit the name for every non-schematic figure).
9. Commit the script, the figure and its `.prov.json` together.

Stop if the data is not a run of a listed study: it does not go in the paper.
