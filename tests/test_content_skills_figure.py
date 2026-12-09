"""figure-style skill: shipped with its matplotlib style file."""
import math

import pytest

from maxwells_demon.resources import load_skills

SKILL = load_skills().get("figure-style")
STYLE = "scripts/paper.mplstyle"


def _style_values():
    out = {}
    for line in SKILL.files[STYLE].splitlines():
        if line.lstrip().startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        out[k.strip()] = v.strip()
    return out


def test_skill_shipped_with_style_file():
    assert SKILL is not None and STYLE in SKILL.files


def test_required_mentions():
    for m in ["DEMON_FIGURE_INPUTS", "DEMON_FIGURE_OUT", "demon figure", "schematic",
              "scripts/paper.mplstyle", ".prov.json"]:
        assert m in SKILL.body, m


def test_cap_and_shape():
    assert math.ceil(len(SKILL.files["SKILL.md"]) / 4) <= 400
    assert SKILL.description.startswith("Use when")
    assert SKILL.body.strip().splitlines()[-1].startswith("Stop if")


def test_style_file_values():
    v = _style_values()
    expected = {
        "figure.figsize": "3.4, 2.4", "font.size": "8", "axes.labelsize": "8",
        "axes.titlesize": "8", "xtick.labelsize": "7", "ytick.labelsize": "7",
        "legend.fontsize": "7", "legend.frameon": "False", "lines.linewidth": "1.0",
        "lines.markersize": "3", "axes.linewidth": "0.6", "xtick.direction": "in",
        "ytick.direction": "in", "savefig.format": "pdf", "savefig.bbox": "tight",
        "savefig.dpi": "300", "pdf.fonttype": "42",
    }
    for k, val in expected.items():
        assert v[k] == val, k
    colours = ["0072B2", "D55E00", "009E73", "CC79A7", "E69F00", "56B4E9", "000000"]
    assert v["axes.prop_cycle"] == "cycler('color', [" + ", ".join(f"'{c}'" for c in colours) + "])"


def test_style_file_loads(tmp_path):
    mpl = pytest.importorskip("matplotlib")
    p = tmp_path / "paper.mplstyle"
    p.write_text(SKILL.files[STYLE], encoding="utf-8")
    rc = mpl.rc_params_from_file(str(p), use_default_template=False)
    assert list(rc["figure.figsize"]) == [3.4, 2.4]
    assert rc["font.size"] == 8 and rc["pdf.fonttype"] == 42
    assert len(rc["axes.prop_cycle"].by_key()["color"]) == 7


def test_missing_matplotlib_uses_project_python_and_asks():
    flat = " ".join(SKILL.body.split())
    assert "`figure_command`" in flat and "project's Python" in flat
    assert "`Ask:` before installing anything" in flat


def test_sidecar_limitation_stated():
    flat = " ".join(SKILL.body.split())
    assert "not in the `.prov.json`" in flat
