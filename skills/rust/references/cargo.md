# Cargo, workspaces and dependencies

Treat a workspace as one product: one lockfile, versions and lints declared once at the root, and crates split only where there is a real boundary.

## Principles

- **Declare shared things once.** Dependencies, lints, edition and metadata belong in the workspace root.
- **Features only add.** Cargo merges features across the whole build, so a feature that removes or swaps behaviour will break someone.
- **Every dependency is code you ship.** You inherit its bugs, its build time and its maintainers. Choose with the same care as code you write.
- **Measure the build before tuning it.** `cargo build --timings` shows which crates are slow. Fix those.

## Rules

### 1. Put dependency versions in `[workspace.dependencies]` and inherit them.

One line to bump, and no duplicate versions in the tree.

Prefer:

```ini
# Cargo.toml (root)
[workspace]
members = ["crates/*"]
resolver = "3"

[workspace.package]
edition = "2024"
rust-version = "1.88"

[workspace.dependencies]
tokio = { version = "1", default-features = false }
serde = { version = "1", features = ["derive"] }

# crates/api/Cargo.toml
[dependencies]
tokio = { workspace = true, features = ["rt-multi-thread", "macros", "net"] }
serde.workspace = true
```

### 2. Set lints in `[workspace.lints]` and opt every member in.

Workspace lints do nothing for a crate that lacks `[lints] workspace = true`. Forget the line and the crate looks covered while it is not.

Prefer:

```ini
# root
[workspace.lints.clippy]
pedantic = { level = "warn", priority = -1 }
unwrap_used = "warn"

# every member
[lints]
workspace = true
```

### 3. Lay crates out flat under `crates/`.

A flat list is easy to scan and matches how Cargo sees the workspace. Nested crates hide dependencies in the folder tree.

### 4. Split a crate only at a real boundary.

Good reasons: a different set of dependencies, a different consumer, a proc macro, or a measured compile-time bottleneck. Each crate adds a manifest and friction. Twenty tiny crates with no boundary are slower to work in than one.

### 5. Default to `pub(crate)` and re-export the public API from the crate root.

A small, chosen surface is one you can change. Clippy's `unreachable_pub` lint keeps it honest.

### 6. Make every feature additive, and test them with `cargo hack`.

If two crates in a build enable different features of yours, Cargo turns on both. Features that exclude each other then fail to compile for someone else. `cargo hack check --each-feature` catches broken combinations.

### 7. Commit `Cargo.lock`, and build with `--locked` in CI and Docker.

The lockfile makes builds reproducible. `--locked` fails if it is out of date, where the default would quietly update it.

### 8. Declare `rust-version` and test it in CI.

A minimum supported Rust version you never build with is a guess. Libraries should stay a few releases behind stable. Applications can simply track stable.

### 9. Gate dependencies in CI with `cargo deny`.

One config checks known vulnerabilities, licences, banned crates, duplicate versions and where crates come from. Add `cargo machete` to catch dependencies you no longer use.

Prefer:

```ini
# deny.toml
[advisories]
yanked = "deny"

[licenses]
allow = ["MIT", "Apache-2.0", "BSD-3-Clause", "ISC", "Unicode-3.0"]

[bans]
multiple-versions = "warn"

[sources]
unknown-registry = "deny"
unknown-git = "deny"
```

### 10. Check a crate before you add it.

Look at the last release date, open issues, who publishes it and what it pulls in (`cargo tree`). Three lines of your own code beat a dependency that brings forty crates.

### 11. In Docker, cache dependencies with `cargo-chef`.

Without it, any source change rebuilds every dependency. With it, the dependency layer is reused until `Cargo.lock` changes.

Prefer:

```bash
FROM rust:1 AS chef
RUN cargo install cargo-chef --locked
WORKDIR /app

FROM chef AS planner
COPY . .
RUN cargo chef prepare --recipe-path recipe.json

FROM chef AS builder
COPY --from=planner /app/recipe.json .
RUN cargo chef cook --release --recipe-path recipe.json
COPY . .
RUN cargo build --release --locked
```

### 12. Automate releases.

`release-plz` opens a pull request with version bumps and a changelog, then publishes on merge. `cargo-dist` builds and uploads binaries. Versions edited by hand get out of step with tags.

## Anti-patterns

- **The same dependency version typed in every crate.** Versions drift and you compile duplicates. Fix: `[workspace.dependencies]`.
- **Everything `pub`.** Every internal detail becomes a promise. Fix: `pub(crate)` by default.
- **Micro-crates.** Slow navigation, version juggling and no faster builds. Fix: Modules, until a real boundary appears.
- **Default features on everywhere.** You compile and ship code you never call. Fix: `default-features = false` at the workspace level, features per member.
- **Wildcard or git dependencies in a release.** Builds stop being reproducible. Fix: Pinned crates.io versions and a lockfile.
- **Nightly-only flags in shared config.** The build breaks for everyone on stable. Fix: Keep experiments in your personal config.

## Decisions

- **One crate or a workspace?** One crate until you have a second thing to build: a CLI beside a server, a proc macro, a shared library.
- **How do I make builds faster?** Measure with `--timings` first. Then: fewer features, fewer proc macros, `sccache` in CI, and `debug = "line-tables-only"` in dev. On Linux, a faster linker (`lld` is now the default on x86_64, `mold` and `wild` are faster still).
- **`cargo deny` or `cargo audit`?** `cargo deny`. It runs the same advisory check and adds licences, bans and sources.
- **How do I cross-compile?** `cargo-zigbuild` for Linux targets, including a chosen glibc version, with no container. `cross` when you need the target's real system libraries.
- **Do I need `cargo vet`?** If your organisation must show that each dependency was reviewed. Otherwise `cargo deny` plus care in what you add is enough.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `cargo-deny` | use | Checks advisories, licences, bans and sources. |  |
| `cargo-machete` | use | Finds unused dependencies quickly. |  |
| `cargo-hack` | use | Checks each feature and feature combination. |  |
| `cargo-chef` | use | Caches dependency builds in Docker layers. |  |
| `release-plz` | use | Release pull requests, changelogs and publishing from CI. |  |
| `cargo-binstall` | use | Installs prebuilt binaries of cargo tools. |  |
| `bacon` | use | Runs check, clippy or tests on every save. |  |
| `cargo-audit` | alternative | Checks the lockfile against the RustSec advisory database. |  |
| `cargo-udeps` | alternative | Finds unused dependencies precisely. | Needs nightly. |
| `sccache` | alternative | Shared compiler cache for CI and teams. |  |
| `mold` | alternative | Very fast linker for Linux. `wild` is a newer one written in Rust. |  |
| `cargo-release` | alternative | Releases driven from your machine. |  |
| `cargo-zigbuild` | alternative | Cross-compilation using Zig as the linker. |  |
| `cargo-vet` | niche | Records and shares audits of dependencies. |  |
| `cross` | niche | Cross-compilation in containers. | Install from the repository. The crates.io release is from 2023. |
