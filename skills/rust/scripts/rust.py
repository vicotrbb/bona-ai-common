#!/usr/bin/env python3
"""Helpers for the bona:rust skill. Standard library only, Python 3.11+.

    rust.py detect [dir]            what this project is, which references to read, deps to replace
    rust.py recommend "<job>"       crates for a job, with verdicts
    rust.py crate <name>...         live facts from crates.io and OSV (sends the crate names out)
    rust.py new <stack> <name>      scaffold a project with the stack's crates and the lint block
    rust.py check [dir]             fmt, clippy, tests, advisories: the definition of done
    rust.py selftest                offline checks of this script
"""
import json, re, shutil, subprocess, sys, tomllib, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HB = json.loads((ROOT / "data" / "handbook.json").read_text())
VERDICT = {"default": "use", "alt": "alternative", "niche": "niche", "avoid": "AVOID"}
ORDER = list(VERDICT)
# Present in nearly every project, so they say nothing about what the project is.
COMMON = {"serde", "serde-json", "anyhow", "thiserror", "tracing", "futures", "bytes", "log"}

# `new` stacks: cargo-add arguments per crate. Latest versions are resolved at run time.
STACKS = {
    "api": ("HTTP API", "--bin", [
        "tokio -F full", "axum", "tower-http -F trace,timeout", "sqlx -F runtime-tokio,postgres",
        "serde -F derive", "serde_json", "thiserror", "anyhow", "reqwest -F json",
        "tracing", "tracing-subscriber", "--dev testcontainers"]),
    "cli": ("CLI tool", "--bin", [
        "clap -F derive", "anyhow", "anstream", "indicatif", "serde -F derive", "toml",
        "--dev assert_cmd", "--dev insta"]),
    "tui": ("Terminal UI", "--bin", ["ratatui", "crossterm", "color-eyre"]),
    "game": ("Game or 3D", "--bin", ["bevy"]),
    "data": ("Data pipeline", "--bin", ["polars -F lazy,parquet", "rayon", "anyhow"]),
    "lib": ("Library crate", "--lib", ["thiserror"]),
}


def crates():
    """Every crate row once, tagged with the chapters that list it."""
    out = {}
    for c in HB["chapters"]:
        for k in c["crates"]:
            row = out.setdefault(k["name"], {**k, "chapters": []})
            row["chapters"].append(c["id"])
    return out


def norm(name):
    return name.lower().replace("_", "-")


# ---------------------------------------------------------------- detect

def manifests(root):
    return [p for p in root.rglob("Cargo.toml") if "target" not in p.parts and ".git" not in p.parts]


def dependencies(manifest):
    data = tomllib.loads(manifest.read_text())
    tables = [data, data.get("workspace", {}), *data.get("target", {}).values()]
    deps = set()
    for t in tables:
        for key in ("dependencies", "dev-dependencies", "build-dependencies"):
            for name, spec in t.get(key, {}).items():
                deps.add(norm(spec.get("package", name) if isinstance(spec, dict) else name))
    return deps, data


def detect(root):
    found = manifests(root)
    if not found:
        return None
    deps, facts = set(), []
    for m in found:
        d, data = dependencies(m)
        deps |= d
        if "cdylib" in data.get("lib", {}).get("crate-type", []):
            facts.append(f"{m.parent.name}: builds a cdylib (FFI or wasm)")
        if "workspace" in data:
            facts.append(f"workspace with {len(found) - 1} member manifest(s)")
        edition = data.get("package", {}).get("edition")
        if isinstance(edition, str) and edition < "2024":
            facts.append(f"{m.parent.name}: edition {edition} (2024 is current)")
    rs = [p for p in root.rglob("*.rs") if "target" not in p.parts]
    text = {p: p.read_text(errors="ignore") for p in rs}
    no_std = any("#![no_std]" in t for t in text.values())
    unsafe_files = sum(1 for t in text.values() if re.search(r"\bunsafe\s*(\{|fn|impl|extern)", t))

    index = crates()
    by_name = {norm(n): row for n, row in index.items()}
    hits = {}
    for d in deps - COMMON:
        for ch in by_name.get(d, {}).get("chapters", []):
            hits.setdefault(ch, []).append(d)
    if no_std:
        hits.setdefault("embedded", []).append("#![no_std]")
    if unsafe_files:
        hits.setdefault("unsafe", []).append(f"unsafe in {unsafe_files} file(s)")
    ranked = sorted(hits.items(), key=lambda kv: -len(kv[1]))[:6]
    replace = sorted((d, by_name[d]) for d in deps if by_name.get(d, {}).get("v") == "avoid")
    return {"manifests": len(found), "deps": len(deps), "facts": facts, "refs": ranked, "replace": replace}


