from pathlib import Path

import typer

from maxwells_demon import sync
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project
from maxwells_demon.versioning import VersionError


def register(app: typer.Typer) -> None:
    @app.command("sync")
    def sync_cmd(
        dry_run: bool = typer.Option(False, "--dry-run", help="Show changes; write nothing."),
        no_commit: bool = typer.Option(
            False, "--no-commit",
            help="Write without committing; committing is left to you, including anything "
                 "a failed sync left uncommitted."),
    ) -> None:
        """Regenerate harness files (agents, skills, hooks, MCP, CI) from demon's content.

        With --no-commit, committing is left to you, including anything a failed sync
        left uncommitted (see git status)."""
        proj = Project.find(Path.cwd())
        try:
            plan = sync.build_plan(proj)
            if diff := plan.diff(proj):
                typer.echo(diff, nl=False)
            for path, reason in plan.skipped:
                typer.echo(f"skipped {path}: {reason}")
            for note in plan.notes:
                typer.echo(f"note: configure by hand: {note}")
            if dry_run:
                typer.echo("dry run: nothing written")
                return
            h = sync.apply(proj, plan, commit=not no_commit)
        except (sync.SyncError, VersionError, GitError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        except OSError as e:  # a partial sync is completed by the next run
            typer.echo(f"error: sync stopped partway ({e}); fix the cause and run demon sync "
                       "again to finish", err=True)
            raise typer.Exit(1)
        if h is not None:
            typer.echo(f"synced ({h[:7]})")
        elif no_commit and (plan.write or plan.delete):
            typer.echo("written; not committed")
        else:
            typer.echo("already in sync")
