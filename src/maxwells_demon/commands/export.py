from pathlib import Path

import typer

from maxwells_demon.export import ExportError, export_paper
from maxwells_demon.papers import PaperError
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("export")
    def export(
        paper: str = typer.Argument(..., help="Paper slug (its folder under papers/)."),
        out: Path = typer.Option(..., "--out", help="Folder outside the project: empty, "
                                 "new, or a previous export of this paper."),
        include: list[str] = typer.Option([], "--include", help="Also export tracked "
                                          "files matching this glob (repeatable)."),
        allow_missing: bool = typer.Option(False, "--allow-missing-outputs",
                                           help="Export even if a large run output is "
                                           "not in the store; list it in EXPORT.json."),
    ) -> None:
        """Export a reviewed paper as a standalone folder pinned to the current commit."""
        proj = Project.find(Path.cwd())
        try:
            plan = export_paper(proj, paper, out, include, allow_missing)
        except (ExportError, PaperError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        man = plan.manifest
        typer.echo(f"exported {paper} at {man['source_commit'][:7]} to {out}: "
                   f"{len(man['files'])} files ({len(man['library'])} library modules)")
        for w in plan.warnings:
            typer.echo(f"warning: {w}")
        for m in plan.missing:
            typer.echo(f"missing: {m}")
        typer.echo("Not pushed; the companion repository is yours to commit.")