def cmd_detect(args):
    root = Path(args[0] if args else ".").resolve()
    r = detect(root)
    if r is None:
        sys.exit(f"no Cargo.toml under {root}. For a new project: rust.py new <stack> <name>")
    print(f"{r['manifests']} manifest(s), {r['deps']} distinct dependencies")
    for f in r["facts"]:
        print("  " + f)
    print("\nRead these references (most relevant first):")
    for ch, why in r["refs"]:
        print(f"  references/{ch}.md   <- {', '.join(sorted(why)[:6])}")
    if not r["refs"]:
        print("  none matched; pick by task from the table in SKILL.md")
    if r["replace"]:
        print("\nDependencies to replace:")
        for name, row in r["replace"]:
            print(f"  {name}: {row.get('note') or row['use']}")
    else:
        print("\nNo dependency is on the avoid list.")


# ---------------------------------------------------------------- recommend

def words(s):
    # Drop a plural "s" so "apis" matches "api".
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", s.lower())}


def recommend(query):
    q = words(query)
    titles = {c["id"]: c["title"] for c in HB["chapters"]}
    scored = []
    for name, row in crates().items():
        score = (3 * len(q & words(name)) + 2 * len(q & words(row["use"]))
                 + len(q & words(row.get("note", "")))
                 + len(q & words(" ".join(titles[c] for c in row["chapters"]))))
        if score:
            scored.append((-score, ORDER.index(row["v"]), name, row))
    stacks = [s for s in HB["stacks"] if q <= words(s["label"]) or q >= words(s["label"])]
    return sorted(scored)[:12], stacks


def cmd_recommend(args):
    if not args:
        sys.exit('usage: rust.py recommend "<job>"   e.g. "http client", "embedded logging"')
    rows, stacks = recommend(" ".join(args))
    for s in stacks:
        print(f"Stack: {s['label']}")
        for job, pick, why in s["pick"]:
            print(f"  {job:<22} {pick:<28} {why}")
        print()
    if not rows and not stacks:
        sys.exit("no match. Try other words, or grep references/crates.md")
    for _, _, name, row in rows:
        note = f"  ({row['note']})" if row.get("note") else ""
        print(f"{VERDICT[row['v']]:<12} {name:<24} {row['use']}{note}  [{', '.join(row['chapters'])}]")
    print("\nVerdicts date from December 2026. Confirm with: rust.py crate <name>")


# ---------------------------------------------------------------- crate (live)

