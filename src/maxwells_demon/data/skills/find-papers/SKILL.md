---
name: find-papers
description: Use when a study or question needs sources, or a paper is mentioned that the project does not have.
needs:
  literature-search: "web search, the arXiv API, Semantic Scholar or Crossref"
---
1. Look first in `literature/summaries/INDEX.md` and `literature/WANTED.md`; `demon refs add` refuses a known paper and names its key.
2. Search with a `literature-search` server if one is configured, else the fallback.
3. For each relevant paper: `demon refs add --title … --author "Family, Given" … --year … --why … --wanted-by <id> --priority <low|medium|high>`. Take every bibliographic detail from the record you found, never from memory. The command makes the key; if it refuses a known paper, run `demon refs want <key> --by <id>`.
4. A high-priority paper may get an abstract-only summary now (the librarian's `summarize-paper`).
5. Run `demon refs`; tell the user how many papers wait in `literature/WANTED.md`.
6. Commit with `--trailer "Demon-Role: <your role>"`.

Stop if you are about to download a paper: the user fetches them; `demon refs fetch` is the only other way and it refuses unless the project allows it.
