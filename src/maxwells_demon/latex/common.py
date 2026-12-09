"""Shared pieces of the LaTeX converter: problems and the label grammar."""
import re
from dataclasses import dataclass

LABEL = re.compile(r"(eq|fig|tab):[a-z0-9][a-z0-9_-]*")


@dataclass(frozen=True, order=True)
class Problem:
    """A `file:line` finding; `file` is posix and relative to `manuscript/`, `line` 1-based."""

    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"
