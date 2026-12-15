#!/usr/bin/env python3
"""Regenerate references/*.md from data/handbook.json. Run after editing the data.

    python3 scripts/build.py           # write the reference files
    python3 scripts/build.py --check   # also parse every Rust sample with rustfmt
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HB = json.loads((ROOT / "data" / "handbook.json").read_text())
OUT = ROOT / "references"
VERDICT = {"default": "use", "alt": "alternative", "niche": "niche", "avoid": "AVOID"}
ORDER = list(VERDICT)


def fence(code, lang):
    return f"```{lang}\n{code}\n```\n"


def crate_table(rows):
    rows = sorted(rows, key=lambda c: ORDER.index(c["v"]))
    out = ["| Crate | Verdict | For | Note |", "|---|---|---|---|"]
    out += [f"| `{c['name']}` | {VERDICT[c['v']]} | {c['use']} | {c.get('note', '')} |" for c in rows]
    return "\n".join(out) + "\n"


def chapter(c):
    o = [f"# {c['title']}\n", c["thesis"] + "\n", "## Principles\n"]
    o += [f"- **{p}** {why}" for p, why in c["principles"]]
    o.append("\n## Rules\n")
    for i, r in enumerate(c["rules"], 1):
        o.append(f"### {i}. {r['rule']}\n\n{r['why']}\n")
        lang = r.get("lang", "rust")
        if r.get("bad"):
            o.append("Avoid:\n\n" + fence(r["bad"], lang))
        if r.get("good"):
            o.append("Prefer:\n\n" + fence(r["good"], lang))
    o.append("## Anti-patterns\n")
    o += [f"- **{n}.** {why} Fix: {fix}" for n, why, fix in c["anti"]]
    o.append("\n## Decisions\n")
    o += [f"- **{q}** {a}" for q, a in c["decisions"]]
    o.append("\n## Crates\n\nVerdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.\n")
    o.append(crate_table(c["crates"]))
    return "\n".join(o)


def tree(d, key, depth=0):
    n, pad = d["nodes"][key], "  " * depth
    if "answer" in n:
        return [f"{pad}  → **{n['answer']}**. {n['why']}"]
    out = [f"{pad}- {n['q']}"]
    for opt in n["options"]:
        out.append(f"{pad}  - {opt['label']}")
        out += tree(d, opt["next"], depth + 2)
    return out


def samples():
    for c in HB["chapters"]:
        for i, r in enumerate(c["rules"], 1):
            for kind in ("bad", "good"):
                if r.get(kind) and r.get("lang", "rust") == "rust":
                    yield f"{c['id']} rule {i} ({kind})", r[kind]


def parses(code):
    # shortcut: rustfmt only proves the sample parses, not that it type-checks;
    # upgrade to a scratch crate with real dependencies if samples start to rot.
    for src in (code, "fn _sample() {\n" + code + "\n}", "enum _Sample {\n" + code + "\n}"):
        p = subprocess.run(["rustfmt", "--edition", "2024", "--emit", "stdout"], input=src, capture_output=True, text=True)
        if p.returncode == 0:
            return True
    return False


def main():
    OUT.mkdir(exist_ok=True)
    for c in HB["chapters"]:
        (OUT / f"{c['id']}.md").write_text(chapter(c))

    seen, rows = set(), []
    for c in HB["chapters"]:
        for k in c["crates"]:
            if k["name"] not in seen:
                seen.add(k["name"])
                rows.append(f"| `{k['name']}` | {VERDICT[k['v']]} | {c['id']} | {k['use']} | {k.get('note', '')} |")
    (OUT / "crates.md").write_text(
        "# Crate index\n\nPrefer `scripts/rust.py recommend \"<job>\"` over reading this file. Verdicts date from December 2026.\n\n"
        "| Crate | Verdict | Chapter | For | Note |\n|---|---|---|---|---|\n" + "\n".join(rows) + "\n")

    s = ["# Starter stacks\n"]
    for st in HB["stacks"]:
        s.append(f"## {st['label']}\n\n| Job | Pick | Why |\n|---|---|---|")
        s += [f"| {j} | `{c}` | {w} |" for j, c, w in st["pick"]]
        s.append("")
    (OUT / "stacks.md").write_text("\n".join(s))

    d = ["# Decision trees\n"]
    for t in HB["deciders"].values():
        d += [f"## {t['title']}\n"] + tree(t, t["start"]) + [""]
    (OUT / "decisions.md").write_text("\n".join(d))

    r = ["# Review checklist\n\nReport each miss with the item it breaks and the file and line.\n"]
    for group, items in HB["checklist"]:
        r += [f"## {group}\n"] + [f"- [ ] {i}" for i in items] + [""]
    (OUT / "review.md").write_text("\n".join(r))
    print(f"wrote {len(HB['chapters']) + 4} files to {OUT}")

    if "--check" in sys.argv:
        bad = [name for name, code in samples() if not parses(code)]
        print(f"{sum(1 for _ in samples())} Rust samples parsed, {len(bad)} failed")
        for b in bad:
            print("  FAIL", b)
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
