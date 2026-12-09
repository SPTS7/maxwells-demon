"""The demon-managed block of AGENTS.md: rendered, and replaced without touching anything else."""
from maxwells_demon.resources import data_dir

START = "<!-- demon:managed start -->"
END = "<!-- demon:managed end -->"


class ManagedError(Exception):
    """AGENTS.md markers are missing, duplicated or out of order."""


def render_block(skill_names: list[str], skills_dir: str | None) -> str:
    block = (data_dir() / "agents_block.md").read_text(encoding="utf-8").rstrip("\n")
    if skills_dir is not None and skill_names:
        block += (f"\nSkills (load on demand): {skills_dir}/<name>/SKILL.md — "
                  f"{', '.join(skill_names)}")
    return block


def replace_block(text: str, block: str) -> str:
    if text.count(START) != 1 or text.count(END) != 1:
        raise ManagedError(f"expected exactly one {START} and one {END} in AGENTS.md")
    s, e = text.index(START), text.index(END)
    if e < s:
        raise ManagedError(f"{END} comes before {START} in AGENTS.md")
    return text[:s + len(START)] + "\n" + block.strip("\n") + "\n" + text[e:]
