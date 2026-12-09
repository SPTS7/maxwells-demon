import urllib.request
from datetime import date

import pytest

from maxwells_demon import __version__
from maxwells_demon.literature import fetch
from maxwells_demon.literature.fetch import FetchError, fetch_open_access
from maxwells_demon.literature.store import pdf_dir
from maxwells_demon.model.ref import Ref, RefIds

PDF = b"%PDF-1.5\nbody"


class Resp:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.body if n < 0 else self.body[:n]


class Opener:
    def __init__(self, body=PDF, fail=()):
        self.body, self.fail, self.calls = body, tuple(fail), []

    def __call__(self, req, timeout=None):
        self.calls.append((req, timeout))
        if self.fail and req.full_url.endswith(self.fail):
            raise OSError("boom")
        return Resp(self.body)


def _ref(arxiv="2101.00001", status="wanted"):
    ids = RefIds(arxiv=arxiv) if arxiv else RefIds()
    return Ref(title="T", authors=["A, B"], year=2021, ids=ids,
               url=None if arxiv else "https://example.org/x",
               status=status, added=date(2026, 1, 1))


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("real network touched")
    monkeypatch.setattr(urllib.request, "urlopen", boom)


@pytest.fixture
def on(project):
    project.config.auto_fetch_open_access = True
    pdf_dir(project).mkdir(parents=True, exist_ok=True)
    return project


def test_refused_when_flag_off_and_nothing_requested(project):
    op = Opener()
    with pytest.raises(FetchError, match="auto_fetch_open_access is off"):
        fetch_open_access(project, {"a2021x": _ref()}, opener=op, sleep=lambda s: None)
    assert op.calls == []


def test_unknown_key(on):
    with pytest.raises(FetchError):
        fetch_open_access(on, {}, ["nope2021x"], opener=Opener(), sleep=lambda s: None)


def test_fetches_wanted_arxiv_entry(on):
    op = Opener()
    out = fetch_open_access(on, {"a2021x": _ref()}, opener=op, sleep=lambda s: None)
    assert out == [("a2021x", "fetched")]
    assert (pdf_dir(on) / "a2021x.pdf").read_bytes() == PDF
    req, timeout = op.calls[0]
    assert req.full_url == "https://arxiv.org/pdf/2101.00001"
    assert req.get_header("User-agent") == f"maxwells-demon/{__version__}"
    assert timeout == 60
    assert not list(pdf_dir(on).glob("*.part"))


def test_html_response_rejected_and_no_file_left(on):
    out = fetch_open_access(on, {"a2021x": _ref()}, opener=Opener(b"<html>"),
                            sleep=lambda s: None)
    assert out == [("a2021x", "failed: not a PDF")]
    assert not list(pdf_dir(on).glob("a2021x*"))


def test_oversize_rejected(on, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 10)
    out = fetch_open_access(on, {"a2021x": _ref()}, opener=Opener(PDF + b"x" * 20),
                            sleep=lambda s: None)
    assert out[0][1].startswith("failed:")
    assert not list(pdf_dir(on).glob("a2021x*"))


def test_entry_without_arxiv_reported_not_requested(on):
    op = Opener()
    out = fetch_open_access(on, {"a2021x": _ref(arxiv=None)}, opener=op,
                            sleep=lambda s: None)
    assert out == [("a2021x", "no arXiv ID; ask the user")]
    assert op.calls == []


def test_existing_pdf_not_refetched(on):
    (pdf_dir(on) / "a2021x.pdf").write_bytes(b"mine")
    op = Opener()
    out = fetch_open_access(on, {"a2021x": _ref()}, opener=op, sleep=lambda s: None)
    assert out == [("a2021x", "already present")]
    assert op.calls == []
    assert (pdf_dir(on) / "a2021x.pdf").read_bytes() == b"mine"


def test_network_error_is_outcome_and_others_continue(on):
    refs = {"a2021x": _ref("2101.00001"), "b2021y": _ref("2101.00002")}
    out = fetch_open_access(on, refs, opener=Opener(fail=("2101.00001",)),
                            sleep=lambda s: None)
    assert out[0][1].startswith("failed:")
    assert out[1] == ("b2021y", "fetched")
    assert not list(pdf_dir(on).glob("a2021x*"))


def test_only_wanted_by_default_and_explicit_keys(on):
    refs = {"a2021x": _ref(status="have"), "b2021y": _ref("2101.00002")}
    out = fetch_open_access(on, refs, opener=Opener(), sleep=lambda s: None)
    assert out == [("b2021y", "fetched")]
    out = fetch_open_access(on, refs, ["a2021x"], opener=Opener(), sleep=lambda s: None)
    assert out == [("a2021x", "fetched")]


def test_sleeps_between_requests_only(on):
    refs = {k: _ref(f"2101.0000{i}")
            for i, k in enumerate(["a2021x", "b2021y", "c2021z"], 1)}
    naps = []
    fetch_open_access(on, refs, opener=Opener(), sleep=naps.append)
    assert naps == [fetch.DELAY_S, fetch.DELAY_S]


def test_defaults_resolved_at_call_time(on, monkeypatch):
    op = Opener()
    naps = []
    monkeypatch.setattr(urllib.request, "urlopen", op)
    monkeypatch.setattr(fetch.time, "sleep", naps.append)
    refs = {"a2021x": _ref("2101.00001"), "b2021y": _ref("2101.00002")}
    fetch_open_access(on, refs)
    assert len(op.calls) == 2 and naps == [fetch.DELAY_S]
