from pathlib import Path

import typer

from maxwells_demon.index import (archive_files, archive_index_path, write_archive_index,
                                 write_claims_index)
from maxwells_demon.project import Project
from maxwells_demon.registry import write_registry
from maxwells_demon.state import save_state, status_text


def register(app: typer.Typer) -> None:
    @app.command("index")
    def index() -> None:
        """Regenerate claims/INDEX.md, library/REGISTRY.md and archive/INDEX.md."""
        proj = Project.find(Path.cwd())
        paths = [write_claims_index(proj), write_registry(proj)]
        if archive_files(proj) or archive_index_path(proj).exists():
            paths.append(write_archive_index(proj))
        for path in paths:
            typer.echo(f"wrote {path.relative_to(proj.root).as_posix()}")

    @app.command("status")
    def status() -> None:
        """Show active studies, pending approvals, open decisions and check counts."""
        typer.echo(status_text(Project.find(Path.cwd())))

    @app.command("save")
    def save() -> None:
        """Rewrite STATE.md and append to the monthly log (does not commit)."""
        proj = Project.find(Path.cwd())
        path = save_state(proj)
        typer.echo(f"wrote {path.relative_to(proj.root).as_posix()}")
        typer.echo("appended to log/ (fill in the entry); nothing committed")
