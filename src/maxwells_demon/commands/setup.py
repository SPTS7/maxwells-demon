import re
from pathlib import Path

import typer

from maxwells_demon import gitutil
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.project import Project
from maxwells_demon.transitions import _check_errors

PLACEHOLDER = "Not set up yet — run the setup-project skill."
HEADING = "## This project"
QUESTION_ROW = re.compile(r"^\|\s*Q-\d{2}\s*\|", re.M)


def _fail(msg: str) -> None:
    typer.echo(f"error: {msg}", err=True)
    raise typer.Exit(1)


def _project_section(text: str) -> str:
    lines = text.splitlines()
    if HEADING not in lines:
        return PLACEHOLDER  # a missing section counts as not set up
    rest = lines[lines.index(HEADING) + 1:]
    end = next((i for i, ln in enumerate(rest) if ln.startswith("## ")), len(rest))
    return "\n".join(rest[:end])


def register(app: typer.Typer) -> None:
    setup = typer.Typer(help="Project setup.", no_args_is_help=True)
    app.add_typer(setup, name="setup")

    @setup.command("done")
    def done() -> None:
        """Mark setup finished (needs a filled '## This project' and a Q-nn question row)."""
        proj = Project.find(Path.cwd())
        if proj.config.setup == "done":
            typer.echo("setup already done")
            return
        agents = proj.root / "AGENTS.md"
        plan = proj.root / "PLAN.md"
        problems = []
        if not agents.is_file() or PLACEHOLDER in _project_section(
                agents.read_text(encoding="utf-8")):
            problems.append("AGENTS.md '## This project' is still the placeholder")
        if not plan.is_file() or not QUESTION_ROW.search(plan.read_text(encoding="utf-8")):
            problems.append("PLAN.md has no Q-nn question row")
        if problems:
            _fail("setup is not finished: " + "; ".join(problems)
                  + " (run the setup-project skill)")
        cfg = proj.root / ".demon" / "config.yaml"
        if gitutil.git(proj.root, "status", "--porcelain", "--", str(cfg)):
            _fail(".demon/config.yaml has uncommitted changes; commit them first "
                  "(the setup-project skill commits its drafts before this step)")
        original = cfg.read_bytes()
        data = read_yaml(cfg)
        data["setup"] = "done"
        write_yaml(cfg, data)
        try:
            errors = _check_errors(proj)
        except BaseException:
            cfg.write_bytes(original)
            raise
        if errors:
            cfg.write_bytes(original)
            _fail("`demon check --fast` fails; fix these first, nothing changed:\n"
                  + "\n".join(errors))
        try:
            # Preflighted above and only demon's own file: skip the hook.
            gitutil.commit(proj.root, [cfg], "chore: setup done", {"Demon-Setup": "done"},
                           verify=False)
        except gitutil.GitError as e:
            cfg.write_bytes(original)
            try:
                gitutil.git(proj.root, "reset", "-q", "--", str(cfg))
            except gitutil.GitError:
                pass
            _fail(f"setup-done commit failed, nothing changed: {e}")
        typer.echo("setup done")
