"""Persistent walker with a bias. `python sim.py configs/NAME.json` writes results/NAME.json.

Each step is +1 or -1. With probability 1/tau the direction is drawn again, +1 with
probability (1 + f) / 2. The first `burn` steps are discarded. Seeds are in the configs, so
a run reproduces exactly."""
import json
import sys
from pathlib import Path

import numpy as np


def simulate(c):
    rng = np.random.default_rng(c["seed"])
    n = c["walkers"]
    step = np.where(rng.random(n) < 0.5, 1, -1)
    x = np.zeros(n)
    for t in range(c["steps"]):
        if t == c["burn"]:
            x[:] = 0
        new = rng.random(n) < 1 / c["tau"]
        step = np.where(new, np.where(rng.random(n) < (1 + c["f"]) / 2, 1, -1), step)
        x += step
    time = c["steps"]
    return {"D": float(x.var() / (2 * time)), "v": float(x.mean() / time)}


if __name__ == "__main__":
    path = Path(sys.argv[1])
    config = json.loads(path.read_text())
    out = Path("results")
    out.mkdir(exist_ok=True)
    (out / path.name).write_text(json.dumps({"config": config, **simulate(config)}, indent=1))
