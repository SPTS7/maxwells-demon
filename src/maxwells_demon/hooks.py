"""Claude Code hook runtime behind `demon hook session-start|pre-tool-use|stop`.

Each handler takes the parsed stdin JSON and returns (exit_code, stdout, stderr).
Exit 2 blocks (PreToolUse, Stop); any other failure must exit 0 silently, because a
hook that misfires blocks every tool call. `dispatch` enforces that.
"""
import json
import os
import re
import traceback
from datetime import datetime, timezone
from pathlib import Path

from maxwells_demon.checks import run_checks
from maxwells_demon.checks.records import study_dirs
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.lock import _AMENDMENT_NAME
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.adopt import STATE_FILE as ADOPT_STATE
from maxwells_demon.project import NotAProject, Project
from maxwells_demon.state import check_counts, checks_line, status_text

SETUP_PENDING = ("Setup pending: before any other work, follow setup.md of the demon skill "
                 "in this conversation (it interviews the user; do not delegate it).")
ADOPT_PENDING = ("Import in progress: before any other work, follow `demon adopt guide` "
                 "yourself in this conversation (do not delegate it).")
CONTEXT_LIMIT = 6000
TRUNCATED = "… truncated; read STATE.md"
NEXT_CHARS = 100
EDIT_TOOLS = ("Edit", "Write", "MultiEdit")
LOCKED_MSG = ("prereg.md of {sid} is locked. Write an amendment in amendments/A-nn-YYYY-MM-DD.md "
              "and lock it: demon lock {sid} --amendment <file>")
_WS = r"""(?:\s|\\\r?\n)"""  # whitespace, or a shell line continuation
APPROVE_RE = re.compile(
    rf"""(?:^|[\s;&|(/\\'"])demon(?:\.exe)?['"]?{_WS}+(?:-\S+{_WS}+)*(?:['"]?adopt['"]?{_WS}+)?['"]?approve\b"""
    rf"""|maxwells_demon\S*{_WS}+(?:['"]?adopt['"]?{_WS}+)?['"]?approve\b""", re.IGNORECASE)
APPROVE_MSG = ("demon approve is for the user only. Tell the user to run it in their own terminal. "
               "(This check matches the text of the command, so it also stops a command that only "
               "mentions it, such as an echo; rephrase that one.)")
TRAILER_RE = re.compile(r"demon-approve[dr]|demon-adopt\s*[:=]\s*approved", re.IGNORECASE)
TRAILER_MSG = ("Demon-Approved / Demon-Approver trailers are written only by demon approve, and "
               "Demon-Adopt: approved only by demon adopt approve; both are for the user only. "
               "Tell the user to run it in their own terminal. "
               "(This check matches the text of the command; to list approvals use "
               "git log --grep='^approve: '.)")
STOP_HEAD ="demon check --fast fails; fix before stopping:"
STOP_LINES = 20
# Case-insensitive: on Windows `a-01-….md` is the same file as the locked `A-01-….md`.
_AMENDMENT_NAME_I = re.compile(_AMENDMENT_NAME.pattern, re.IGNORECASE)


def _cwd(payload: dict) -> Path:
    cwd = payload.get("cwd")
    return Path(cwd) if isinstance(cwd, str) and cwd else Path.cwd()


def _project(payload: dict, project: Project | None) -> Project:
    return project if project is not None else Project.find(_cwd(payload))


def _one_line(text: str) -> str:
    """At most NEXT_CHARS characters (about 25 tokens)."""
    return text if len(text) <= NEXT_CHARS else text[:NEXT_CHARS - 1] + "…"


def session_start(payload: dict, project: Project | None = None) -> tuple[int, str, str]:
    proj = _project(payload, project)
    parts = []
    if proj.config.setup == "pending":
        importing = (proj.root / ADOPT_STATE).is_file()
        parts.append(ADOPT_PENDING if importing else SETUP_PENDING)
    state = proj.root / "STATE.md"
    if state.is_file():  # STATE.md already lists studies, approvals and decisions
        from maxwells_demon.literature.refresh import status_line
        from maxwells_demon.nextsteps import next_steps
        counts = check_counts(proj)
        parts.append(checks_line(proj, counts))
        if (lit := status_line(proj)) is not None:
            parts.append(lit)
        if steps := next_steps(proj, errors=counts[0]):
            parts.append(_one_line(f"Next: {steps[0]}"))
        parts += ["",
                  state.read_text(encoding="utf-8", errors="replace").rstrip("\n")]
    else:
        parts.append(status_text(proj, setup_step=False))  # SETUP_PENDING / ADOPT_PENDING said it
    out = "\n".join(parts) + "\n"
    if len(out) > CONTEXT_LIMIT:
        keep = out[:CONTEXT_LIMIT - len(TRUNCATED) - 2]
        out = keep[:keep.rfind("\n") + 1 or len(keep)].rstrip("\n") + "\n" + TRUNCATED + "\n"
    return 0, out, ""


