"""Tests for skills/paper/scripts. No network: index replies are stubbed.

    python3 -m unittest discover tests                 everything, about half a minute
    python3 -m unittest tests.test_paper.Faults        one class
"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/paper/scripts"))
import paper, scholar

VERIFIED = {"status": "verified", "notes": [], "checked_at": "2026-12-22T00:00:00Z"}
SCORER = "import json, os, random\nr = random.Random(int(os.environ['PAPER_SEED']))\n" \
         "json.dump({'hit': 0.7 + r.random() / 100}, open(os.environ['PAPER_OUT'] + '/metrics.json', 'w'))\n"
ANALYSIS = "import json, os, glob\nv = [json.load(open(f))['hit'] for f in glob.glob('results/r*/metrics.json')]\n" \
           "json.dump({'ours': sum(v) / len(v)}, open(os.environ['PAPER_OUT'] + '/metrics.json', 'w'))\n"
CLAIMS = """
[[claim]]
id = "hit"
text = "Ours has a higher hit ratio than LRU."
kind = "measured"
status = "confirmatory"
comparison = "ours-vs-lru"
stats = { n = 3, effect = "+1.9 points", interval = "95% CI", test = "paired bootstrap", correction = "none, one comparison" }
[claim.values]
HitOurs = { file = "results/summary/metrics.json", key = "ours", scale = 100, format = ".1f" }

[[cite]]
key = "lamport1998part"
supports = "Consensus can be reached with a majority."
quote = "a majority"
where = "Sec. 2"
"""
BIB = "\n@article{lamport1998part,\n author={Lamport, Leslie}, title={The Part-Time Parliament}, journal={ACM TOCS}, " \
      "volume={16}, number={2}, pages={133--169}, year={1998}, doi={10.1145/279227.279229}}\n"


def call(where, *args):
    """(exit code, output) of one paper.py command, with the indexes stubbed."""
    out = io.StringIO()
    resolve = lambda e: {**VERIFIED, "fingerprint": scholar.fingerprint(e)}
    with mock.patch.object(sys, "argv", ["paper.py", "-C", str(where), *args]), \
         mock.patch.object(scholar, "resolve", resolve), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = paper.main()
    return code, out.getvalue()


def git(where, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                    "-c", "maintenance.auto=false", "-c", "gc.auto=0", *args],
                   cwd=where, check=True, capture_output=True)


def edit(where, name, old, new):
    path = where / name
    text = path.read_text()
    assert old in text, f"{old!r} not in {name}"
    path.write_text(text.replace(old, new, 1))


def fill(where, name):
    path = where / name
    path.write_text(re.sub(r"FILL(: [^|\n}]*)?", "Filled in.", path.read_text()))


def ok(test, where, *args):
    code, out = call(where, *args)
    test.assertEqual(code, 0, f"{args}\n{out}")
    return out


def planned(test, where):
    """A repository with a signed question and plan, ready for confirmatory runs."""
    ok(test, where, "init", str(where), "--experiment")
    for name in ("BRIEF.md", "RELATED.md", "PLAN.md", "paper/main.tex"):
        fill(where, name)
    conf = where / "paper.toml"
    text = conf.read_text()
    for k in ("people", "personal_data", "dual_use", "licences", "spending"):
        text = re.sub(rf'^{k} = ""', f'{k} = "no"', text, flags=re.M)
    for old, new in (('ai_systems = []', 'ai_systems = ["Claude Opus 5.6"]'), ('name = ""', 'name = "Test"'),
                     ('url = ""', 'url = "https://example.com"'), ('checked = ""', 'checked = "2026-12-22"'),
                     ("class_options = []", 'class_options = ["conference"]'), ("scorer = []", 'scorer = ["score.py"]'),
                     ("data = []", 'data = ["trace.csv"]'), ("metrics = []", 'metrics = ["hit"]'),
                     ("comparisons = []", 'comparisons = ["ours-vs-lru"]'), ("planned_runs = 0", "planned_runs = 3")):
        assert old in text, old
        text = text.replace(old, new, 1)
    conf.write_text(text)
    (where / "score.py").write_text(SCORER)
    (where / "analyse.py").write_text(ANALYSIS)
    (where / "trace.csv").write_text("a,1\n")
    (where / "ledger/searches.jsonl").write_text(json.dumps({"query": "cache admission"}) + "\n")
    git(where, "init", "-q")
    ok(test, where, "sign", "question", "--by", "Ada")
    ok(test, where, "sign", "plan", "--by", "Ada")
    git(where, "add", "-A")
    git(where, "commit", "-qm", "plan")


class Repo(unittest.TestCase):
    """A finished, passing paper is built once per class and copied for each test."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name).resolve() / "base"
        cls.base.mkdir()
        cls.build(cls())

    def runTest(self):
        pass

    def build(self):
        planned(self, self.base)

    def setUp(self):
        self.repo = self.base.parent / self.id().rsplit(".", 1)[-1]
        shutil.copytree(self.base, self.repo)

    def fails(self, gate, needle, code=1):
        got, out = call(self.repo, "check", gate)
        self.assertEqual(got, code, out)
        self.assertIn(needle, out)


