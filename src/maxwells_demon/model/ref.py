import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from maxwells_demon.model.agent import one_line

KEY_RE = r"^[a-z][a-z0-9]*\d{4}[a-z0-9]*$"

_DOI_PREFIXES = ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/",
                 "http://dx.doi.org/", "doi:")
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_NEW = re.compile(r"^\d{4}\.\d{4,5}$")
_ARXIV_OLD = re.compile(r"^[a-z-]+(\.[A-Z]{2})?/\d{7}$")
_WANTED_BY = re.compile(r"^(S-\d{3,}|C-\d{4,}|Q-\d{2}|papers/[a-z0-9-]+)$")


def norm_doi(s: str) -> str:
    v = s.strip()
    for p in _DOI_PREFIXES:
        if v.lower().startswith(p):
            v = v[len(p):]
            break
    v = v.strip().rstrip(".,;)").lower()
    if not _DOI_RE.match(v):
        raise ValueError(f"not a DOI: {s!r}")
    return v


def norm_arxiv(s: str) -> str:
    v = s.strip()
    v = re.sub(r"^arxiv:", "", v, flags=re.I)
    v = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", v)
    v = re.sub(r"\.pdf$", "", v)
    v = re.sub(r"v\d+$", "", v)
    if not (_ARXIV_NEW.match(v) or _ARXIV_OLD.match(v)):
        raise ValueError(f"not an arXiv ID: {s!r}")
    return v


class RefIds(BaseModel):
    doi: str | None = None
    arxiv: str | None = None

    @field_validator("doi", "arxiv", mode="before")
    @classmethod
    def _is_str(cls, v):
        if v is not None and not isinstance(v, str):
            raise ValueError("must be a string; quote it")
        return v

    @field_validator("doi")
    @classmethod
    def _doi(cls, v):
        return None if v is None else norm_doi(v)

    @field_validator("arxiv")
    @classmethod
    def _arxiv(cls, v):
        return None if v is None else norm_arxiv(v)


class Ref(BaseModel):
    title: str
    authors: list[str] = Field(min_length=1)
    year: int = Field(ge=1500, le=2100)
    venue: str | None = None
    kind: Literal["article", "book", "inproceedings", "incollection",
                  "thesis", "misc"] = "article"
    ids: RefIds = Field(default_factory=RefIds)
    url: str | None = None
    bib: dict[str, str] = {}
    status: Literal["wanted", "have", "summarized"] = "wanted"
    priority: Literal["high", "medium", "low"] = "medium"
    why: str = ""
    wanted_by: list[str] = []
    added: date

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return one_line(v)

    @field_validator("authors")
    @classmethod
    def _authors(cls, v):
        return [one_line(a) for a in v]

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        if v is not None and not re.match(r"^https?://\S", v):
            raise ValueError("must start with http:// or https://")
        return v

    @field_validator("bib", mode="before")
    @classmethod
    def _bib(cls, v):
        if isinstance(v, dict):
            return {str(k): str(x) for k, x in v.items()}
        return v

    @field_validator("wanted_by")
    @classmethod
    def _wanted_by(cls, v):
        for w in v:
            if not _WANTED_BY.match(w):
                raise ValueError(f"bad wanted_by entry {w!r}")
        return v

    @model_validator(mode="after")
    def _locator(self):
        if not (self.ids.doi or self.ids.arxiv or self.url):
            raise ValueError("needs at least one of ids.doi, ids.arxiv, url")
        return self