def _norm(p: Path) -> str:
    return os.path.normcase(str(p.resolve()))


def _target(payload: dict, raw: str) -> Path:
    p = (Path(raw.replace("\\", "/")) if os.sep == "/" else Path(raw)).expanduser()
    return p if p.is_absolute() else _cwd(payload) / p


def _locked_by(proj: Project, target: Path) -> str | None:
    """The study ID whose locked prereg.md or locked amendment `target` is, else None."""
    t = _norm(target)
    for sid, sdir in study_dirs(proj).items():
        try:
            meta = StudyMeta.model_validate(read_yaml(sdir / "study.yaml"))
        except Exception:  # unreadable study.yaml: `demon check` reports it, not the hook
            continue
        if meta.lock_hash is None:
            continue
        if t == _norm(sdir / "prereg.md"):
            return sid
        m = _AMENDMENT_NAME_I.match(target.name)
        if (m and m.group(1).upper() in {a.id.upper() for a in meta.amendments}
                and _norm(target.parent) == _norm(sdir / "amendments")):
            return sid
    return None


def pre_tool_use(payload: dict, project: Project | None = None) -> tuple[int, str, str]:
    tool = payload.get("tool_name")
    tin = payload.get("tool_input")
    if not isinstance(tin, dict):
        return 0, "", ""
    if tool in ("Bash", "PowerShell"):
        cmd = tin.get("command")
        if isinstance(cmd, str) and APPROVE_RE.search(cmd):
            return 2, "", APPROVE_MSG + "\n"
        if isinstance(cmd, str) and TRAILER_RE.search(cmd):
            return 2, "", TRAILER_MSG + "\n"
        return 0, "", ""
    if tool in EDIT_TOOLS:
        raw = tin.get("file_path")
        if not isinstance(raw, str) or not raw:
            return 0, "", ""
        sid = _locked_by(_project(payload, project), _target(payload, raw))
        if sid:
            return 2, "", LOCKED_MSG.format(sid=sid) + "\n"
    return 0, "", ""


def stop(payload: dict, project: Project | None = None) -> tuple[int, str, str]:
    if payload.get("stop_hook_active"):
        return 0, "", ""
    errors = [f for f in run_checks(_project(payload, project), fast=True) if f.level == "error"]
    if not errors:
        return 0, "", ""
    lines = [STOP_HEAD]
    lines += [f"{f.level.upper()} {f.rule} {f.path}: {f.message}" for f in errors[:STOP_LINES]]
    if len(errors) > STOP_LINES:
        lines.append(f"… and {len(errors) - STOP_LINES} more (demon check --fast)")
    return 2, "", "\n".join(lines) + "\n"


HANDLERS = {"session-start": session_start, "pre-tool-use": pre_tool_use, "stop": stop}
ERROR_LOG = "hook-errors.log"


def _log_error(event: str, project: Project | None, cwd: Path | None) -> None:
    """Append the exception being handled to the store's hook log. Silent on any failure,
    and writes nothing outside a demon project."""
    try:
        if project is not None:
            store = project.store_dir
        else:  # the project did not load (broken config): the default store
            start = (cwd or Path.cwd()).resolve()
            root = next(d for d in [start, *start.parents]
                        if (d / ".demon" / "config.yaml").is_file())
            store = root / ".demon" / "store"
        store.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with (store / ERROR_LOG).open("a", encoding="utf-8", errors="replace") as f:
            f.write(f"{stamp} {event}\n{traceback.format_exc()}\n")
    except BaseException:  # noqa: BLE001 - logging must never break a hook
        pass


def dispatch(event: str, raw_stdin: str) -> tuple[int, str, str]:
    """Run one hook. Never raises: any failure (not a project, broken config, git, a bug)
    is (0, "", "") so a broken hook cannot block the session. Failures are logged."""
    project = cwd = None
    try:
        handler = HANDLERS.get(event)
        if handler is None:
            return 0, "", ""
        if raw_stdin.strip():
            try:
                payload = json.loads(raw_stdin)
            except ValueError:
                return 0, "", ""
            if not isinstance(payload, dict):
                return 0, "", ""  # not a hook payload: never guess (Review Focus 1)
        elif event == "stop":
            return 0, "", ""  # no stop_hook_active to read: never risk a Stop loop
        else:
            payload = {}
        if "cwd" in payload and not isinstance(payload["cwd"], str):
            payload.pop("cwd")
        cwd = _cwd(payload)
        project = Project.find(cwd)
        return handler(payload, project)
    except NotAProject:
        return 0, "", ""
    except BaseException:  # noqa: BLE001 - deliberately everything, SystemExit included
        _log_error(event, project, cwd)
        return 0, "", ""
