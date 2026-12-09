---
name: derive
description: Use when a result is to be derived analytically, or an exact claim or a prediction rests on a derivation.
---
1. Write it in `studies/<sid>/derivation.md`, Markdown with plain-text maths (no LaTeX): the starting point (Hamiltonian, equation of motion, definition) with its source, then the assumptions as a numbered list (limits taken, terms dropped and why they are small, boundary conditions, conventions and units).
2. One numbered step per line of algebra. Each step names what it uses: an assumption by number, an identity, an earlier step. No step says "it can be shown".
3. Check every non-trivial step with SymPy: `python -c` with `sympy.simplify(lhs - rhs) == 0`, or a numeric spot check at random parameter values when simplify cannot decide. Note the check next to the step.
4. Check the dimension of every term in the result with `sanity-check`; terms that are added must agree.
5. Check at least two limits or special cases against known answers with `sanity-check`: zero coupling, one particle, high temperature, a previously derived case. Name the source of each known answer.
6. Where a code computes the same quantity, compare at one parameter point; a mismatch goes through `discrepancy`.
7. Commit, then record it with `claim`: status `exact`, `source.derivation: studies/<sid>/derivation.md`. An approximation is not `exact`: it backs a prediction, with its error stated as the order of the dropped terms.

Stop if a step cannot be checked or a limit fails: the derivation is wrong until that step is fixed.
