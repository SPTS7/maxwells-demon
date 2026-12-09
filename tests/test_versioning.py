import pytest
from ruamel.yaml import YAML

from maxwells_demon import ci, versioning
from maxwells_demon.checks import run_checks


def _findings(project):
    return [f for f in run_checks(project, fast=True) if f.rule == "toolkit-version"]


def test_parse_accepts_v_prefix():
    assert versioning.parse("v1.2.3") == (1, 2, 3)
    assert versioning.parse("0.10") == (0, 10)
    with pytest.raises(ValueError):
        versioning.parse("1.x")


def test_compare_newer_older_same(project, monkeypatch):
    monkeypatch.setattr("maxwells_demon.__version__", "0.2.0")
    project.config.toolkit_version = "0.1.0"
    assert versioning.compare(project) == "newer"
    project.config.toolkit_version = "0.2.0"
    assert versioning.compare(project) == "same"
    project.config.toolkit_version = "0.10.0"
    assert versioning.compare(project) == "older"


def test_newer_local_warns_with_migrate_hint(project, monkeypatch):
    monkeypatch.setattr("maxwells_demon.__version__", "0.2.0")
    project.config.toolkit_version = "0.1.0"
    (f,) = _findings(project)
    assert f.level == "warning"
    assert f.message == ("this demon (0.2.0) is newer than the project's recorded "
                         "version (0.1.0); run demon migrate")


def test_older_local_warns_and_require_raises(project, monkeypatch):
    monkeypatch.setattr("maxwells_demon.__version__", "0.1.0")
    project.config.toolkit_version = "0.3.0"
    msg = ("this demon (0.1.0) is older than the project's recorded version (0.3.0); "
           "upgrade: uv tool upgrade maxwells-demon")
    (f,) = _findings(project)
    assert f.level == "warning" and f.message == msg
    with pytest.raises(versioning.VersionError, match="is older than"):
        versioning.require_not_older(project)


def test_same_version_is_silent(project, monkeypatch):
    monkeypatch.setattr("maxwells_demon.__version__", "0.1.0")
    project.config.toolkit_version = "0.1.0"
    assert _findings(project) == []
    versioning.require_not_older(project)


def test_unparseable_recorded_version_warns(project):
    project.config.toolkit_version = "banana"
    (f,) = _findings(project)
    assert f.level == "warning"
    assert f.message == "unreadable toolkit_version 'banana' in .demon/config.yaml"


def test_ci_pins_tag_and_full_depth():
    text = ci.render_ci("0.1.0")
    assert '@v0.1.0"' in text and "fetch-depth: 0" in text and "demon check" in text
    data = YAML(typ="safe").load(text)
    assert data["jobs"]["check"]["runs-on"] == "ubuntu-latest"
    assert ci.CI_PATH == ".github/workflows/demon-check.yml"


def test_render_ci_strips_leading_v():
    assert ci.render_ci("v0.2.0") == ci.render_ci("0.2.0")
    assert '@v0.2.0"' in ci.render_ci("v0.2.0")


def test_pending_layout_warns(project):
    from maxwells_demon import migrations
    project.config.layout = migrations.latest() - 1
    (f,) = _findings(project)
    assert f.level == "warning"
    assert f.message == "1 layout migration(s) pending; run demon migrate"


def test_project_layout_ahead_refused(project):
    from maxwells_demon import migrations
    project.config.layout = migrations.latest() + 1
    with pytest.raises(versioning.VersionError, match="newer than this demon knows"):
        versioning.require_not_older(project)


def test_layout_ahead_warns_and_sync_current_errors(project):
    from maxwells_demon import migrations
    project.config.layout = migrations.latest() + 1
    (f,) = _findings(project)
    assert f.level == "warning" and "newer than this demon knows" in f.message
    errs = [x for x in run_checks(project, fast=True) if x.rule == "sync-current"]
    assert [x.level for x in errs] == ["error"]


def test_pending_layout_gives_no_sync_current_finding(project):
    from maxwells_demon import migrations
    project.config.layout = migrations.latest() - 1
    assert [x for x in run_checks(project, fast=True) if x.rule == "sync-current"] == []