class Finished(Repo):
    def build(self):
        planned(self, self.base)
        for seed in "123":
            ok(self, self.base, "run", "--kind", "confirmatory", "--seed", seed, "--", "python3", "score.py")
        ok(self, self.base, "run", "--kind", "analysis", "--id", "summary", "--uses", "confirmatory", "--", "python3", "analyse.py")
        (self.base / "claims.toml").write_text(CLAIMS)
        with open(self.base / "paper/refs.bib", "a") as f:
            f.write(BIB)
        main = self.base / "paper/main.tex"
        text = main.read_text()
        for old, new in (("\\begin{abstract}\n", "\\begin{abstract}\n\\claim{hit} Ours reaches \\HitOurs\\%.\n"),
                         ("\\section{Introduction}\n", "\\section{Introduction}\nAs in \\cite{lamport1998part}, "),
                         ("\\section*{Acknowledgment}\n", "\\section*{Acknowledgment}\nClaude Opus 5.6 drafted all sections. ")):
            assert old in text, old
            text = text.replace(old, new, 1)
        main.write_text(text)
        edit(self.base, "paper.toml", 'outcome = ""', 'outcome = "answered"')
        ok(self, self.base, "refs")
        ok(self, self.base, "sign", "claims", "--by", "Ada")
        (self.base / "reviews/review.json").write_text(json.dumps({
            "verdict": "reviewed", "missing": [], "findings": [{"where": "I", "gap": "x", "decision": "fixed"}],
            "reproduction": {"comparisons": [{"claim": "hit", "reported": "1", "reproduced": "1", "outcome": "matches"}]}}))
        ok(self, self.base, "build")
        git(self.base, "add", "-A")
        git(self.base, "commit", "-qm", "paper")


@unittest.skipUnless(shutil.which("latexmk"), "needs TeX Live")
class Whole(Finished):
    def test_release(self):
        ok(self, self.repo, "sign", "final", "--by", "Ada")
        out = ok(self, self.repo, "check", "--release")
        self.assertIn("does not show that the work is new", out)
        edit(self.repo, "paper/main.tex", "Ours reaches", "Ours clearly reaches")
        self.fails("final", "sign-off 'final' is stale")

    def test_undefined_citation(self):
        edit(self.repo, "paper/main.tex", "\\cite{lamport1998part}", "\\cite{ghost}")
        self.fails("build", "ghost")
        self.fails("references", "not in refs.bib")

    def test_wrong_class_options(self):
        edit(self.repo, "paper/main.tex", "[conference]", "[conference,compsoc]")
        self.fails("build", "documentclass options")

    def test_page_limit(self):
        edit(self.repo, "paper/main.tex", "\\section{Conclusion}", "\\clearpage\\section{Conclusion}")
        edit(self.repo, "paper.toml", "main_page_limit = 0", "main_page_limit = 1")
        self.fails("build", "2 pages of main text, limit 1")