def fetch(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"User-Agent": "bona-rust-skill", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def cmd_crate(args):
    if not args:
        sys.exit("usage: rust.py crate <name>...")
    local = {norm(n): r for n, r in crates().items()}
    for name in args:
        try:
            data = fetch(f"https://crates.io/api/v1/crates/{name}")
        except Exception as e:
            print(f"{name}: lookup failed ({e})\n")
            continue
        c, versions = data["crate"], data["versions"]
        latest = c.get("max_stable_version") or c["max_version"]
        v = next((x for x in versions if x["num"] == latest), versions[0])
        print(f"{c['name']} {latest}")
        print(f"  released      {v['created_at'][:10]}   (crate updated {c['updated_at'][:10]})")
        print(f"  downloads     {c['recent_downloads']:,} in 90 days, {c['downloads']:,} total")
        print(f"  msrv          {v.get('rust_version') or 'not declared'}   license {v.get('license') or '?'}")
        if v.get("yanked"):
            print("  YANKED        the latest version is yanked")
        if c.get("repository"):
            print(f"  repository    {c['repository']}")
        try:
            vulns = fetch("https://api.osv.dev/v1/query",
                          {"version": latest, "package": {"name": c["name"], "ecosystem": "crates.io"}}).get("vulns", [])
            print(f"  advisories    {len(vulns)} affecting {latest}")
            for a in vulns:
                print(f"    {a['id']}: {a.get('summary', '')}")
        except Exception as e:
            print(f"  advisories    lookup failed ({e})")
        row = local.get(norm(name))
        if row:
            print(f"  handbook      {VERDICT[row['v']]}: {row['use']} {row.get('note', '')}")
        else:
            print("  handbook      not listed; judge it by release date, downloads and advisories")
        print()


# ---------------------------------------------------------------- new

def lint_block():
    return (ROOT / "assets" / "lints.toml").read_text()


def cmd_new(args):
    if len(args) != 2 or args[0] not in STACKS:
        print("usage: rust.py new <stack> <name>\n")
        for key, (label, _, adds) in STACKS.items():
            print(f"  {key:<5} {label:<14} {', '.join(a.split()[-1] if a.startswith('--dev') else a.split()[0] for a in adds)}")
        print("\nOther stacks (desktop, web front end, embedded, FFI) start from their own templates. See references/stacks.md")
        sys.exit(2)
    label, kind, adds = STACKS[args[0]]
    dest = Path(args[1])
    subprocess.run(["cargo", "new", kind, str(dest)], check=True)
    skipped = []
    for a in adds:
        if subprocess.run(["cargo", "add", "--quiet", *a.split()], cwd=dest).returncode:
            skipped.append(a)
    with open(dest / "Cargo.toml", "a") as f:
        f.write("\n" + lint_block())
    shutil.copy(ROOT / "assets" / "clippy.toml", dest / "clippy.toml")
    print(f"\ncreated {dest} ({label}) with the lint block and clippy.toml")
    if skipped:
        print("could not add (add by hand): " + "; ".join(skipped))
    print("next: read the references `rust.py detect` names, then `rust.py check`")


# ---------------------------------------------------------------- check

def cmd_check(args):
    root = Path(args[0] if args else ".").resolve()
    has = lambda sub: subprocess.run(["cargo", sub, "--version"], capture_output=True).returncode == 0
    steps = [
        ("format", ["cargo", "fmt", "--all", "--check"]),
        ("clippy", ["cargo", "clippy", "--workspace", "--all-targets", "--all-features", "--", "-D", "warnings"]),
    ]
    if has("nextest"):
        steps += [("tests", ["cargo", "nextest", "run", "--workspace", "--all-features", "--no-tests=pass"]),
                  ("doctests", ["cargo", "test", "--workspace", "--doc", "--all-features"])]
        # `cargo test --doc` errors on a project with no library target.
        if not any((m.parent / "src" / "lib.rs").exists() or "[lib]" in m.read_text() for m in manifests(root)):
            steps.pop()
    else:
        steps.append(("tests", ["cargo", "test", "--workspace", "--all-features"]))
    notes = []
    if has("deny") and (root / "deny.toml").exists():
        steps.append(("cargo-deny", ["cargo", "deny", "check"]))
    elif has("audit"):
        steps.append(("cargo-audit", ["cargo", "audit"]))
    else:
        notes.append("advisories not checked: install cargo-deny or cargo-audit")
    failed = []
    for name, cmd in steps:
        print(f"\n== {name}: {' '.join(cmd)}", flush=True)
        if subprocess.run(cmd, cwd=root).returncode:
            failed.append(name)
    r = detect(root)
    if r and any(ch == "unsafe" for ch, _ in r["refs"]):
        notes.append("this code has `unsafe`: also run `cargo +nightly miri test`")
    print()
    for n in notes:
        print("note: " + n)
    print("FAILED: " + ", ".join(failed) if failed else "all checks passed")
    sys.exit(1 if failed else 0)


# ---------------------------------------------------------------- selftest

def cmd_selftest(_):
    import tempfile
    rows, stacks = recommend("http api")
    assert any(s["label"] == "HTTP API" for s in stacks)
    rows, _ = recommend("web framework")
    assert any(name == "axum" for _, _, name, _ in rows), [r[2] for r in rows]
    assert recommend("zzzz qqqq") == ([], [])
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "src").mkdir()
        (root / "Cargo.toml").write_text(
            '[package]\nname = "t"\nedition = "2021"\n[dependencies]\naxum = "0.8"\n'
            'tokio = { version = "1", features = ["full"] }\nlazy_static = "1"\n'
            'renamed = { package = "structopt", version = "0.3" }\n')
        (root / "src" / "main.rs").write_text("fn main() { unsafe { core::hint::unreachable_unchecked() } }")
        r = detect(root)
        refs = dict(r["refs"])
        assert "web" in refs and "async" in refs and "unsafe" in refs, refs
        assert [n for n, _ in r["replace"]] == ["lazy-static", "structopt"], r["replace"]
        assert any("edition 2021" in f for f in r["facts"])
        assert detect(root / "src") is None
    known = {norm(n) for n in crates()}
    for key, (label, _, adds) in STACKS.items():
        assert any(s["label"] == label for s in HB["stacks"]), label
    assert "[lints.clippy]" in lint_block()
    print(f"selftest ok ({len(known)} crates, {len(HB['chapters'])} chapters)")


COMMANDS = {"detect": cmd_detect, "recommend": cmd_recommend, "crate": cmd_crate,
            "new": cmd_new, "check": cmd_check, "selftest": cmd_selftest}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]](sys.argv[2:])
