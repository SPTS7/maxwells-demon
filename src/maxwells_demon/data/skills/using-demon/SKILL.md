---
name: using-demon
description: Use when the user asks for anything in this project — a question to test, a run, papers, a write-up, a status, a fix — to pick the skill or command.
---
The user speaks plainly; you pick the skill and run it. Load the named skill and follow it.

| The user says | You do |
|---|---|
| a new question or idea | `plan-update`, then `new-study` |
| "test whether …" | `new-study`, then `preregister` |
| "run it", "compute …" | `run-experiment` (delegate to `researcher`) |
| "is it done?", "where are we?" | `demon status`; answer from it |
| "what are the results?", "finish it" | `close-study` |
| "record this result", a claim | `claim` |
| papers, sources, the literature | `find-papers`, `literature-review`, `summarize-paper` |
| "I dropped PDFs in" | `demon refs`, then `demon refs --commit` |
| "write it up", a draft | `new-paper`, then `paper-writing` |
| make a plot/figure | `figure-style` |
| send, submit, publish | `export-paper` |
| "this number and that one disagree" | `discrepancy` |
| "can we trust the code?" | `validate-code` |
| a derivation, an exact result | `derive` |
| an existing repo to import | `demon adopt start <path>`, then open that folder and follow `adopt-project` |
| reconfigure the project | delegate to the `setup` role |
| harness changed or upgraded | `demon sync` |

Rules:
- Run every command yourself. The user never types demon commands, except `demon approve` and `demon adopt approve`: print the command as one line ready to paste.
- Never make the user choose a command or skill; that choice is yours.
- If a request is ambiguous, ask one plain-language question about the science, not about commands.
- After a step that changes project state, run `demon status` and end your reply with `Next:` and its first suggestion, in plain words.

Stop if no row fits: say so in one line and ask what outcome the user wants.
