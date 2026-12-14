"""Begin an import: a branch, the adopt state and an empty mapping, in one commit."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.adopt import (ADOPT_DIR, BRANCH, MAPPING_FILE, STATE_FILE, AdoptError,
                                  save_adopt_state)
from maxwells_demon.frontmatter import write_yaml
from maxwells_demon.model.adopt import AdoptState
from maxwells_demon.project import Project
from maxwells_demon.scaffold import IDENTITY_ERROR, _has_identity, new_config

MAPPING_TEMPLATE = """\
# Import mapping. Every tracked file needs an entry; first entry whose `from` is the
# exact path wins, else the first whose glob matches. Check with: demon adopt status
version: 1
name: {name}
status_map: {{}}          # old status label -> exact|measured|open|refuted (unlisted -> open)
questions: []            # - {{id: Q-01, question: "...", status: open}}
pending: []              # - {{question: "Is S-002 exploratory?", assumed: "confirmatory"}}  (every assumption you made)
studies: []              # - {{id: S-001, slug: decay, question: Q-01, status: on-hold, mode: confirmatory, why: "one line"}}
                         #   status: on-hold|dropped|preregistered; mode: confirmatory|exploratory
batches: []
# - id: B1
#   title: ledger
#   entries:
#     - {{from: "notes/2025-01-decay/**", action: move, to: "studies/S-001-decay/notes/", reason: "..."}}
#     - {{from: "old/**", action: archive, reason: "..."}}
#     - {{from: "src/**", action: keep, reason: "..."}}
#     - from: LEDGER.md
#       action: split          # pieces become records; the original goes to archive/
#       reason: "..."
#       sections:              # repeated items, by heading regex (named groups fill the record)
#         - {{kind: claim, heading: '^### (?P<alias>\\d+\\.\\d+) \\[(?P<label>\\w+)\\] (?P<statement>.+)$', alias_prefix: "ledger "}}
#         - {{kind: log, heading: '^## (?P<date>\\d{{4}}-\\d{{2}}-\\d{{2}})'}}
#         - {{kind: decision, heading: '^## Decision (?P<date>\\S+): (?P<title>.+)$'}}
#         - {{kind: decision, unit: table-row, heading: '^## Decisions register', columns: {{title: Decision, date: Date}}}}
#         - {{kind: decision, unit: list-item, heading: '^## Decisions$', item: '(?P<date>\\d{{4}}-\\d{{2}}-\\d{{2}}): (?P<title>.+)'}}
#       parts:                 # single items, by line range (demon adopt outline <file>)
#         - {{kind: prereg, study: S-001, lines: [120, 164]}}
#         - {{kind: amendment, study: S-001, lines: [165, 180], results_seen: true}}   # true|false|ask (ask: the user must answer before approval)
#         - {{kind: note, to: "studies/S-001-decay/study.md", lines: [1, 20]}}
"""


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8")


def _preflight(root: Path) -> str:
    """Refuse unless the import can start safely; return the current branch."""
    if not root.is_dir():
        raise AdoptError(f"{root} is not a directory")
    top = _run(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise AdoptError(f"{root} is not inside a git repository; adopt works on one "
                         "(git init, commit your work, then try again)")
    if Path(top.stdout.strip()).resolve() != root.resolve():
        raise AdoptError(f"{root} is not the root of its git repository "
                         f"({top.stdout.strip()}); run adopt on the root")
    if _run(root, "rev-parse", "--verify", "-q", "HEAD^{commit}").returncode != 0:
        raise AdoptError("the repository has no commit yet; commit your work first")
    if _run(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        raise AdoptError("shallow clone: blame would credit the graft commit with old text. "
                         "Run git fetch --unshallow first")
    branch = _run(root, "branch", "--show-current").stdout.strip()
    if not branch:
        raise AdoptError("detached HEAD: switch to a branch first (git switch <branch>)")
    if not _has_identity(root):
        raise AdoptError(IDENTITY_ERROR)
    if (root / ".demon").exists() or _run(root, "ls-files", "--", ".demon").stdout.strip():
        raise AdoptError(f"{root} already has .demon/; it is a demon project (or an import "
                         "was started): nothing to adopt")
    if _run(root, "rev-parse", "--verify", "-q", f"refs/heads/{BRANCH}").returncode == 0:
        raise AdoptError(f"branch {BRANCH} already exists; finish or delete it "
                         f"(git branch -D {BRANCH}), then start again")
    dirty = gitutil.porcelain_paths(root)
    if dirty:
        shown = ", ".join(dirty[:10]) + (f" and {len(dirty) - 10} more" if len(dirty) > 10 else "")
        raise AdoptError(f"the working tree is not clean; commit or remove: {shown}")
    return branch


def _undo(root: Path, from_branch: str) -> None:
    """Back to the starting branch, with no import branch and no .demon/ left behind."""
    _run(root, "reset", "-q")
    shutil.rmtree(root / ".demon", ignore_errors=True)
    _run(root, "switch", "-q", from_branch)
    _run(root, "branch", "-D", BRANCH)


def start(path: Path) -> Project:
    root = Path(path)
    from_branch = _preflight(root)
    base = gitutil.head(root)
    created = _run(root, "switch", "-q", "-c", BRANCH)
    if created.returncode != 0:
        raise AdoptError(f"could not create branch {BRANCH}: {created.stderr.strip()}")
    try:
        config = new_config()
        (root / ADOPT_DIR).mkdir(parents=True)
        write_yaml(root / ".demon" / "config.yaml", config.model_dump())
        save_adopt_state(root, AdoptState(base=base, branch=BRANCH, from_branch=from_branch))
        (root / MAPPING_FILE).write_text(MAPPING_TEMPLATE.format(name=json.dumps(root.resolve().name)),
                                         encoding="utf-8", newline="\n")
        gitutil.commit(root, [Path(".demon/config.yaml"), Path(STATE_FILE), Path(MAPPING_FILE)],
                       "adopt: start", {"Demon-Adopt": "start"}, verify=False)
    except (gitutil.GitError, OSError, subprocess.SubprocessError) as e:
        _undo(root, from_branch)
        raise AdoptError(f"adopt start failed, nothing was changed: {e}") from e
    return Project(root.resolve(), config)
