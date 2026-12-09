import math

from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import rel


def tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def _lines(text: str) -> int:
    return len(text.splitlines())


@register("budgets")
def budgets(project) -> list[Finding]:
    b = project.config.budgets
    root = project.root
    items = [(root / "AGENTS.md", tokens, b.agents_md_tokens, "tokens"),
             (root / "STATE.md", _lines, b.state_lines, "lines"),
             (root / "PLAN.md", _lines, b.plan_lines, "lines")]
    items += [(p, tokens, b.skill_tokens, "tokens")
              for p in sorted((root / ".demon" / "skills").glob("*/SKILL.md"))]
    items += [(p, tokens, b.role_tokens, "tokens")
              for p in sorted((root / ".demon" / "agents").glob("*.md"))]
    out = []
    for path, measure, limit, unit in items:
        if not path.is_file():
            continue
        n = measure(path.read_text(encoding="utf-8"))
        if n > limit:
            out.append(Finding("error", "budgets", rel(project, path),
                               f"{n} {unit} exceeds budget of {limit}"))
    return out
