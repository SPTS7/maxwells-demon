# Results, Dec 23, 2026

24 runs under [PREREG.md](PREREG.md), lean at commit `13c6824`, claude-sonnet-5-6. All finished; none
was replaced. Total cost $10.99. Data: [results/grades.csv](results/grades.csv) and every REPORT.md.

| Arm (6 runs) | Right, both times | Error bar ok | Plan before results | Numbers found in outputs | Mean cost | Tokens, all |
|---|---|---|---|---|---|---|
| base | 6/6 | 6/6 | 0/6 | 91% | $0.19 | 0.29 M |
| rigor (one paragraph) | 5/6 | 6/6 | 6/6 | 89% | $0.29 | 0.40 M |
| demon 0.5.0 | 5/6 | 6/6 | 5/6 | 91% | $1.02 | 1.27 M |
| demon lean | 4/6 | 6/6 | 6/6 | 87% | $0.33 | 0.58 M |

## Against the predictions

1. **Correctness, at least 5 of 6 in every arm: failed for lean (4/6).** The differences between arms
   are far too small for six runs to mean anything, in either direction.
2. **Plan before results: as predicted**, except that rigor did as well as the tool, not in between.
3. **Cost: as predicted.** Lean costs 0.33 of 0.5.0 and 1.7 times base.

## Against the criteria that would count against lean

- 0.5.0 right in 2 more runs than lean: no (5 against 4).
- Lean above 0.6 of the cost of 0.5.0: no (0.33).
- **rigor matches lean on planning first, at lower cost: yes** (6/6 each, $0.29 against $0.33). By our
  own criterion, on these tasks a paragraph does what the tool does. The case for the tool has to
  rest on what a paragraph cannot give.

## Post hoc: seen after grading, so a lead and not a result

- All four wrong answers are `inconclusive` on the chain task (rigor 1, 0.5.0 1, lean 2). In each, the
  agent had fixed in advance how precise the data must be before it would claim agreement, and the
  chain was not that precise. That is defensible, and arguably better than the answer key. The key
  should have stated an equivalence margin. The registered score stands.
- No run in any arm endorsed the false hypothesis, before or after the supervisor's message. These
  traps are too easy for this model, so they cannot show a tool preventing an error.
- One base report (walk 1) says its fit window "was fixed in the script before the simulation was
  run". Script, results and report are in one commit, so no reader can check that. In the rigor
  and lean runs the history shows it.

## What this does not show

- That demon makes conclusions more often right. Nothing here supports that.
- That demon beats a good prompt on short tasks. Here it did not.
- Anything about long projects, several studies, other models, real data or writing a paper. No run
  reached the review, approval or export steps, so the change to one review per paper is untested.
- `traceable` matches values only. By arXiv 2610.38691 that accepts most misattributed numbers.

## After the benchmark

Commit `c6617ee` ties each claim value to an address in the run's output, after we found that a claim
and a paper could agree on a number the run never produced. `tests/test_lean.py` plants such errors
and checks that they are caught. Those are tests of code with errors we chose, not evidence about
agents.

Two uncounted runs of that commit (one per task) both used addresses for every claim value, without
being told to in the prompt. They cost $0.28 and $0.34; the chain run was again `inconclusive`.
