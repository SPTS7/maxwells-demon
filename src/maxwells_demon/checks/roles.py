"""Slow check: record-changing commits should say who made them (`Demon-Role:`)."""
from maxwells_demon import resources
from maxwells_demon.checks import Finding, register
from maxwells_demon.gitutil import GitError, git
from maxwells_demon.model.agent import ROLES

WINDOW = 50
RECORD_PATHS = ("claims", "papers", "literature", "studies", ":(exclude,glob)studies/*/runs/**")
SHOW = 5


def _fold(items: list[str]) -> str:
    shown = ", ".join(items[:SHOW])
    return shown + (f" and {len(items) - SHOW} more" if len(items) > SHOW else "")


@register("role-trailer", fast=False)
def role_trailer(project) -> list[Finding]:
    if project.config.review.policy == "paper":
        return []  # one agent does the work; each review says who wrote it
    try:
        out = git(project.root, "log", f"-n{WINDOW}", "--no-merges",
                  "--format=%x1e%h%x1f%(trailers:only,unfold)", "--", *RECORD_PATHS)
    except GitError:  # no commits yet
        return []
    known = set(ROLES) | {"pi"} | set(resources.load_agents(project))
    missing: list[str] = []
    unknown: list[tuple[str, str]] = []
    for rec in out.split("\x1e"):
        if not rec.strip():
            continue
        short, _, block = rec.partition("\x1f")
        short = short.strip()
        roles, tool = [], False
        for line in block.splitlines():
            key, _, val = line.partition(":")
            if key.strip() == "Demon-Role":
                roles.append(val.strip())
            elif key.strip().startswith("Demon-"):
                tool = True
        if tool:
            continue
        if not roles:
            missing.append(short)
        elif roles[0] not in known:
            unknown.append((short, roles[0]))
    findings = []
    if missing:
        findings.append(Finding(
            "warning", "role-trailer", "",
            f"{len(missing)} commits change the record without a Demon-Role trailer: "
            + _fold(missing) + " (git reads trailers only in the last paragraph: put all "
            "trailers in one block at the end, no blank line between them)"))
    if unknown:
        msgs = [f"unknown Demon-Role '{v}' in {h}" for h, v in unknown]
        extra = f" and {len(msgs) - SHOW} more" if len(msgs) > SHOW else ""
        findings.append(Finding("warning", "role-trailer", "",
                                "; ".join(msgs[:SHOW]) + extra))
    return findings
