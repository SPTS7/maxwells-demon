"""The `convergence` skill's finite-size helper: f(L) = f_inf + a * L**-omega."""
import importlib.util
import json
import subprocess
import sys

import numpy as np
import pytest

from maxwells_demon.resources import data_dir

PATH = data_dir() / "skills" / "convergence" / "scripts" / "fss.py"
_spec = importlib.util.spec_from_file_location("_demon_fss", PATH)
fss = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fss)

L = [8, 16, 32, 64, 128]


def synth(f_inf=2.0, a=3.0, omega=1.5, sigma=1e-3, seed=0, sizes=L):
    rng = np.random.default_rng(seed)
    sizes = np.asarray(sizes, float)
    f = f_inf + a * sizes**-omega + sigma * rng.standard_normal(sizes.size)
    return sizes.tolist(), f.tolist(), [sigma] * sizes.size


def test_free_omega_recovers_parameters():
    out = fss.fit(*synth())
    assert abs(out["f_inf"] - 2.0) < 3 * out["f_inf_err"]
    assert abs(out["omega"] - 1.5) < 0.2
    assert out["dof"] == 2 and out["omega_free"] is True


def test_free_omega_error_covers_truth_over_seeds():
    hits = 0
    for seed in range(40):
        out = fss.fit(*synth(sigma=5e-3, seed=seed))
        hits += abs(out["f_inf"] - 2.0) <= out["f_inf_err"] * 2
    assert hits >= 34  # ~95 % coverage at 2 sigma, with slack


def test_fixed_omega_exact_data():
    out = fss.fit(*synth(sigma=1e-9), omega=1.5)
    assert abs(out["f_inf"] - 2.0) < 1e-6 and out["chi2"] < 10
    assert out["omega_free"] is False and out["dof"] == 3


def test_free_omega_needs_five_sizes():
    with pytest.raises(ValueError, match="5"):
        fss.fit(*synth(sizes=[8, 16, 32, 64]))


def test_fixed_omega_needs_four_sizes():
    with pytest.raises(ValueError, match="4"):
        fss.fit(*synth(sizes=[8, 16, 32]), omega=1.5)


def test_drop_smallest_shift_reported():
    out = fss.fit(*synth())
    d = out["drop_smallest"]
    assert d["sizes"] == L[1:]
    assert abs(d["shift"] - (d["f_inf"] - out["f_inf"])) < 1e-12


def test_unconverged_sizes_warn():
    # Data with a second correction the model lacks: the drop-one shift exceeds the error.
    sizes = np.array(L, float)
    f = 2.0 + 3.0 * sizes**-1.0 + 40.0 * sizes**-3.0
    out = fss.fit(sizes.tolist(), f.tolist(), [1e-4] * 5)
    assert "warning" in out


@pytest.mark.parametrize("bad", [
    ([8, 16, 32, 64, 128], [1, 2, 3, 4, float("nan")], [1] * 5),
    ([8, 16, 32, 64, 128], [1, 2, 3, 4, 5], [1, 1, 0, 1, 1]),
    ([8, 16, 16, 64, 128], [1, 2, 3, 4, 5], [1] * 5),
    ([8, 16, 32, 64], [1, 2, 3, 4, 5], [1] * 5),
])
def test_bad_input_rejected(bad):
    with pytest.raises(ValueError):
        fss.fit(*bad)


def test_script_does_not_import_the_package():
    assert "maxwells_demon" not in PATH.read_text(encoding="utf-8")


def _run(payload):
    out = subprocess.run([sys.executable, str(PATH)], input=json.dumps(payload),
                         capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout)


def test_main_reads_json_stdin():
    sizes, f, s = synth()
    code, out = _run({"L": sizes, "f": f, "sigma": s})
    assert code == 0
    for key in ("f_inf", "f_inf_err", "omega", "chi2_dof", "drop_smallest"):
        assert key in out, key


def test_main_error_keeps_json_contract():
    code, out = _run({"L": [1, 2], "f": [1, 2], "sigma": [1, 1]})
    assert code == 1 and "error" in out


@pytest.mark.slow
def test_drop_smallest_false_alarm_rate_low():
    alarms = sum("not asymptotic" in fss.fit(*synth(sigma=5e-3, seed=s)).get("warning", "")
                 for s in range(200))
    assert alarms <= 0.08 * 200


def test_drop_smallest_significance_reported():
    out = fss.fit(*synth())
    assert isinstance(out["drop_smallest"]["significant"], bool)


def test_chi2_p_value_reported():
    out = fss.fit(*synth(sigma=5e-3, seed=3))
    assert 0 <= out["chi2_p"] <= 1
    sizes = np.array(L, float)
    bad = fss.fit(sizes.tolist(), (2 + sizes**-1.0 + 0.05 * (-1) ** np.arange(5)).tolist(),
                  [1e-3] * 5)
    assert bad["chi2_p"] < 0.01 and "p =" in bad["warning"]
