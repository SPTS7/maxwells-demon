from pathlib import Path

import typer

from maxwells_demon import runs
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("run")
    def run(
        study_id: str = typer.Argument(None, help="Study to run."),
        command: list[str] = typer.Argument(None, help="Command to run, after `--`."),
        exploratory: bool = typer.Option(False, "--exploratory",
                                         help="Exploratory run: dirty tree allowed, never confirms."),
        explore: bool = typer.Option(False, "--explore",
                                     help="Record a run outside any study (no lock, dirty "
                                          "tree allowed); it never backs a claim."),
        no_cache: bool = typer.Option(False, "--no-cache", help="Ignore the run cache."),
        verify: str = typer.Option(None, "--verify", metavar="RUN_ID",
                                   help="Re-run a recorded run's command at the commit it used "
                                        "(in a temporary worktree) and compare output "
                                        "hashes; records nothing, leaves your tree alone."),
    ) -> None:
        """Run a command for a study, recording provenance and using the cache."""
        proj = Project.find(Path.cwd())
        if verify is not None:
            if exploratory or explore or no_cache or study_id or command:
                typer.echo("error: --verify takes only a run ID; it cannot be combined with "
                           "--exploratory, --no-cache, a study or a command after `--`",
                           err=True)
                raise typer.Exit(1)
            try:
                res = runs.verify_run(proj, verify)
            except runs.RunError as e:
                typer.echo(f"error: {e}", err=True)
                raise typer.Exit(1)
            for note in res.notes:
                typer.echo(f"note: {note}")
            for st, path in res.lines:
                typer.echo(f"{st} {path}")
            n_ok = sum(1 for st, _ in res.lines if st == "ok")
            if res.reproduces:
                typer.echo(f"{res.run_id} reproduces: {n_ok}/{len(res.lines)} outputs identical")
                return
            why = [f"command exited with status {res.exit_code}"] if res.exit_code else []
            for st in ("differs", "missing", "extra"):
                k = sum(1 for s, _ in res.lines if s == st)
                if k:
                    why.append(f"{k} {st}")
            typer.echo(f"{res.run_id} does not reproduce: {', '.join(why)}")
            raise typer.Exit(1)
        if explore:
            if exploratory or no_cache:
                typer.echo("error: --explore takes only a command after `--`", err=True)
                raise typer.Exit(2)
            try:
                meta = runs.explore(proj, [a for a in (study_id, *(command or [])) if a])
            except (runs.RunError, GitError) as e:
                typer.echo(f"error: {e}", err=True)
                raise typer.Exit(1)
            typer.echo(f"run {meta.run_id} (exploratory): explore/{meta.run_id}/")
            return
        if not study_id or not command:
            typer.echo("error: usage: demon run <study> [options] -- <command>  "
                       "(or demon run --explore -- <command>, or demon run --verify <run_id>)", err=True)
            raise typer.Exit(2)
        try:
            meta = runs.run_study(proj, study_id, command, exploratory, no_cache)
        except runs.RunError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"run {meta.run_id} ({meta.mode})")
