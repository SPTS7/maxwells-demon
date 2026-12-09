import hashlib

from maxwells_demon import cache, gitutil
from maxwells_demon.model.run import RunMetadata


def _meta(key, exit_code=0, run_id="R-1", outputs=None):
    return RunMetadata(run_id=run_id, study="S-001", mode="exploratory", command=["x"],
                       commit="c", dirty=False, env_hash="e", cache_key=key,
                       started="s", finished="f", exit_code=exit_code,
                       outputs=outputs or {})


def test_key_is_stable_and_sensitive(project):
    k = cache.cache_key(project, ["a"], {"x": 1}, None, "S-001")
    assert k == cache.cache_key(project, ["a"], {"x": 1}, None, "S-001")
    assert k != cache.cache_key(project, ["b"], {"x": 1}, None, "S-001")
    assert k != cache.cache_key(project, ["a"], {"x": 2}, None, "S-001")
    assert k != cache.cache_key(project, ["a"], {"x": 1}, "deadbeef", "S-001")
    assert k != cache.cache_key(project, ["a"], {"x": 1}, None, "S-002")


def test_key_sensitive_to_committed_code(project):
    root = project.root
    f = root / "library" / "m.py"
    f.write_text("a=1\n", encoding="utf-8")
    gitutil.commit(root, [f], "m", {})
    k1 = cache.cache_key(project, ["a"], {}, None, "S-001")
    f.write_text("a=2\n", encoding="utf-8")
    gitutil.commit(root, [f], "m2", {})
    assert cache.cache_key(project, ["a"], {}, None, "S-001") != k1


def test_env_hash_prefers_uv_lock(project):
    (project.root / "uv.lock").write_bytes(b"lock")
    (project.root / "pyproject.toml").write_bytes(b"x")
    assert cache.env_hash(project) == hashlib.sha256(b"lock").hexdigest()


def test_env_hash_falls_back_to_pyproject_and_requirements(project):
    root = project.root
    (root / "pyproject.toml").write_bytes(b"P")
    assert cache.env_hash(project) == hashlib.sha256(b"P").hexdigest()
    (root / "requirements-dev.txt").write_bytes(b"R")
    assert cache.env_hash(project) == hashlib.sha256(b"PR").hexdigest()


def test_env_hash_last_resort_is_interpreter_packages(project):
    h = cache.env_hash(project)
    assert h != hashlib.sha256(b"").hexdigest()
    assert h == cache.env_hash(project)


def test_lookup_needs_record_success_and_objects(project):
    h = hashlib.sha256(b"data").hexdigest()
    assert cache.lookup(project, "k") is None
    cache.record(project, _meta("k", outputs={"a.txt": h}))
    assert cache.lookup(project, "k") is None  # object missing
    obj = cache.object_path(project, h)
    obj.parent.mkdir(parents=True)
    obj.write_bytes(b"data")
    assert cache.lookup(project, "k").run_id == "R-1"
    cache.record(project, _meta("k", run_id="R-2", outputs={"a.txt": h}))
    assert cache.lookup(project, "k").run_id == "R-2"  # newest wins
    cache.record(project, _meta("k", exit_code=1, run_id="R-3", outputs={"a.txt": h}))
    assert cache.lookup(project, "k").run_id == "R-2"  # failures ignored
    cache.record(project, _meta("k", run_id="R-4", outputs={"b": "0" * 64}))
    assert cache.lookup(project, "k").run_id == "R-2"  # newest with intact objects


def test_scaffold_gitignores_cache_index_and_study_yaml_not_in_key(project):
    assert ".demon/cache/" in (project.root / ".gitignore").read_text().split()
    assert "studies/*/study.yaml" in project.config.cache_exclude


def test_key_sensitive_to_amendments(project):
    k = cache.cache_key(project, ["a"], {}, "h", "S-001")
    assert k == cache.cache_key(project, ["a"], {}, "h", "S-001", amendments=[])
    assert k != cache.cache_key(project, ["a"], {}, "h", "S-001", amendments=["A-01:x"])
