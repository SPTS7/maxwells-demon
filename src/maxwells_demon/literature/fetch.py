"""Opt-in download of open-access arXiv PDFs. Never touches refs.yaml."""
import os
import time
import urllib.request

from maxwells_demon import __version__
from maxwells_demon.literature.store import pdf_dir
from maxwells_demon.model.ref import Ref
from maxwells_demon.project import Project

MAX_BYTES = 50_000_000
DELAY_S = 3.0


class FetchError(Exception):
    """Fetching is refused or the request is malformed."""


def _download(url: str, dest, opener, max_bytes: int) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": f"maxwells-demon/{__version__}"})
    part = dest.with_name(dest.name + ".part")
    try:
        with opener(req, timeout=60) as resp:
            data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"larger than {max_bytes} bytes")
        if not data.startswith(b"%PDF-"):
            raise ValueError("not a PDF")
        part.write_bytes(data)
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)


def fetch_open_access(project: Project, refs: dict[str, Ref], keys: list[str] | None = None,
                      opener=None, sleep=None) -> list[tuple[str, str]]:
    if not project.config.auto_fetch_open_access:
        raise FetchError("auto_fetch_open_access is off in .demon/config.yaml; "
                         "the user downloads papers (see literature/WANTED.md)")
    opener = opener or urllib.request.urlopen
    sleep = sleep or time.sleep
    if keys:
        unknown = [k for k in keys if k not in refs]
        if unknown:
            raise FetchError(f"unknown reference key: {', '.join(unknown)}")
        candidates = list(keys)
    else:
        candidates = [k for k, r in refs.items() if r.status == "wanted"]
    folder = pdf_dir(project)
    out: list[tuple[str, str]] = []
    requested = False
    for key in candidates:
        arxiv = refs[key].ids.arxiv
        dest = folder / f"{key}.pdf"
        if dest.exists():
            out.append((key, "already present"))
            continue
        if not arxiv:
            out.append((key, "no arXiv ID; ask the user"))
            continue
        if requested:
            sleep(DELAY_S)
        requested = True
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _download(f"https://arxiv.org/pdf/{arxiv}", dest, opener, MAX_BYTES)
            out.append((key, "fetched"))
        except Exception as e:  # network and file errors are outcomes
            out.append((key, f"failed: {e}"))
    return out
