import sys
from pathlib import Path

import typer

import maxwells_demon

from maxwells_demon import migrate
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project
from maxwells_demon.sync import SyncError
from maxwells_demon import versioning
from maxwells_demon.versioning import VersionError


def _is_tty() -> bool:
    return sys.stdin.isatty()


def register(app: typer.Typer) -> None:
    @app.command("migrate")
    def migrate_cmd(
        dry_run: bool = typer.Option(False, "--dry-run", help="Show the plan; change nothing."),
        yes: bool = typer.Option(False, "--yes", help="Apply without asking."),
    ) -> None:
        """Bring a project made by an older demon up to this one: layout migrations, then sync."""
        proj = Project.find(Path.cwd())
        if (not versioning.layout_ahead(proj) and not migrate.pending(proj)
                and proj.config.toolkit_version == maxwells_demon.__version__):
            typer.echo("already up to date")
            return
        if not (yes or dry_run) and not _is_tty():
            typer.echo("error: not a terminal; pass --yes to apply", err=True)
            raise typer.Exit(1)
        asked = False

        def confirm(plan: str) -> bool:
            nonlocal asked
            typer.echo(plan, nl=False)
            if yes:
                return True
            asked = True
            return input("Apply? [y/N] ").strip().lower() in ("y", "yes")

        try:
            h = migrate.run(proj, dry_run=dry_run, confirm=confirm)
        except (migrate.MigrateError, VersionError, SyncError, GitError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        if h is not None:
            typer.echo(f"migrated ({h[:7]}); run demon check")
        elif dry_run:
            typer.echo(migrate.last_plan, nl=False)
            typer.echo("dry run; nothing changed")
        elif asked or migrate.last_plan:
            typer.echo("not applied")
        else:
            typer.echo("already up to date")
