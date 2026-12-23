from typing import Literal

from pydantic import BaseModel, Field


class Budgets(BaseModel):
    agents_md_tokens: int = 2500
    state_lines: int = 60
    plan_lines: int = 300
    skill_tokens: int = 1500
    role_tokens: int = 1000
    summary_words: int = 600


class ReviewPolicy(BaseModel):
    # "paper": one independent review and one human approval per paper, covering the
    # studies and claims it lists. "each": every study and claim is reviewed and approved
    # on its own (demon <= 0.5; what a config without the key means).
    policy: Literal["paper", "each"] = "each"
    # Whether `demon lock` refuses a preregistration without a passed review.
    prereg: Literal["optional", "required"] = "optional"
    promotion_level: Literal["L1", "L2"] = "L1"
    external_level: Literal["L1", "L2"] = "L2"


class DemonConfig(BaseModel):
    toolkit_version: str
    setup: Literal["pending", "done"] = "pending"
    layout: int = 0  # number of the last applied migration; old configs load as 0
    budgets: Budgets = Field(default_factory=Budgets)
    review: ReviewPolicy = Field(default_factory=ReviewPolicy)
    require_signed_approvals: bool = False
    auto_fetch_open_access: bool = False
    store: str = ".demon/store"
    cache_exclude: list[str] = Field(default_factory=lambda: [
        "studies/*/runs/**", "studies/*/reviews/**", "log/**",
        "archive/**", "literature/**", "explore/**", "**/*.md", "studies/*/study.yaml", "papers/**"])
    large_file_bytes: int = 1_000_000
    harnesses: list[Literal["claude-code", "generic", "gemini-cli", "antigravity",
                            "opencode", "pi"]] = Field(default_factory=lambda: ["claude-code"])
