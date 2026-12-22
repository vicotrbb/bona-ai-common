---
name: paper
description: Use whenever the user wants to research, plan, run, prove, write, check or submit a scientific paper - literature surveys and prior art, experiments and benchmarks meant for publication, theorems and Lean formalization, claims and statistics, BibTeX and citation checks, IEEE LaTeX, peer-review style critique, AI-use disclosure and submission rules
argument-hint: "[research question, or path to a paper repository]"
---

Take a question to a paper whose every claim can be traced. $ARGUMENTS

You own the thinking, the experiments and the writing. Agents read and check. Scripts keep the
records. A person signs four times. `paper.py` below means
`python3 "${CLAUDE_SKILL_DIR}/scripts/paper.py"`.

**Start every session with `paper.py status`.** It rebuilds the picture from disk and names the next
step. With no repository yet, start at phase 1. For a single job (check this bibliography, review
this draft) use the one command or workflow that does it, and skip the phases.

## Rules that hold in every phase

1. **Only a person signs or waives.** Ask with AskUserQuestion, show what is being approved, and run
   `paper.py sign` or add a `[[waiver]]` only after a yes in this conversation, under their name. If
   nobody is there to ask, stop at the sign-off and say what is waiting.
2. **Every run goes through `paper.py run`,** quick tries included. It writes the ledger line before the
   command starts, so failures stay on record. Never edit `ledger/`, `results/` or `refs.lock.json`.
3. **Every result number in the paper is a macro** from `claims.toml`. Every BibTeX entry comes from
   `paper.py cite`.
4. **When a gate looks wrong, tell the person.** Do not change a frozen file to satisfy it.
5. **An honest ending is a finished job.** `outcome` in `paper.toml` is one of: answered, partial,
   disproved, null, not-solved, already-known, blocked. The last three need no manuscript.
6. **Report a gate as what it was:** pass, fail, not checked, or waived by whom. Say that a clean check
   shows the paper matches its evidence, not that it is new, important or right in design.

## The phases

| # | Phase | You do | Ends with |
|---|---|---|---|
| 1 | Frame | `paper.py init <dir> [--experiment] [--theorem]`, then `git init`. Fill in `BRIEF.md` and `paper.toml` with the person. Read the venue's own call and record it (`references/ieee.md`) | **sign question** |
| 2 | Literature | Run `paper-literature`. Read the closest works yourself. `paper.py cite` what you will use. Write `RELATED.md`. If the question is already answered, say so and stop or reframe | references verified |
| 3 | Plan | Experiments: `PLAN.md`, `[experiment]` and the scorer (`references/experiments.md`). Theorems: try to refute them, then `proofs/` (`references/proofs.md`) | **sign plan**, then commit |
| 4 | Work | `paper.py run --kind confirmatory --seed N -- CMD`. Then `--kind analysis --id summary --uses confirmatory -- CMD` for the numbers the paper quotes | `paper.py check runs sanity` |
| 5 | Claim | Write `claims.toml` before any prose: each claim, its evidence, its scope | **sign claims** |
| 6 | Draft and review | Write `paper/main.tex` and a `README.md` with one command per result. `paper.py build` until clean. Commit. Run `paper-review` once. Decide every finding, fix, build again | `paper.py check` |
| 7 | Release | Write the AI-use statement with the person. `paper.py check --release` | **sign final**. The person submits |

Commit after each sign-off, and ask the person to push or keep the digest: a log you can rewrite
proves little by itself. If the plan must change after sign-off, write the reason under Amendments,
get a new signature, and expect the finished confirmatory runs to stop counting.

A command run this way gets `PAPER_OUT` (its results directory) and `PAPER_SEED`, and writes its
metrics to `$PAPER_OUT/metrics.json`. Independent runs may be launched in parallel. Do not do that
when they measure time.

## The two workflows

Running this skill is the person's request for its workflows. Say in one line which one you start and
how many agents it uses. If you loaded this skill without being asked for it, ask first.

- **`bona:paper-literature`**, five agents, args
  `{"repo": "<absolute path>", "script": "${CLAUDE_SKILL_DIR}/scripts/paper.py", "question": "..."}`.
  Its queries go to OpenAlex, Crossref, arXiv and web search, so say that before the first search if
  the idea is confidential.
- **`bona:paper-review`**, up to eight agents, args
  `{"repo": "<absolute path>", "script": "${CLAUDE_SKILL_DIR}/scripts/paper.py"}`. It reruns results, so for
  long experiments ask whether to pass `"skip_rerun": true`.

Save what the review returns as `reviews/review.json` before you act on it. Then add a `decision` to
each finding that stands or was not checked: what you changed, or why nothing changes. Findings with
`"stands": false` need none. **One round, then check your own fixes.** More rounds find fewer real
problems and more false ones. If the verdict is `incomplete`, rerun it or say which part nobody reviewed.

Without the Workflow tool, launch the same agents with the Agent tool (`bona:paper-librarian`,
`bona:paper-skeptic` with the lens claims, method or statements, `bona:paper-replicator`), give each
finding a second reader, and write the same JSON: `verdict`, `missing`, `findings`, `reproduction`.

Keep one owner for the experiments and the draft. Splitting those among agents has no good evidence
behind it, and plain single agents have beaten elaborate research pipelines in independent tests.

## Read when you get there

| Before you | Read |
|---|---|
| Fill in the venue record, write LaTeX, cite, disclose AI use or submit | `references/ieee.md` |
| Write a plan, choose a test, or touch data about people | `references/experiments.md` |
| State, prove or formalize a theorem | `references/proofs.md` |

If the repository has a `study.toml`, it belongs to the `lab` plugin. Use that plugin's files and do
not start a second set.

## What this skill does not know

- Venue rules, index APIs and Lean change. The references date from December 2026: reread the
  source, and record the date.
- A sign-off in a file is text the agent could have typed. The pushed commit is the evidence.
- The scripts find missing evidence. Whether a baseline is fair, a sentence means what its number
  means, or the idea is new takes a reader.