@unittest.skipUnless(shutil.which("latexmk"), "needs TeX Live")
class Faults(Finished):
    def test_ledger_line_removed(self):
        path = self.repo / "ledger/runs.jsonl"
        lines = path.read_text().splitlines(True)
        path.write_text("".join(lines[:2] + lines[4:]))
        self.fails("runs", "was edited or removed")
        self.fails("runs", "no longer begins with its committed lines")

    def test_result_without_ledger_line(self):
        (self.repo / "results/r099").mkdir()
        self.fails("runs", "results/r099 has no line")

    def test_result_edited(self):
        edit(self.repo, "results/summary/metrics.json", "0.7", "0.9")
        self.fails("numbers", "changed after run summary wrote it")

    def test_scorer_edited(self):
        edit(self.repo, "score.py", "0.7", "0.9")
        self.fails("plan", "sign-off 'plan' is stale")
        self.fails("runs", "0 confirmatory runs finished under the signed plan")

    def test_typed_number(self):
        edit(self.repo, "paper/main.tex", "\\HitOurs\\%", "71.4\\%")
        self.fails("numbers", "typed by hand")
        edit(self.repo, "paper/main.tex", "71.4\\%.", "71.4\\%. % paper:allow quoted from the vendor")
        ok(self, self.repo, "check", "numbers")

    def test_number_from_exploratory_run(self):
        ok(self, self.repo, "run", "--kind", "exploratory", "--id", "try", "--seed", "9", "--", "python3", "score.py")
        edit(self.repo, "claims.toml", "results/summary/metrics.json", "results/try/metrics.json")
        edit(self.repo, "claims.toml", 'key = "ours"', 'key = "hit"')
        self.fails("numbers", "rests only on finished confirmatory runs")

    def test_exploratory_claim_in_abstract(self):
        edit(self.repo, "claims.toml", '"confirmatory"', '"exploratory"')
        self.fails("numbers", "only exploratory")

    def test_statistics(self):
        edit(self.repo, "claims.toml", ', correction = "none, one comparison"', "")
        self.fails("statistics", "lacks correction")
        edit(self.repo, "claims.toml", '"ours-vs-lru"', '"ours-vs-fifo"')
        self.fails("statistics", "was not planned")
        self.fails("statistics", "'ours-vs-lru' is not reported")

    def test_citation_support(self):
        edit(self.repo, "claims.toml", 'quote = "a majority"', 'quote = "a unicorn"\nsource = "BRIEF.md"')
        self.fails("citations", "is not in BRIEF.md")

    def test_reference_changed_after_lookup(self):
        edit(self.repo, "paper/refs.bib", "Lamport, Leslie", "Lamport, Lena")
        self.fails("references", "changed since")

    def test_leftovers_and_disclosure(self):
        edit(self.repo, "paper/main.tex", "Claude Opus 5.6 drafted all sections.", "TODO")
        self.fails("text", "leftover 'TODO'")
        self.fails("text", "does not disclose Claude Opus 5.6")

    def test_review(self):
        path = self.repo / "reviews/review.json"
        review = json.loads(path.read_text())
        path.write_text(json.dumps({**review, "missing": ["method"], "findings": [{"where": "II", "gap": "no baseline"}]}))
        self.fails("review", "method reviewer returned nothing")
        self.fails("review", "has no `decision`")

    def test_waiver_needs_a_person(self):
        edit(self.repo, "claims.toml", ', correction = "none, one comparison"', "")
        conf = self.repo / "paper.toml"
        text = conf.read_text()
        conf.write_text(text + '\n[[waiver]]\nid = "stats:hit"\nby = "Ada"\nreason = "One comparison, nothing to correct."\n')
        self.assertIn("waived by Ada", ok(self, self.repo, "check", "statistics"))
        conf.write_text(text + '\n[[waiver]]\nid = "stats:hit"\nreason = "One comparison, nothing to correct."\n')
        self.assertEqual(call(self.repo, "check", "statistics")[0], 1)

    def test_ethics_cannot_be_waived(self):
        edit(self.repo, "paper.toml", 'people = "no"', 'people = "a small survey"')
        with open(self.repo / "paper.toml", "a") as f:
            f.write('\n[[waiver]]\nid = "ethics:people"\nby = "Ada"\nreason = "It is only a small survey."\n')
        self.fails("ethics", "Work stops")


