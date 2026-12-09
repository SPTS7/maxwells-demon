from pathlib import Path

import typer

from maxwells_demon import lock as locking
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("lock")
    def lock(
        study_id: str,
        amendment: Path | None = typer.Option(None, "--amendment", help="Amendment file to lock."),
        results_seen: bool = typer.Option(False, "--results-seen",
                                          help="Results were seen before this amendment."),
    ) -> None:
        """Lock a study's preregistration, or one of its amendments."""
        proj = Project.find(Path.cwd())
        try:
            if amendment is None:
                h = locking.lock_study(proj, study_id)
            else:
                h = locking.lock_amendment(proj, study_id, amendment, results_seen)
        except (locking.LockError, GitError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"locked {study_id}: {h}")
