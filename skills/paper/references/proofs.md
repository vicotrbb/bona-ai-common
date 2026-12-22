# Proofs

## Pick the tool for the claim

| Claim | Use | It does not show |
|---|---|---|
| Protocol, concurrency, recovery | TLA+ with TLC or Apalache, or Quint | Anything past the checked size, without an inductive invariant |
| An implementation is correct | Dafny, or Verus for Rust | That the specification is right |
| No panic or overflow in Rust | Kani | Beyond the bound |
| Finite combinatorial fact | SAT or SMT with a checkable certificate | The general case |
| Complexity, approximation or convergence bound | Numbered informal proof, Lean for the riskiest lemma | |
| A theorem others will cite | Lean 4 with Mathlib or CSLib | That the statement is the one you meant |

## 1. Try to break it

Enumerate small cases with a slow, obviously correct checker, then random and extreme cases, then a solver. Use exact
arithmetic, and recheck a counterexample in a separate script. In Lean, `plausible` hunts for one. Log the range in
`REFUTATION.md`. "No counterexample up to N" supports a conjecture and nothing more.

OEIS and remote lemma search send your statement to someone else's server. Ask first if it is unpublished.

## 2. Freeze the statement

This is where most formal papers go wrong: the proof is valid and the statement is not the paper's. Fill in `STATEMENTS.md`:

- **Every clause** of the sentence matched to the formal type. Every hypothesis marked stated, implied, encoding only or
  added. An added hypothesis goes into the paper's sentence.
- **Not vacuous:** a Lean `example` that meets all the hypotheses at once. Test lemmas for each new definition, one
  of them negative.
- **Read back:** start one fresh agent with only the formal statement and its definitions, and ask what it says in
  plain English. Compare that with the sentence yourself.
- For a formal statement, write it first with `sorry`, add the claim to `claims.toml`, and copy the type that
  `paper.py lean` prints.

Then the person reads the statement and its definitions, and signs the plan.

## 3. Prove it

Try directly first, compiling after each small edit. Only when stuck, write an informal outline, turn it into named lemmas
with `sorry`, reject any lemma that is false or no easier than the goal, and send independent lemmas to parallel agents. Keep
notes on what failed. When the budget is spent, the outcome is `not-solved` or `partial`.

Use the `lean` or `writing-lean-proofs` skills if they are installed, and
[lean-lsp-mcp](https://github.com/oOo0oOo/lean-lsp-mcp) for goals and lemma search.

**Without a proof assistant:** number the steps, and have each name the steps, assumptions or cited theorem it rests on.
Copy each cited theorem's exact statement and check its hypotheses here. Give each step to a fresh reader who sees only
the statement, that step and what it uses, and answers verified, flawed or open. One open step blocks. Test every
inequality numerically. Then a person checks it and is named in `checked_by`. Language models approve wrong
proofs often enough that their approval never earns the word "proved".

## 4. Check it

`paper.py check proofs` builds the project, and fails unless each theorem rests only on `propext`,
`Classical.choice` and `Quot.sound`, and its type is in `STATEMENTS.md`. Facts to know:

- `native_decide` leaves an axiom ending in `_native...` since Lean 4.29. `Lean.ofReduceBool` and
  `Lean.trustCompiler` are gone since 4.35, so an old search for those names finds nothing. Try `decide +kernel`.
- **Use Lean 4.35 or later.** Kernel bugs that accepted proofs of `False` were found and fixed in the summer of 2026.
- `lean4checker` and `comparator` are archived. They are now `leanchecker` (4.28) and `lake check` and
  `lake comparator` (4.35).
- `#print axioms` can be fooled, and the type check does not see a changed *definition*. Before the paper says "formally
  verified", run `lake comparator --paranoid` against a trusted statement file. Its sandbox needs Linux, so use CI.
  This skill does not run it. Until then write "checked by Lean, resting only on the standard axioms".

## 5. Say it in the paper

A table with each numbered claim, its Lean name, a link with the commit hash, and its status: formal, partly formal or
informal. State the toolchain, the Mathlib commit, the axioms, every difference between prose and formal statement, and
what is not formalized. Commit `lean-toolchain` and `lake-manifest.json`. Disclose AI use for the text and the proofs
separately.