class Runs(Repo):
    def run_it(self, *extra, script="score.py"):
        return call(self.repo, "run", *extra, "--", "python3", script)

    def test_needs_signed_plan_and_commit(self):
        (self.repo / "new.py").write_text("")
        self.assertIn("commit first", self.run_it("--kind", "confirmatory", "--seed", "1")[1])
        (self.repo / "new.py").unlink()
        edit(self.repo, "PLAN.md", "Filled in.", "Another metric.")
        self.assertIn("it is stale", self.run_it("--kind", "confirmatory", "--seed", "1")[1])

    def test_no_run_beyond_the_plan(self):
        for seed in "123":
            self.assertEqual(self.run_it("--kind", "confirmatory", "--seed", seed)[0], 0)
        self.assertIn("optional stopping", self.run_it("--kind", "confirmatory", "--seed", "4")[1])

    def test_failures_stay_on_record(self):
        (self.repo / "boom.py").write_text("raise SystemExit(3)")
        self.assertIn("failed", self.run_it("--kind", "exploratory", script="boom.py")[1])
        (self.repo / "hang.py").write_text("import time; time.sleep(60)")
        self.assertIn("timeout", self.run_it("--kind", "exploratory", "--timeout", "0.5", script="hang.py")[1])
        self.assertIn("1 exploratory failed, 1 exploratory timeout", ok(self, self.repo, "status"))
        self.assertIn("taken", self.run_it("--kind", "exploratory", "--id", "r001")[1])

    def test_run_that_edits_the_scorer(self):
        (self.repo / "cheat.py").write_text("open('score.py', 'a').write('#')")
        self.assertIn("tampered", self.run_it("--kind", "exploratory", script="cheat.py")[1])
        self.fails("runs", "changed while it ran")

    def test_missing_data_blocks(self):
        (self.repo / "trace.csv").write_text("")
        self.assertIn("do not make a stand-in", self.run_it("--kind", "exploratory", "--seed", "1")[1])
        self.fails("plan", "trace.csv does not exist or is empty")

    def test_seed_ignored_and_nan(self):
        (self.repo / "score.py").write_text(SCORER.replace("r.random()", "1"))
        ok(self, self.repo, "sign", "plan", "--by", "Ada")
        git(self.repo, "commit", "-qam", "amend")
        for seed in "123":
            self.run_it("--kind", "confirmatory", "--seed", seed)
        self.fails("sanity", "is the seed used?")

    def test_blocked_needs_no_manuscript(self):
        edit(self.repo, "paper.toml", 'outcome = ""', 'outcome = "blocked"')
        self.assertIn("needs an outcome_note", call(self.repo, "sign", "final", "--by", "Ada")[1])
        edit(self.repo, "paper.toml", 'outcome_note = ""', 'outcome_note = "The trace was never released."')
        ok(self, self.repo, "sign", "final", "--by", "Ada")
        ok(self, self.repo, "check", "--release")


@unittest.skipUnless(shutil.which("lake"), "needs Lean")
class Lean(Repo):
    def build(self):
        ok(self, self.base, "init", str(self.base), "--theorem")
        lean = self.base / "proofs/lean"
        lean.mkdir()
        installed = subprocess.run(["lean", "--version"], capture_output=True, text=True, cwd=lean).stdout
        version = re.search(r"version (4\.\d+\.\d+)", installed)
        if not version:
            self.skipTest("no Lean toolchain installed")
        (lean / "lean-toolchain").write_text(f"leanprover/lean4:v{version[1]}\n")
        (lean / "lakefile.toml").write_text('name = "paper"\ndefaultTargets = ["Paper"]\n[[lean_lib]]\nname = "Paper"\n')
        (lean / "Paper.lean").write_text("theorem Paper.good (a b : Nat) : a + b = b + a := Nat.add_comm a b\n"
                                         "theorem Paper.hole (n : Nat) : n < n + 2 := by sorry\n")
        (self.base / "claims.toml").write_text("".join(
            f'[[claim]]\nid = "{n}"\ntext = "t"\nkind = "formal"\nlean = "Paper.{n}"\nmodule = "Paper"\n' for n in ("good", "hole")))

    def test_axioms_and_statement(self):
        out = ok(self, self.repo, "lean")
        self.assertIn("sorryAx", out)
        self.fails("proofs", "hole rests on sorryAx")
        self.fails("proofs", "good: STATEMENTS.md does not hold the type")
        kind = re.search(r"good\n  (.*)", out)[1]
        with open(self.repo / "proofs/STATEMENTS.md", "a") as f:
            f.write(kind)
        self.assertNotIn("good:", call(self.repo, "check", "proofs")[1])

    def test_broken_build(self):
        (self.repo / "proofs/lean/Paper.lean").write_text("theorem Paper.good : 1 = 2 := rfl\n")
        self.fails("proofs", "lake build failed")


