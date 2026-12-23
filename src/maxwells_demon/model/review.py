from typing import Literal

from pydantic import BaseModel, model_validator


class Findings(BaseModel):
    fatal: int = 0
    major: int = 0
    minor: int = 0
    nit: int = 0


class Review(BaseModel):
    id: str
    target: str
    level: Literal["L1", "L2"]
    reviewer: str
    by: Literal["person", "model", "unspecified"] = "unspecified"  # records before 0.6
    follows: str | None = None  # the review this one continues (only the changes since)
    reviewed_commit: str
    findings: Findings = Findings()
    result: Literal["passed", "blocked"]

    @model_validator(mode="after")
    def _passed_needs_no_fatal(self) -> "Review":
        if self.result == "passed" and self.findings.fatal != 0:
            raise ValueError("a review with fatal findings cannot be 'passed'")
        return self
