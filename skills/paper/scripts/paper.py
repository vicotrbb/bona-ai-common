#!/usr/bin/env python3
"""Records and checks for the bona:paper skill. Standard library only, Python 3.11+, macOS or Linux.

    paper.py init <dir> [--experiment] [--theorem]   start a paper repository (never overwrites)
    paper.py status                                  sign-offs, runs, open problems, next step
    paper.py sign <question|plan|claims|final> --by NAME   record a person's approval of the current files
    paper.py search "<query>" [--from YEAR]          search Crossref and arXiv, and log the query
    paper.py cite <doi|arxiv id>                     add a BibTeX entry built from the index record
    paper.py refs [KEY ...]                          look the bibliography up again, retractions included
    paper.py run --kind KIND [--seed N] [--id ID] -- CMD    run CMD and record it in the ledger
    paper.py lean                                    types and axioms of the theorems in claims.toml
    paper.py build                                   write the claim macros, build the PDF, scan the log
    paper.py check [GATE ...] [--release]            every gate. Exit 0 pass, 1 fail, 2 something not checked

Run it from the paper repository, or pass `-C DIR` first.
"""
import argparse, fcntl, hashlib, json, math, os, platform, re, shutil, signal, subprocess, sys, tempfile, time, tomllib
from pathlib import Path

import scholar

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SIGNOFFS = ("question", "plan", "claims", "final")
KINDS = ("confirmatory", "exploratory", "analysis")
OUTCOMES = ("answered", "partial", "disproved", "null", "not-solved", "already-known", "blocked")
NO_PAPER = ("not-solved", "already-known", "blocked")  # endings that need no manuscript
AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
LIMIT = ("A clean check means the paper matches its own evidence. It does not show that the work is new,\n"
         "important or well designed, or that reviewers will accept it.")


class Stop(Exception):
    """An error for the user, without a traceback."""


class NotChecked(Exception):
    """The gate could not run. Never a pass."""


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def file_sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sh(*cmd, cwd, timeout=900):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except FileNotFoundError:
        raise NotChecked(f"{cmd[0]} is not installed")
    except subprocess.TimeoutExpired:
        raise NotChecked(f"{cmd[0]} did not finish in {timeout} s")


# ---------------------------------------------------------------- the repository

