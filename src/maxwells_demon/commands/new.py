from pathlib import Path

import typer

from maxwells_demon import new as creators
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    sub = typer.Typer(help="Create a study, claim, decision or review.", no_args_is_help=True)
    app.add_typer(sub, name="new")

    def _out(project: Project, path: Path) -> None:
        typer.echo(f"created {path.relative_to(project.root).as_posix()}")

    @sub.command("study")
    def study(slug: str, question: str = typer.Option(..., "--question")) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, creators.new_study(proj, slug, question))

    @sub.command("claim")
    def claim(statement: str) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, creators.new_claim(proj, statement))

    @sub.command("decision")
    def decision(slug: str) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, creators.new_decision(proj, slug))

    @sub.command("review")
    def review(target: str, level: str = typer.Option(..., "--level")) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, creators.new_review(proj, target, level))
