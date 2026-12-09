import tomllib
from pathlib import Path

import maxwells_demon


def test_pyproject_version_matches_package_version():
    root = Path(__file__).resolve().parent.parent
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == maxwells_demon.__version__
