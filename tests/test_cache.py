import hashlib

from maxwells_demon import cache, gitutil
from maxwells_demon.model.run import RunMetadata


def _meta(key, exit_code=0, run_id="R-1"):
    return RunMetadata(run_id=run_id, study="S-001", mode="exploratory", command=["x"],
                       commit="c", dirty=False, env_hash="e", cache_key=key,
                       started="s", finished="f", exit_code=exit_code)


def test_key_is_stable_and_sensitive(project):
    k = cache.cache_key(project, ["a"], {"x": 1}, None)
    assert k == cache.cache_key(project, ["a"], {"x": 1}, None)
    assert k != cache.cache_key(project, ["b"], {"x": 1}, None)
    assert k != cache.cache_key(project, ["a"], {"x": 2}, None)
    assert k != cache.cache_key(project, ["a"], {"x": 1}, "deadbeef")


def test_key_sensitive_to_tracked_code_and_dirty_edits(project):
    root = project.root
    f = root / "library" / "m.py"
    f.write_text("a=1\n", encoding="utf-8")
    gitutil.commit(root, [f], "m", {})
    k1 = cache.cache_key(project, ["a"], {}, None)
    f.write_text("a=2\n", encoding="utf-8")  # uncommitted edit must change the key
    k2 = cache.cache_key(project, ["a"], {}, None)
    assert k1 != k2
    gitutil.commit(root, [f], "m2", {})
    assert cache.cache_key(project, ["a"], {}, None) != k1


def test_env_hash_prefers_uv_lock(project):
    (project.root / "uv.lock").write_bytes(b"lock")
    assert cache.env_hash(project) == hashlib.sha256(b"lock").hexdigest()


def test_lookup_needs_record_success_and_store_dir(project):
    assert cache.lookup(project, "k") is None
    cache.record(project, _meta("k"))
    assert cache.lookup(project, "k") is None  # no store dir
    (project.store_dir / "k").mkdir(parents=True)
    assert cache.lookup(project, "k").run_id == "R-1"
    cache.record(project, _meta("k", run_id="R-2"))
    assert cache.lookup(project, "k").run_id == "R-2"  # newest wins
    cache.record(project, _meta("k", exit_code=1, run_id="R-3"))
    assert cache.lookup(project, "k").run_id == "R-2"  # failures ignored


def test_scaffold_gitignores_cache_index_and_study_yaml_not_in_key(project):
    assert ".demon/cache/" in (project.root / ".gitignore").read_text().split()
    assert "studies/*/study.yaml" in project.config.cache_exclude
