import sys

import typer

from maxwells_demon import hooks


def _write(stream, text: str) -> None:
    """Write UTF-8 whatever the console encoding (a Windows cp1252 stdout must not crash)."""
    if not text:
        return
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        buf.write(text.encode("utf-8"))
        buf.flush()
    else:
        stream.write(text)
        stream.flush()


def register(app: typer.Typer) -> None:
    @app.command("hook", hidden=True)
    def hook(event: str = typer.Argument("", metavar="session-start|pre-tool-use|stop")) -> None:
        """Claude Code hook entry point (reads the hook JSON on stdin)."""
        try:
            raw = sys.stdin.read()
        except Exception:  # unreadable stdin is "no payload", never a failure
            raw = ""
        code, out, err = hooks.dispatch(event, raw)
        try:
            _write(sys.stdout, out)
            _write(sys.stderr, err)
        except Exception:  # a closed pipe must not turn into a traceback (exit 1)
            pass
        raise typer.Exit(code)
