from pathlib import Path

import typer

from maxwells_demon import figures
from maxwells_demon.papers import PaperError, get_paper
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("figure")
    def figure(
        paper: str = typer.Argument(..., help="Paper slug (its folder under papers/)."),
        name: str | None = typer.Argument(None, help="Figure name; omit for every "
                                                     "non-schematic figure."),
    ) -> None:
        """Make a paper's figures from its declared runs and write provenance sidecars."""
        proj = Project.find(Path.cwd())
        try:
            rec = get_paper(proj, paper)
        except PaperError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        names = [name] if name is not None else [
            n for n in sorted(rec.model.figures) if not rec.model.figures[n].schematic]
        failed = False
        for n in names:
            try:
                out = figures.make_figure(proj, paper, n)
            except (figures.FigureError, PaperError) as e:
                typer.echo(f"error: {e}", err=True)
                failed = True
                continue
            typer.echo(f"wrote {out.relative_to(proj.root).as_posix()}")
        if failed:
            raise typer.Exit(1)