class Paper:
    def __init__(self, start):
        start = Path(start).resolve()
        self.root = next((d for d in (start, *start.parents) if (d / "paper.toml").is_file()), None)
        if not self.root:
            raise Stop("no paper.toml here or above. Start one with `paper.py init <dir>`")
        self.conf = self.toml("paper.toml")
        self.claims = self.toml("claims.toml")
        self.exp = self.conf.get("experiment")

    def toml(self, name):
        path = self.root / name
        try:
            return tomllib.loads(path.read_text()) if path.is_file() else {}
        except tomllib.TOMLDecodeError as e:
            raise Stop(f"{name}: {e}")

    def text(self, name):
        path = self.root / name
        return path.read_text(errors="replace") if path.is_file() else ""

    def lines(self, name):
        try:
            return [json.loads(line) for line in self.text(name).splitlines() if line.strip()]
        except ValueError as e:
            raise Stop(f"{name}: unreadable line ({e})")

    def tex(self):
        """{path: text without comments}, leaving out what the scripts generate."""
        files = [p for p in sorted((self.root / "paper").rglob("*.tex"))
                 if not {"build", "generated"} & set(p.relative_to(self.root).parts)]
        return {str(p.relative_to(self.root)): re.sub(r"(?<!\\)%.*", "", p.read_text(errors="replace")) for p in files}

    def cited(self):
        keys = set()
        for text in self.tex().values():
            for group in re.findall(r"\\(?!bstctlcite)[A-Za-z]*cite[A-Za-z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}", text):
                keys |= {k.strip() for k in group.split(",") if k.strip()}
        return keys

    def bib(self):
        return scholar.parse_bib(self.text("paper/refs.bib"))

    def claim_list(self):
        return self.claims.get("claim", [])

    def theorems(self):
        return (self.root / "proofs").is_dir() or any(c.get("kind") in ("formal", "informal") for c in self.claim_list())

    # -- sign-offs: a digest of what the person approved

    def covered(self, name):
        table = lambda *keys: [(k, json.dumps(self.conf.get(k), sort_keys=True)) for k in keys]
        text = lambda *names: [(n, self.text(n)) for n in names]
        if name == "question":
            return text("BRIEF.md") + table("title", "venue", "ethics")
        if name == "plan":
            frozen = [f for k in ("scorer", "data") for f in (self.exp or {}).get(k, [])]
            return (text("PLAN.md", "RELATED.md", "proofs/STATEMENTS.md") + table("experiment") +
                    [(f, file_sha(self.root / f) if (self.root / f).is_file() else "missing") for f in frozen])
        if name == "claims":
            return text("claims.toml") + [("macros", macros(self)[0])]
        return text("claims.toml", "paper/refs.bib") + table("waiver", "outcome", "outcome_note") + sorted(self.tex().items())

    def digest(self, name):
        return sha(json.dumps(self.covered(name)))

    def signed(self, name):
        """signed, stale (the files changed since) or missing."""
        entries = [e for e in self.lines("ledger/signoffs.jsonl") if e["name"] == name]
        if not entries:
            return "missing"
        return "signed" if entries[-1]["digest"] == self.digest(name) else "stale"

    # -- the run ledger: one line at launch, one at the end, each chained to the line before

    def append(self, make):
        """Append `make(existing lines)` under a lock and return it."""
        path = self.root / "ledger/runs.jsonl"
        path.parent.mkdir(exist_ok=True)
        with open(path, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            old = f.read().splitlines()
            entry = {**make([json.loads(line) for line in old]), "prev": sha(old[-1] if old else "")}
            f.write(json.dumps(entry) + "\n")
        return entry

    def runs(self):
        """{id: launch line, with `end` holding the end line or None}. A repeated analysis replaces the earlier one."""
        out = {}
        for e in self.lines("ledger/runs.jsonl"):
            if e["event"] == "start":
                out[e["id"]] = {**e, "end": None}
            elif e["id"] in out:
                out[e["id"]]["end"] = e
        return out

    def confirmed(self):
        """Ids of finished confirmatory runs made under the plan as it stands."""
        plan = self.digest("plan")
        return [i for i, r in self.runs().items()
                if r["kind"] == "confirmatory" and r["plan"] == plan and r["end"] and r["end"]["status"] == "ok"]


# ---------------------------------------------------------------- claims

def lookup(data, key):
    for part in key.split("."):
        data = data[int(part)] if isinstance(data, list) else data[part]
    return data


def macros(p):
    """The generated LaTeX, and one problem per value that cannot be traced to a recorded run."""
    out = ["% Written by paper.py build. Edit claims.toml instead.", r"\providecommand{\claim}[1]{\ignorespaces}"]
    problems, seen, runs = [], set(), p.runs()
    current = set(p.confirmed()) if p.exp else set()
    for c in p.claim_list():
        cid = c.get("id", "?")
        for name, v in c.get("values", {}).items():
            where = f"{v.get('file')}#{v.get('key')}"
            tag = f"numbers:{cid}.{name}"
            if not re.fullmatch(r"[A-Za-z]+", name) or name in seen:
                problems.append((tag, f"{name}: a macro name has letters only and is used once"))
                continue
            seen.add(name)
            try:
                value = lookup(json.loads((p.root / v["file"]).read_text()), v["key"])
                shown = format(value * v.get("scale", 1) if "scale" in v else value, v.get("format", ""))
            except (OSError, KeyError, IndexError, ValueError, TypeError) as e:
                problems.append((tag, f"{where}: cannot read the value ({type(e).__name__}: {e})"))
                continue
            shown = re.sub(r"(?<!\\)([%&#_])", r"\\\1", shown)
            out.append(f"\\newcommand{{\\{name}}}{{{shown}}}% {cid}: {where}")
            parts = Path(v["file"]).parts
            run = runs.get(parts[1]) if len(parts) > 2 and parts[0] == "results" else None
            if not run or not run["end"]:
                problems.append((tag, f"{where}: no finished run in the ledger wrote this file"))
            elif run["end"]["outputs"].get(v["file"]) != file_sha(p.root / v["file"]):
                problems.append((tag, f"{v['file']} changed after run {run['id']} wrote it"))
            elif c.get("status") == "confirmatory":
                sources = run["uses"] if run["kind"] == "analysis" else [run["id"]]
                if not sources or set(sources) - current:
                    problems.append((tag, f"{where} comes from {', '.join(sources) or 'no declared run'}; a confirmatory "
                                          "claim rests only on finished confirmatory runs of the signed plan"))
    return "\n".join(out) + "\n", problems


# ---------------------------------------------------------------- gates
# Each gate returns [(id, problem)], returns None when it does not apply, or raises NotChecked.

def unfilled(p, *names):
    out = []
    for n in names:
        if not p.text(n).strip():
            out.append((f"missing:{n}", f"{n} is missing or empty"))
        elif "FILL" in p.text(n):
            out.append((f"unfilled:{n}", f"{n} still has FILL markers"))
    return out


def signature(p, name):
    state = p.signed(name)
    return [] if state == "signed" else [(f"signoff:{name}", f"sign-off '{name}' is {state}" + (
        ": the files changed after it was given" if state == "stale" else ""))]


def gate_ethics(p, _):
    answers = p.conf.get("ethics", {})
    out = []
    for q in ("people", "personal_data", "dual_use", "licences", "spending"):
        a = str(answers.get(q, "")).strip()
        if not re.match(r"(no|approved by \S+.*: \S+.*)$", a, re.I):
            out.append((f"ethics:{q}", f"[ethics] {q} = {a!r}. Work stops until it is \"no\" or \"approved by NAME: reason\""))
    return out


def gate_question(p, _):
    venue = p.conf.get("venue", {})
    out = unfilled(p, "BRIEF.md") + [(f"venue:{k}", f"[venue] {k} is empty; read it from the call for papers")
                                     for k in ("name", "url", "checked", "class_options") if not venue.get(k)]
    return out + signature(p, "question")


def gate_references(p, a):
    bib, lock, out = p.bib(), json.loads(p.text("refs.lock.json") or "{}"), []
    cited = p.cited()
    if a.release:
        lock = look_up(p, sorted(cited & set(bib)))
    silent = []
    for key in sorted(cited):
        r = lock.get(key)
        if key not in bib:
            out.append((f"refs:{key}", f"{key} is cited but is not in refs.bib"))
        elif not r or r["fingerprint"] != scholar.fingerprint(bib[key]):
            out.append((f"refs:{key}", f"{key} was never looked up, or changed since. Run `paper.py refs {key}`"))
        elif r["status"] == "unreachable":
            silent.append(key)
        elif r["status"] != "verified":
            out.append((f"refs:{key}", f"{key}: {r['status']}. {'; '.join(r['notes'])}"))
    if silent and not out:
        raise NotChecked(f"no index answered for {', '.join(silent)}")
    return out


def gate_citations(p, _):
    support, out = {}, []
    for c in p.claims.get("cite", []):
        support.setdefault(c.get("key"), []).append(c)
    squeeze = lambda s: re.sub(r"[\W_]+", " ", s.lower()).strip()
    for key in sorted(p.cited()):
        if key not in support:
            out.append((f"cite:{key}", f"{key} has no [[cite]] entry saying what it supports"))
        for c in support.get(key, []):
            lacks = [f for f in ("supports", "quote", "where") if not str(c.get(f, "")).strip()]
            if lacks:
                out.append((f"cite:{key}", f"[[cite]] {key} lacks {', '.join(lacks)}"))
            elif c.get("source") and squeeze(c["quote"]) not in squeeze(p.text(c["source"])):
                out.append((f"cite:{key}", f"the quote for {key} is not in {c['source']}"))
    return out


def gate_prior_art(p, _):
    out = unfilled(p, "RELATED.md")
    if not p.lines("ledger/searches.jsonl"):
        out.append(("prior-art:searches", "no search was logged with `paper.py search`"))
    return out


def gate_refutation(p, _):
    return unfilled(p, "proofs/REFUTATION.md") if p.theorems() else None


def gate_statements(p, _):
    return unfilled(p, "proofs/STATEMENTS.md") + signature(p, "plan") if p.theorems() else None


def lean_report(p, claims):
    """{claim id: (type, axioms or None, error)} from the Lean toolchain itself."""
    project = p.root / p.conf.get("proof", {}).get("lean", "proofs/lean")
    if not (project / "lean-toolchain").is_file():
        raise NotChecked(f"{project.relative_to(p.root)} has no lean-toolchain file")
    built = sh("lake", "build", *sorted({c["module"] for c in claims}), cwd=project, timeout=3600)
    if built.returncode:
        return {c["id"]: ("", None, "lake build failed: " + (built.stdout + built.stderr)[-600:]) for c in claims}
    out = {}
    for c in claims:
        with tempfile.NamedTemporaryFile("w", suffix=".lean") as f:
            f.write(f"import {c['module']}\n#check @{c['lean']}\n#print axioms {c['lean']}\n")
            f.flush()
            r = sh("lake", "env", "lean", f.name, cwd=project)
        found = re.search(r"^(.*?)'[^'\n]+' (?:depends on axioms: \[(.*?)\]|(does not depend on any axioms))", r.stdout, re.S)
        if r.returncode or not found:
            out[c["id"]] = ("", None, (r.stdout + r.stderr).strip()[-600:])
        else:
            names = {a.strip() for a in (found[2] or "").split(",")} - {""}
            out[c["id"]] = (" ".join(found[1].split()), names, "")
    return out


def gate_proofs(p, _):
    claims = p.claim_list()
    formal, out = [c for c in claims if c.get("kind") == "formal"], []
    if not p.theorems():
        return None
    for c in claims:
        if c.get("kind") == "informal":
            if not str(c.get("checked_by", "")).strip():
                out.append((f"proof:{c['id']}", f"{c['id']}: no person is named in checked_by"))
            if not c.get("review") or not (p.root / c["review"]).is_file():
                out.append((f"proof:{c['id']}.review", f"{c['id']}: `review` must name the step-by-step review file"))
        elif c.get("kind") == "formal" and not (c.get("lean") and c.get("module")):
            raise Stop(f"claims.toml: formal claim {c.get('id')} needs `lean` and `module`")
    if not formal:
        return out
    frozen = " ".join(p.text("proofs/STATEMENTS.md").split())
    for cid, (kind, axioms, error) in lean_report(p, formal).items():
        if error:
            out.append((f"proof:{cid}", f"{cid}: Lean rejects it: {error}"))
            continue
        if axioms - AXIOMS:
            out.append((f"proof:{cid}", f"{cid} rests on {', '.join(sorted(axioms - AXIOMS))}"))
        if kind not in frozen:
            out.append((f"proof:{cid}.statement", f"{cid}: STATEMENTS.md does not hold the type Lean reports: {kind}"))
    pinned = p.text(str(Path(p.conf.get("proof", {}).get("lean", "proofs/lean")) / "lean-toolchain"))
    version = re.search(r"v?4\.(\d+)", pinned)
    if not version or int(version[1]) < 35:
        out.append(("proof:toolchain", f"toolchain {pinned.strip()!r}: use Lean 4.35 or later. Earlier kernels accepted "
                                       "false proofs that were fixed during 2026"))
    return out


def gate_plan(p, _):
    if not p.exp:
        return None
    out = unfilled(p, "PLAN.md")
    for k in ("scorer", "comparisons", "metrics", "planned_runs"):
        if not p.exp.get(k):
            out.append((f"plan:{k}", f"[experiment] {k} is empty"))
    for k in ("scorer", "data"):
        for f in p.exp.get(k, []):
            path = p.root / f
            if not path.is_file() or not path.stat().st_size:
                out.append((f"plan:{f}", f"{f} does not exist or is empty. Stop and report it; do not make a stand-in"))
    return out + signature(p, "plan")


def gate_runs(p, _):
    if not p.exp:
        return None
    path, out = p.root / "ledger/runs.jsonl", []
    raw = p.text("ledger/runs.jsonl").splitlines()
    for i, line in enumerate(raw):
        if json.loads(line).get("prev") != sha(raw[i - 1] if i else ""):
            out.append(("runs:chain", f"ledger line {i + 1} does not follow line {i}: a line was edited or removed"))
            break
    old = sh("git", "show", "HEAD:./ledger/runs.jsonl", cwd=p.root)
    if old.returncode == 0 and not (path.read_text() if path.is_file() else "").startswith(old.stdout):
        out.append(("runs:history", "the ledger no longer begins with its committed lines"))
    runs = p.runs()
    results = p.root / "results"
    for d in sorted(results.iterdir()) if results.is_dir() else []:
        if d.is_dir() and d.name not in runs:
            out.append((f"runs:{d.name}", f"results/{d.name} has no line in the ledger"))
    for i, r in runs.items():
        if not r["end"]:
            out.append((f"runs:{i}", f"{i} was launched and never finished"))
        elif r["end"]["status"] == "tampered":
            out.append((f"runs:{i}", f"{i}: the plan, scorer or data changed while it ran"))
    done, planned = len(p.confirmed()), p.exp.get("planned_runs", 0)
    if done != planned:
        out.append(("runs:count", f"{done} confirmatory runs finished under the signed plan, {planned} planned"))
    return out


def gate_sanity(p, _):
    if not p.exp:
        return None
    out, groups = [], {}
    for i in p.confirmed():
        r = p.runs()[i]
        if r["end"]["seconds"] < p.exp.get("min_seconds", 0):
            out.append((f"sanity:{i}", f"{i} took {r['end']['seconds']} s, under min_seconds"))
        try:
            data = json.loads(p.text(f"results/{i}/metrics.json"))
            values = {m: float(lookup(data, m)) for m in p.exp.get("metrics", [])}
        except (ValueError, KeyError, IndexError, TypeError) as e:
            out.append((f"sanity:{i}", f"results/{i}/metrics.json lacks a planned metric ({type(e).__name__}: {e})"))
            continue
        for m, v in values.items():
            if not math.isfinite(v):
                out.append((f"sanity:{i}", f"{i}: {m} is {v}"))
            groups.setdefault((" ".join(r["command"]), m), {})[r["seed"]] = v
    for (command, m), by_seed in groups.items():
        if len(by_seed) >= 3 and len(set(by_seed.values())) == 1:
            out.append((f"sanity:{m}", f"{m} is identical for {len(by_seed)} seeds of `{command}`: is the seed used?"))
    return out


SKIP_ARGS = (r"\\(?:[A-Za-z]*cite[A-Za-z]*|ref|eqref|label|claim|includegraphics|input|bibliography|bibliographystyle|url|href|"
             r"begin|vspace|hspace|setlength|cmidrule|resizebox|scalebox|rule|definecolor)\*?(?:\[[^\]]*\]|\{[^}]*\}|\([^)]*\))*")


def gate_numbers(p, _):
    text, out = macros(p)
    if p.text("paper/generated/claims.tex") != text:
        out.append(("numbers:stale", "paper/generated/claims.tex is out of date. Run `paper.py build`"))
    claims = {c.get("id"): c for c in p.claim_list()}
    abstract = ""
    for name, body in p.tex().items():
        full = p.text(name).splitlines()
        abstract += "".join(re.findall(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, re.S))
        inside = r"\begin{document}" not in body
        for n, line in enumerate(body.splitlines(), 1):
            inside = inside or r"\begin{document}" in line
            if not inside or re.search(r"%\s*paper:allow \S", full[n - 1]):
                continue
            # shortcut: catches decimals, percentages and factors; a typed whole number passes, so reviewers look for those
            for system in p.conf.get("ai_systems", []):  # "Claude Opus 5.6" is a name, not a result
                line = line.replace(system, "")
            hit = re.search(r"(?<![\w.\\-])(\d+\.\d+|\d[\d,.]*\s*\\%|\d[\d,.]*\s*(?:\\times|×|x\b))",
                            re.sub(SKIP_ARGS, " ", line))
            if hit:
                out.append((f"numbers:{name}:{n}", f"{name}:{n}: {hit[1]!r} is typed by hand. Use a claim macro, or end the "
                                                   "line with `% paper:allow REASON` if it is not a result"))
        for cid in re.findall(r"\\claim\{([^}]*)\}", body):
            if cid not in claims:
                out.append((f"numbers:claim.{cid}", f"{name} uses \\claim{{{cid}}}, which is not in claims.toml"))
    marked = re.findall(r"\\claim\{([^}]*)\}", abstract)
    if not marked:
        out.append(("numbers:abstract", "no \\claim{id} in the abstract: tie its sentences to claims.toml"))
    for cid in marked:
        c = claims.get(cid, {})
        if c.get("kind") == "conjecture" or c.get("status") == "exploratory":
            out.append((f"numbers:abstract.{cid}", f"the abstract states {cid}, which is only {c.get('status') or c['kind']}"))
    for cid, c in claims.items():
        if c.get("kind") not in ("measured", "formal", "informal", "cited", "conjecture"):
            out.append((f"numbers:{cid}.kind", f"{cid}: kind must be measured, formal, informal, cited or conjecture"))
        if re.search(r"\b(prove[sdn]?|proof|verified)\b", c.get("text", ""), re.I) and c.get("kind") not in ("formal", "informal"):
            out.append((f"numbers:{cid}.proved", f"{cid} says proved or verified but its kind is {c.get('kind')}"))
    return out


def gate_statistics(p, _):
    if not p.exp:
        return None
    planned, out, reported = p.exp.get("comparisons", []), [], set()
    for c in p.claim_list():
        if c.get("kind") != "measured":
            continue
        cid, name = c.get("id"), c.get("comparison")
        if c.get("status") not in ("confirmatory", "exploratory"):
            out.append((f"stats:{cid}", f"{cid}: status must be confirmatory or exploratory"))
        if not name:
            if re.search(r"\b(better|faster|slower|higher|lower|outperform\w*|improve\w*|reduc\w+|significant\w*)\b", c.get("text", ""), re.I):
                out.append((f"stats:{cid}", f"{cid} compares things but names no `comparison`"))
            continue
        reported.add(name)
        lacks = [k for k in ("n", "effect", "interval", "test", "correction") if not c.get("stats", {}).get(k)]
        if lacks:
            out.append((f"stats:{cid}", f"{cid}: stats lacks {', '.join(lacks)}"))
        if name not in planned and c.get("status") != "exploratory":
            out.append((f"stats:{cid}", f"{cid}: comparison {name!r} was not planned, so it is exploratory"))
    return out + [(f"stats:unreported.{n}", f"planned comparison {n!r} is not reported in claims.toml")
                  for n in planned if n not in reported]


LOG = re.compile(r"^!|LaTeX Warning: (?:Reference|Citation|There were undefined|Label\(s\) may)|multiply defined|"
                 r"Missing character|Font shape .* undefined|Overfull \\hbox \((?:[5-9]|\d{2,})[\d.]*pt")


def gate_build(p, _):
    venue, out, build = p.conf.get("venue", {}), [], p.root / "paper/build"
    m = re.search(r"\\documentclass\[([^\]]*)\]\{IEEEtran\}", p.tex().get("paper/main.tex", ""))
    options = {o.strip() for o in m[1].split(",")} if m else set()
    if options != set(venue.get("class_options", [])):
        out.append(("build:class", f"documentclass options are {sorted(options)}, the venue record says {venue.get('class_options')}"))
    r = sh("latexmk", "-pdf", "-Werror", "-interaction=nonstopmode", "-halt-on-error", "-outdir=build", "main.tex", cwd=p.root / "paper")
    log = (build / "main.log").read_text(errors="replace") if (build / "main.log").is_file() else r.stdout + r.stderr
    hits = list(dict.fromkeys(line.strip() for line in log.splitlines() if LOG.search(line)))
    if (build / "main.blg").is_file():
        hits += [line for line in (build / "main.blg").read_text(errors="replace").splitlines() if "Warning--" in line]
    out += [(f"build:log{i}", line) for i, line in enumerate(hits, 1)]
    if r.returncode:
        if not hits:
            out.append(("build:latexmk", f"latexmk exited {r.returncode}: {(r.stdout + r.stderr)[-400:]}"))
        return out
    for line in sh("pdffonts", "main.pdf", cwd=build).stdout.splitlines()[2:]:
        if "Type 3" in line or line.split()[-5] != "yes":
            out.append(("build:font", f"font not embedded, or Type 3: {line.split()[0]}"))
    pages = int(re.search(r"^Pages:\s+(\d+)", sh("pdfinfo", "main.pdf", cwd=build).stdout, re.M)[1])
    body = re.search(r"\\newlabel\{end-of-main-text\}\{\{[^}]*\}\{(\d+)\}", (build / "main.aux").read_text(errors="replace"))
    for limit, count, what in ((venue.get("page_limit"), pages, "pages"),
                               (venue.get("main_page_limit"), body and int(body[1]), "pages of main text")):
        if limit and count is None:
            out.append(("build:label", "main.tex needs \\label{end-of-main-text} before the references"))
        elif limit and count > limit:
            out.append(("build:pages", f"{count} {what}, limit {limit}"))
    return out


LEFTOVERS = re.compile(  # adapted from daedalus-ai-common, lab/scripts/scan_leftovers.py (Apache-2.0)
    r"\b(?:TODO|FIXME|TBD|XXX|FILL)\b|\[(?:citation needed|cite|insert[^\]]*)\]|lorem ipsum|as an ai (?:language )?model|"
    r"as a large language model|my knowledge cutoff|would you like me|i hope this helps|here(?:'s| is) (?:the|a|your) "
    r"(?:revised|updated|rewritten|polished|improved)|ignore (?:all )?(?:previous|prior|above) instructions|"
    r"positive review|\\(?:text)?color\{white\}|\\fontsize\{0", re.I)


def gate_text(p, _):
    out = []
    for name, body in p.tex().items():
        for n, line in enumerate(body.splitlines(), 1):
            if hit := LEFTOVERS.search(line):
                out.append((f"text:{name}:{n}", f"{name}:{n}: leftover {hit[0]!r}"))
    heading = p.conf.get("venue", {}).get("ai_statement", "Acknowledgment")
    everything = "\n".join(p.tex().values())
    section = re.search(r"\\section\*?\{" + re.escape(heading) + r"\}(.*?)(?=\\section|\\bibliography|\\end\{document\}|\Z)", everything, re.S)
    systems = p.conf.get("ai_systems", [])
    if not systems:
        out.append(("text:ai", "paper.toml: list the AI systems used in ai_systems"))
    for s in systems:
        if not section or s not in section[1]:
            out.append((f"text:ai.{s}", f"the {heading} section does not disclose {s}"))
    return out


def gate_review(p, _):
    review = json.loads(p.text("reviews/review.json") or "null")
    if not review:
        return [("review:missing", "reviews/review.json is missing. Run the paper-review workflow and save what it returns")]
    out = []
    if review.get("verdict") not in ("reviewed", "incomplete"):
        out.append(("review:verdict", f"the review did not run: {review.get('verdict')}"))
    out += [(f"review:missing.{m}", f"the {m} reviewer returned nothing") for m in review.get("missing", [])]
    for i, f in enumerate(review.get("findings", []), 1):
        if f.get("stands") is not False and not str(f.get("decision", "")).strip():
            out.append((f"review:{i}", f"finding {i} ({f.get('where')}) has no `decision`: {f.get('gap')}"))
    if p.exp:
        rerun = (review.get("reproduction") or {}).get("comparisons", [])
        if not any(c.get("outcome") == "matches" for c in rerun):
            out.append(("review:rerun", "no result was reproduced from a clean checkout"))
        out += [(f"review:rerun.{c.get('claim')}", f"{c.get('claim')} did not reproduce: {c.get('reported')} against {c.get('reproduced')}")
                for c in rerun if c.get("outcome") == "differs" and not str(c.get("decision", "")).strip()]
    return out


def gate_final(p, _):
    out, outcome = [], p.conf.get("outcome")
    if outcome not in OUTCOMES:
        out.append(("final:outcome", f"paper.toml: outcome must be one of {', '.join(OUTCOMES)}"))
    elif outcome != "answered" and not str(p.conf.get("outcome_note", "")).strip():
        out.append(("final:note", f"outcome {outcome!r} needs an outcome_note: what is and is not established"))
    if outcome not in NO_PAPER:
        out += signature(p, "claims")
    return out + signature(p, "final")


GATES = {"ethics": gate_ethics, "question": gate_question, "references": gate_references, "citations": gate_citations,
         "prior-art": gate_prior_art, "refutation": gate_refutation, "statements": gate_statements, "proofs": gate_proofs,
         "plan": gate_plan, "runs": gate_runs, "sanity": gate_sanity, "numbers": gate_numbers, "statistics": gate_statistics,
         "build": gate_build, "text": gate_text, "review": gate_review, "final": gate_final}
SLOW = {"build", "proofs"}
UNWAIVABLE = {"ethics", "final"}


def evaluate(p, names, args):
    """{gate: (state, [(id, message)], [waived messages])}"""
    waivers = {w.get("id"): w for w in p.conf.get("waiver", [])}
    for w in waivers.values():
        if not str(w.get("by", "")).strip() or len(str(w.get("reason", ""))) < 10:
            raise Stop(f"paper.toml: waiver {w.get('id')!r} needs `by` (a person) and a `reason`")
    out = {}
    for name in names:
        try:
            problems = GATES[name](p, args)
        except NotChecked as e:
            out[name] = ("NOT CHECKED", [("", str(e))], [])
            continue
        if problems is None:
            out[name] = ("n/a", [], [])
            continue
        usable = {} if name in UNWAIVABLE else waivers
        waived = [f"{m} (waived by {usable[i]['by']}: {usable[i]['reason']})" for i, m in problems if i in usable]
        left = [(i, m) for i, m in problems if i not in usable]
        out[name] = ("FAIL" if left else "waived" if waived else "pass", left, waived)
    return out


def show(results):
    for name, (state, problems, waived) in results.items():
        print(f"{state:<12}{name}")
        for i, m in problems:
            print(f"              {m}" + (f"  [{i}]" if i else ""))
        for m in waived:
            print(f"              {m}")


def code(results):
    states = {state for state, _, _ in results.values()}
    return 1 if "FAIL" in states else 2 if "NOT CHECKED" in states else 0


# ---------------------------------------------------------------- commands

def cmd_init(args):
    root = Path(args.dir)
    names = ["paper.toml", "BRIEF.md", "RELATED.md", "claims.toml", "gitignore", "paper/main.tex", "paper/refs.bib"]
    names += ["PLAN.md"] if args.experiment else []
    names += ["proofs/STATEMENTS.md", "proofs/REFUTATION.md"] if args.theorem else []
    for name in names:
        target = root / (".gitignore" if name == "gitignore" else name)
        if target.exists():
            print(f"kept     {target}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        text = (ASSETS / Path(name).name).read_text()
        if name == "paper.toml" and args.experiment:
            text += (ASSETS / "experiment.toml").read_text()
        target.write_text(text)
        print(f"wrote    {target}")
    for d in ("ledger", "reviews"):
        (root / d).mkdir(exist_ok=True)
    print("Next: fill in paper.toml and BRIEF.md, then have the author sign 'question'.")


def cmd_status(p, args):
    print(p.conf.get("title") or p.root.name)
    for name in SIGNOFFS:
        print(f"  sign-off {name:<9}{p.signed(name)}")
    tally = {}
    for r in p.runs().values():
        key = f"{r['kind']} {r['end']['status'] if r['end'] else 'unfinished'}"
        tally[key] = tally.get(key, 0) + 1
    print("  runs     " + (", ".join(f"{n} {k}" for k, n in sorted(tally.items())) or "none"))
    results = evaluate(p, [g for g in GATES if g not in SLOW], args)
    show({k: v for k, v in results.items() if v[0] not in ("pass", "n/a")})
    first = next((k for k, v in results.items() if v[0] in ("FAIL", "NOT CHECKED")), None)
    print(f"Next: {first}." if first else "Next: `paper.py check --release`.")
    print(f"Not run here: {', '.join(sorted(SLOW))}.")


def cmd_sign(p, args):
    earlier = SIGNOFFS[:SIGNOFFS.index(args.name)]
    if p.conf.get("outcome") in NO_PAPER and args.name == "final":
        earlier = ("question",)
    for name in earlier:
        if p.signed(name) != "signed":
            raise Stop(f"sign '{name}' first: it is {p.signed(name)}")
    gates = {"question": ["ethics", "question"], "plan": ["prior-art", "refutation", "statements", "plan"],
             "claims": ["runs", "sanity", "statistics"], "final": [g for g in GATES if g != "question"]}[args.name]
    if args.name == "final":
        gates = no_paper(p, gates)
        args.release = True
    results = evaluate(p, gates, args)
    problems = [m for _, left, _ in results.values() for i, m in left if i != f"signoff:{args.name}"]
    if args.name == "claims":
        problems += [m for _, m in macros(p)[1]]
    if problems:
        raise Stop("not ready to sign:\n  " + "\n  ".join(problems))
    digest = p.digest(args.name)
    with open(p.root / "ledger/signoffs.jsonl", "a") as f:
        f.write(json.dumps({"name": args.name, "by": args.by, "at": now(), "digest": digest}) + "\n")
    print(f"'{args.name}' signed by {args.by}: {digest}\nCommit it, and push or keep that digest somewhere the agent cannot edit.")


def no_paper(p, names):
    """An honest ending without a manuscript is not judged on one."""
    keep = {"ethics", "question", "plan", "runs", "final"} if p.conf.get("outcome") in NO_PAPER else set(GATES)
    if p.conf.get("outcome") in NO_PAPER:
        keep -= {"plan", "runs"} if not p.lines("ledger/runs.jsonl") else {"plan"}
    return [n for n in names if n in keep]


def cmd_search(p, args):
    found, silent = scholar.search(args.query, args.limit, args.year)
    merged = {}
    for w in found:
        row = merged.setdefault(scholar.fold(w["title"]), {**w, "in": []})
        row["in"].append(w["index"])
        row["rank"] = min(row["rank"], w["rank"])
    rows = sorted(merged.values(), key=lambda w: (-len(set(w["in"])), w["rank"]))[:args.limit]
    for w in rows:
        print(f"- {w['title']} ({w['year']}). {', '.join(w['authors'][:3])}{' et al.' if len(w['authors']) > 3 else ''}\n"
              f"  {w['id']}, in {', '.join(sorted(set(w['in'])))}")
    if "arxiv" not in silent and not any(w["index"] == "arxiv" for w in found):
        print("note: arxiv has nothing with every one of these words; try two or three")
    for name, why in silent.items():
        print(f"note: {name} did not answer ({why}); its results are missing")
    (p.root / "ledger").mkdir(exist_ok=True)
    with open(p.root / "ledger/searches.jsonl", "a") as f:
        f.write(json.dumps({"at": now(), "query": args.query, "from": args.year, "shown": [w["id"] for w in rows],
                            "silent": sorted(silent)}) + "\n")


def look_up(p, keys):
    bib, path = p.bib(), p.root / "refs.lock.json"
    lock = {k: v for k, v in json.loads(p.text("refs.lock.json") or "{}").items() if k in bib}
    for key in keys:
        lock[key] = scholar.resolve(bib[key])
    path.write_text(json.dumps(lock, indent=1, sort_keys=True) + "\n")
    return lock


def cmd_cite(p, args):
    try:
        made = scholar.bib_entry(args.identifier, p.bib())
    except scholar.Unreachable as e:
        raise Stop(f"{e}. Nothing was written")
    if not made:
        raise Stop(f"no index has {args.identifier}. Nothing was written; do not write the entry from memory")
    key, text = made
    ids = scholar.identifiers(scholar.parse_bib(text)[key])
    for old, entry in p.bib().items():
        if scholar.identifiers(entry) == ids:
            print(f"already there as {old}")
            return 0
    with open(p.root / "paper/refs.bib", "a") as f:
        f.write("\n" + text)
    record = look_up(p, [key])[key]
    print(f"{text}{key}: {record['status']}. {'; '.join(record['notes'])}")
    return 0 if record["status"] == "verified" else 1


def cmd_refs(p, args):
    bib = p.bib()
    if unknown := set(args.keys) - set(bib):
        raise Stop(f"not in refs.bib: {', '.join(sorted(unknown))}")
    keys = args.keys or sorted(bib)
    lock = look_up(p, keys)
    for key in keys:
        print(f"{lock[key]['status']:<13}{key}  {'; '.join(lock[key]['notes'])}")
    states = {lock[k]["status"] for k in keys}
    return 0 if states <= {"verified"} else 2 if states <= {"verified", "unreachable"} else 1


def machine():
    cpu = ""
    try:
        if sys.platform == "darwin":
            cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
        elif m := re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text()):
            cpu = m[1]
    except OSError:
        pass
    out = {"os": platform.platform(), "cpu": cpu or platform.machine(), "cores": os.cpu_count(), "python": platform.python_version()}
    if shutil.which("nvidia-smi"):
        out["gpu"] = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                                    capture_output=True, text=True).stdout.strip()
    return out


