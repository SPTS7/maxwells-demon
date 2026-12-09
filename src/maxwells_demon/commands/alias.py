from pathlib import Path

import typer

from maxwells_demon import aliases
from maxwells_demon.checks.records import scan_ids
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("alias")
    def alias(old_id: str = typer.Argument(..., help="An ID from before the import.")) -> None:
        """Find the claim that carries an old ID as an alias."""
        proj = Project.find(Path.cwd())
        ids = aliases.alias_map(proj).get(aliases.norm(old_id), [])
        if len(ids) > 1:
            typer.echo(f"error: the alias '{old_id}' is on {', '.join(sorted(ids))}", err=True)
            raise typer.Exit(1)
        cid = aliases.resolve(proj, old_id)
        if cid is None:
            typer.echo(f"error: no claim has the alias '{old_id}'", err=True)
            raise typer.Exit(1)
        paths = scan_ids(proj).get(cid) or [f"claims/{cid}.md"]
        typer.echo(f"{cid}  {paths[0]}")
