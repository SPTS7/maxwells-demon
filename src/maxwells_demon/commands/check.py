from pathlib import Path

import typer

from maxwells_demon.checks import run_checks
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    @app.command("check")
    def check(fast: bool = typer.Option(False, "--fast", help="Run only fast rules."),
              full: bool = typer.Option(False, "--full", help="Print every finding "
                                        "instead of a capped summary.")) -> None:
        """Run deterministic project rules."""
        proj = Project.find(Path.cwd())
        findings = run_checks(proj, fast=fast, full=full)
        for f in findings:
            typer.echo(f"{f.level.upper()} {f.rule} {f.path}: {f.message}")
        errors = sum(f.level == "error" for f in findings)
        warnings = len(findings) - errors
        typer.echo(f"{errors} errors, {warnings} warnings")
        raise typer.Exit(1 if errors else 0)