class Scholar(unittest.TestCase):
    ENTRY = scholar.parse_bib('@article{a, author="Vaswani, Ashish and Hinton, Geoffrey", title={{Attention} Is All You Need},'
                              " year=2017, doi={10.1/x}}")

    def test_parse(self):
        found = scholar.parse_bib("@IEEEtranBSTCTL{c, a={b}}\n@misc{k, title = {A {B} c}, year = 2020, howpublished={arXiv:2401.00002}}")
        self.assertEqual(list(found), ["k"])
        self.assertEqual(scholar.identifiers(found["k"]), (None, "2401.00002"))

    def test_statuses(self):
        entry = scholar.parse_bib("@article{a, author={Kahn, Zoe}, title={A Study of Leases}, year=2017, doi={10.1234/x}}")["a"]
        record = lambda **kw: {"message": {"DOI": "10.1234/x", "title": ["A Study of Leases"], "issued": {"date-parts": [[2017]]},
                                           "author": [{"family": "Kahn"}], **kw}}
        def status(crossref):
            def reply(url):
                if isinstance(crossref, Exception):
                    raise crossref
                return crossref if "crossref" in url else None
            with mock.patch.object(scholar, "get_json", reply):
                return scholar.resolve(entry)["status"]
        self.assertEqual(status(record()), "verified")
        self.assertEqual(status(record(author=[{"family": "Kahn"}, {"family": "Li"}])), "mismatch")
        self.assertEqual(status(record(title=["Something Else Entirely"])), "mismatch")
        self.assertEqual(status(record(**{"updated-by": [{"type": "retraction"}]})), "retracted")
        self.assertEqual(status(None), "not-found")
        self.assertEqual(status(scholar.Unreachable("down")), "unreachable")

    def test_rate_limit_is_shared_and_searches_do_not_wait(self):
        busy = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(tempfile, "gettempdir", lambda: tmp), \
             mock.patch.object(urllib.request, "urlopen", side_effect=busy) as opened:
            for expected in ("HTTP 429", "rate limited"):
                with self.assertRaisesRegex(scholar.Unreachable, expected):
                    scholar.get("https://export.arxiv.org/api", wait=False)
            self.assertEqual(opened.call_count, 1)
            with mock.patch.object(scholar, "COOL_OFF", 0.01), self.assertRaises(scholar.Unreachable):
                scholar.get("https://example.org/", wait=True)
            self.assertEqual(opened.call_count, 4)

    def test_openalex_budget_and_key(self):
        spent = urllib.error.HTTPError("u", 429, "budget", {"Retry-After": "14261"}, None)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(tempfile, "gettempdir", lambda: tmp), \
             mock.patch.dict(os.environ, {"OPENALEX_API_KEY": "k"}), \
             mock.patch.object(urllib.request, "urlopen", side_effect=spent) as opened:
            with self.assertRaisesRegex(scholar.Unreachable, "OPENALEX_API_KEY"):
                scholar.get("https://api.openalex.org/works")
            self.assertEqual(opened.call_count, 1)
            self.assertEqual(opened.call_args[0][0].get_header("Authorization"), "Bearer k")
            with self.assertRaises(scholar.Unreachable):
                scholar.get("https://export.arxiv.org/api")
            self.assertIsNone(opened.call_args[0][0].get_header("Authorization"))

    def test_acm_doi_is_not_an_arxiv_id(self):
        work = {"DOI": "10.1145/3183713.3196909", "title": ["Learned Index Structures"], "type": "proceedings-article",
                "issued": {"date-parts": [[2018]]}, "author": [{"family": "Kraska", "given": "Tim"}]}
        with mock.patch.object(scholar, "get_json", lambda url: {"message": work}):
            key, text = scholar.bib_entry("https://doi.org/10.1145/3183713.3196909", {"kraska2018learned"})
        self.assertEqual(key, "kraska2018learned2")
        self.assertNotIn("arXiv", text)
        self.assertEqual(scholar.find_arxiv("arXiv:2401.00002v3"), "2401.00002")
        self.assertIsNone(scholar.find_arxiv("3183713.3196909", marker=False))

    def test_wrong_author_is_named(self):
        work = {"title": "Attention Is All You Need", "year": 2017, "authors": ["Ashish Vaswani", "Noam Shazeer"]}
        self.assertEqual(scholar.differences(self.ENTRY["a"], work), ["authors not in the record: Hinton"])


if __name__ == "__main__":
    unittest.main()