def cmd_run(p, args):
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        raise Stop("give the command after `--`")
    exp = p.exp or {}
    commit = sh("git", "rev-parse", "HEAD", cwd=p.root).stdout.strip()
    # Records and the manuscript change all the time; code, scorer and data must be committed.
    dirty = [line[3:] for line in sh("git", "status", "--porcelain", "-uall", "--", ".", cwd=p.root).stdout.splitlines()
             if not re.search(r"(^|/)(ledger|results|paper|reviews)/", line[3:])]
    if args.kind == "confirmatory":
        if not p.exp or p.signed("plan") != "signed":
            raise Stop(f"a confirmatory run needs a signed plan; it is {p.signed('plan')}. "
                       "If the plan has to change, write the amendment in PLAN.md and ask for a new sign-off")
        if not commit or dirty:
            raise Stop("commit first: " + (", ".join(dirty[:5]) or "this is not a git repository with a commit"))
        if len(p.confirmed()) >= exp["planned_runs"]:
            raise Stop(f"all {exp['planned_runs']} planned runs are done. More would be optional stopping")
    for f in exp.get("data", []):
        if not (p.root / f).is_file() or not (p.root / f).stat().st_size:
            raise Stop(f"{f} does not exist or is empty. Report it as blocked; do not make a stand-in")
    uses = args.uses
    if args.kind == "analysis":
        uses = p.confirmed() if uses == ["confirmatory"] else uses
        if not uses or set(uses) - set(p.runs()):
            raise Stop("an analysis says which runs it reads: `--uses confirmatory`, or run ids from the ledger")
    before = p.digest("plan")

    def start(lines):
        taken = {e["id"] for e in lines}
        rid = args.id or f"r{len(taken) + 1:03d}"
        same = [e for e in lines if e["id"] == rid and e["event"] == "start"]
        if not re.fullmatch(r"[A-Za-z0-9][\w-]*", rid) or (same and not (args.kind == same[-1]["kind"] == "analysis")):
            raise Stop(f"id {rid!r} is taken or not a plain name. Only an analysis can be repeated under its id")
        return {"event": "start", "id": rid, "kind": args.kind, "at": now(), "command": command, "seed": args.seed,
                "uses": uses, "plan": before, "commit": commit, "dirty": dirty, "machine": machine()}

    rid = p.append(start)["id"]
    out = p.root / "results" / rid
    out.mkdir(parents=True, exist_ok=True)
    limit, began, status = args.timeout or exp.get("timeout_seconds"), time.monotonic(), "failed"
    env = {**os.environ, "PAPER_OUT": str(out), "PAPER_SEED": "" if args.seed is None else str(args.seed)}
    exit_code = None
    try:
        with open(out / "output.txt", "wb") as log:
            job = subprocess.Popen(command, cwd=p.root, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                exit_code = job.wait(limit)
                status = "ok" if exit_code == 0 else "failed"
            except BaseException as e:
                os.killpg(job.pid, signal.SIGKILL)
                job.wait()
                status = "timeout" if isinstance(e, subprocess.TimeoutExpired) else "aborted"
                if status == "aborted":
                    raise
    except OSError as e:
        (out / "output.txt").write_text(str(e))
    finally:
        if p.digest("plan") != before:
            status = "tampered"
        seconds = round(time.monotonic() - began, 3)
        outputs = {str(f.relative_to(p.root)): file_sha(f) for f in sorted(out.rglob("*")) if f.is_file()}
        p.append(lambda _: {"event": "end", "id": rid, "at": now(), "status": status, "exit": exit_code,
                            "seconds": seconds, "outputs": outputs})
    print(f"{rid}: {status} in {seconds} s, {len(outputs)} files in results/{rid}")
    if status != "ok":
        print((out / "output.txt").read_text(errors="replace")[-1500:])
    return 0 if status == "ok" else 1


def cmd_lean(p, args):
    formal = [c for c in p.claim_list() if c.get("kind") == "formal"]
    for cid, (kind, axioms, error) in (lean_report(p, formal) if formal else {}).items():
        print(f"{cid}\n  {error or kind}\n  axioms: {', '.join(sorted(axioms)) or 'none' if axioms is not None else 'unknown'}")
    print("Copy each type into proofs/STATEMENTS.md, next to the sentence it stands for." if formal else "No formal claims.")


def cmd_build(p, args):
    text, _ = macros(p)
    target = p.root / "paper/generated/claims.tex"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    results = evaluate(p, ["numbers", "build"], args)
    show(results)
    return code(results)


def cmd_check(p, args):
    if unknown := set(args.gates) - set(GATES):
        raise Stop(f"no such gate: {', '.join(sorted(unknown))}. Gates: {', '.join(GATES)}")
    results = evaluate(p, args.gates or no_paper(p, list(GATES)), args)
    show(results)
    if not args.gates:
        print("\n" + LIMIT)
    return code(results)


def main():
    ap = argparse.ArgumentParser(prog="paper.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-C", dest="where", default=".", metavar="DIR")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    add = lambda name, fn: (s := sub.add_parser(name), s.set_defaults(fn=fn, release=False))[0]
    s = add("init", cmd_init)
    s.add_argument("dir")
    s.add_argument("--experiment", action="store_true")
    s.add_argument("--theorem", action="store_true")
    add("status", cmd_status)
    s = add("sign", cmd_sign)
    s.add_argument("name", choices=SIGNOFFS)
    s.add_argument("--by", required=True)
    s = add("search", cmd_search)
    s.add_argument("query")
    s.add_argument("--from", dest="year", type=int)
    s.add_argument("--limit", type=int, default=15)
    add("cite", cmd_cite).add_argument("identifier")
    add("refs", cmd_refs).add_argument("keys", nargs="*")
    s = add("run", cmd_run)
    s.add_argument("--kind", choices=KINDS, required=True)
    s.add_argument("--seed", type=int)
    s.add_argument("--id")
    s.add_argument("--timeout", type=float)
    s.add_argument("--uses", nargs="+", default=[])
    s.add_argument("command", nargs=argparse.REMAINDER)
    add("lean", cmd_lean)
    add("build", cmd_build)
    s = add("check", cmd_check)
    s.add_argument("gates", nargs="*")
    s.add_argument("--release", action="store_true", help="look every cited reference up again")
    args = ap.parse_args()
    try:
        return (args.fn(args) if args.cmd == "init" else args.fn(Paper(args.where), args)) or 0
    except (Stop, NotChecked) as e:
        print(f"paper: {e}", file=sys.stderr)
        return 1 if isinstance(e, Stop) else 2


if __name__ == "__main__":
    sys.exit(main())
