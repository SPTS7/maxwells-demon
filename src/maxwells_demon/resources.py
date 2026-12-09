"""Shipped agents and skills, with project overrides from `.demon/agents` and `.demon/skills`."""
from pathlib import Path

from maxwells_demon.frontmatter import read_md
from maxwells_demon.model.agent import AgentDef
from maxwells_demon.model.skill import SkillDef
from maxwells_demon.project import Project


class ContentError(Exception):
    """An agent or skill file is unreadable or invalid; the message starts with its path."""


def data_dir() -> Path:
    return Path(__file__).parent / "data"


def _err(path: Path, e: Exception) -> ContentError:
    return ContentError(f"{path}: {' '.join(str(e).split())}")


def _meta(path: Path) -> tuple[dict, str]:
    try:
        meta, body = read_md(path)
    except Exception as e:
        raise _err(path, e) from e
    if not isinstance(meta, dict) or not meta:
        raise ContentError(f"{path}: front matter is missing or not a mapping")
    return dict(meta), body


def _check_name(path: Path, meta: dict, expected: str) -> None:
    if meta.get("name") != expected:
        raise ContentError(f"{path}: name {meta.get('name')!r} must equal {expected!r}")


def _load_agent(path: Path) -> AgentDef:
    meta, body = _meta(path)
    _check_name(path, meta, path.stem)
    try:
        return AgentDef.model_validate({**meta, "body": body})
    except Exception as e:
        raise _err(path, e) from e


def _load_skill(folder: Path) -> SkillDef:
    skill_md = folder / "SKILL.md"
    if not skill_md.is_file():
        raise ContentError(f"{skill_md}: missing")
    files: dict[str, str] = {}
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        try:
            files[p.relative_to(folder).as_posix()] = p.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise _err(p, e) from e
    meta, body = _meta(skill_md)
    _check_name(skill_md, meta, folder.name)
    try:
        return SkillDef.model_validate({**meta, "body": body, "files": files})
    except Exception as e:
        raise _err(skill_md, e) from e


def _layers(project: Project | None, kind: str) -> list[Path]:
    dirs = [data_dir() / kind]
    if project is not None:
        dirs.append(project.root / ".demon" / kind)
    return [d for d in dirs if d.is_dir()]


def load_agents(project: Project | None = None) -> dict[str, AgentDef]:
    out: dict[str, AgentDef] = {}
    for d in _layers(project, "agents"):
        for p in sorted(d.glob("*.md")):
            out[p.stem] = _load_agent(p)
    return dict(sorted(out.items()))


def load_skills(project: Project | None = None) -> dict[str, SkillDef]:
    out: dict[str, SkillDef] = {}
    for d in _layers(project, "skills"):
        for f in sorted(p for p in d.iterdir() if p.is_dir()):
            out[f.name] = _load_skill(f)
    return dict(sorted(out.items()))
