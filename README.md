<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/lockup/maxwells-demon-lockup-on-dark.svg">
    <img src="assets/logo/lockup/maxwells-demon-lockup.svg" alt="maxwells-demon" width="480">
  </picture>
</p>

# maxwells-demon

A toolkit (`demon`) that enforces the scientific method in physics research: predictions are
locked before results, every tagged number in a paper is checked against its claim, and a human
signs off.

## Install

```bash
uv tool install git+https://github.com/SPTS7/maxwells-demon
# or: pip install git+https://github.com/SPTS7/maxwells-demon
```

Upgrade with `uv tool upgrade maxwells-demon`. From a local checkout: `uv tool install .`

## Life cycle

1. `demon init <name>` creates a project (git repo, pre-commit hook running `demon check --fast`).
2. Add a question (`Q-01`) to `PLAN.md`.
3. `demon new study <slug> --question Q-01` (commits the generated folder), then fill in
   `prereg.md` (hypothesis, predictions, falsification).
4. `demon lock S-001` commits `prereg.md` and `study.yaml` (the study scaffold was committed
   by `demon new study`; commit your own code and data as usual). The prereg hash is now the
   proof of precedence.
5. `demon run S-001 -- <cmd>` makes a confirmatory run (clean tree, cached, provenance recorded).
   Use `--exploratory` to look around; exploratory runs never confirm anything.
6. `demon new claim "<statement>"`; set its status, values and source (study and run), run
   `demon index`, and commit the claim.
7. `demon new review C-0001 --level L1` (refused while the claim has uncommitted changes);
   a reviewer fills in findings, marks it passed, and commits the review.
8. `demon approve C-0001` (a person, in a terminal) records sign-off. It is refused unless a
   passed review postdates the claim's last change, so any later edit needs a fresh review.
9. Quote numbers in papers as `1.23 [C-0001]`; `demon index` refreshes `claims/INDEX.md`.
10. `demon check` verifies it all. Editing a locked prediction is reported as `prereg-integrity`.

## Commands

| Command | Purpose |
|---|---|
| `demon init <name>` | Create a project in `./<name>` |
| `demon new study\|claim\|decision\|review` | Create a record |
| `demon lock <study> [--amendment F]` | Lock a preregistration or amendment |
| `demon run <study> [--exploratory] [--no-cache] -- <cmd>` | Run with provenance |
| `demon approve <ID>` | Human sign-off (interactive only) |
| `demon check [--fast]` | Run the deterministic rules; exit 1 on errors |
| `demon index` | Regenerate `claims/INDEX.md` |
| `demon status` | Active studies, pending approvals, open decisions |
| `demon save` | Rewrite `STATE.md`, append to the monthly log |

## Notes

- The run cache keys git-tracked files only: when a run reads git-ignored data, use `--no-cache`.
  Run outputs are kept by content hash in `.demon/store/objects/`; large ones are not committed.
- Provenance lives in commit trailers (`Demon-Lock`, `Demon-Run`, `Demon-Approved`): merge
  branches with merge commits (no squash or rebase merges) and use full-depth clones in CI.

## Logo

The mark and its variants (light/dark, monochrome, favicon, avatar, PNG sizes) are in
[`assets/logo/`](assets/logo/); [`assets/logo/README.md`](assets/logo/README.md) says which file to use at which size.

## Licence

[MIT](LICENSE). The logo is covered by the same licence; its wordmark uses JetBrains Mono
(SIL Open Font License), converted to outlines.
