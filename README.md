# bona-ai-common

My Claude Code skills, packaged as one plugin. The repo is both a marketplace (`bona-ai-common`) and the plugin it lists (`bona`), so every skill is called as `/bona:<name>`.

## Install

```sh
claude plugin marketplace add vicotrbb/bona-ai-common
claude plugin install bona@bona-ai-common
```

Restart Claude Code. To update later: `claude plugin marketplace update bona-ai-common`, then `claude plugin update bona@bona-ai-common`.

## Skills

| Skill | Does |
|-------|------|
| `/bona:rust` | Loads itself on any Rust work. Ten rules that always apply, twenty reference files read on demand (ownership to embedded to production), and a script that detects the project, recommends crates, checks them live on crates.io, scaffolds a project and runs the checks. |
| `/bona:paper` | Takes a research question to an IEEE paper whose claims can be traced. One agent owns the work, two workflows search the literature and review the draft, a script keeps the records and runs 17 gates, and a person signs four times. |

## The Rust skill

```
skills/rust/
  SKILL.md              the ten rules, the routing table, the workflow
  data/handbook.json    source of truth: 186 rules, 105 anti-patterns, 280 crates
  references/*.md       generated from the data, one file per topic
  assets/lints.toml     the rules clippy can enforce, ready to paste into Cargo.toml
  scripts/rust.py       detect, recommend, crate, new, check, selftest
  scripts/build.py      regenerates references/ from the data
```

To change a rule or a crate verdict, edit `data/handbook.json`, then run:

```sh
python3 skills/rust/scripts/build.py --check   # rewrites references/, parses every Rust sample
python3 skills/rust/scripts/rust.py selftest
```

The scripts need Python 3.11 or newer and nothing else. `rust.py crate` is the only command that uses the network: it sends crate names to crates.io and osv.dev.

The content comes from a research run in December 2026 (20 research agents, 20 fact-checkers). Crate verdicts go stale, which is why `rust.py crate` checks them live.

## The paper skill

```
skills/paper/
  SKILL.md              six rules, seven phases, when to start each workflow
  scripts/paper.py      init, status, sign, search, cite, refs, run, lean, build, check
  scripts/scholar.py    BibTeX, and lookups in Crossref, DataCite, OpenAlex and arXiv
  references/*.md       IEEE rules, experiments, proofs: dated facts, read on demand
  assets/               the files `paper.py init` copies into a new paper
agents/paper-*.md       librarian, skeptic, replicator
workflows/paper-*.js    literature (5 agents), review (up to 8)
evals/paper-*/          ten requests that tempt a bad answer
```

It needs Python 3.11 or newer, git, and TeX Live with `latexmk` and Poppler for the PDF gates. Lean is optional. macOS and
Linux only. `search`, `cite`, `refs` and `check --release` send titles, queries and identifiers to public indexes.

OpenAlex allows about 100 searches a day without a key, and one literature workflow used about 20. Set `OPENALEX_API_KEY` to a free key for more.

In a headless session (`claude -p`), set `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`: by default it stops a workflow after ten minutes.

A clean check means the paper matches its own evidence. It does not mean the work is new, important or right.

```sh
python3 -m unittest discover tests           # scripts, about a minute
node --test tests/workflows.test.mjs         # workflow logic with stub agents
claude plugin eval . --tag paper --runs 1 --allow-tools Bash Write --no-publish    # costs usage
```

## Adding a skill

Create `skills/<name>/SKILL.md` with `name` and `description` in the front matter, add a row to the table above, and raise `version` in `.claude-plugin/plugin.json`.

## Licence

Apache-2.0. `NOTICE` lists the parts adapted from [daedalus-ai-common](https://github.com/Daedalus-Holdings/daedalus-ai-common).
