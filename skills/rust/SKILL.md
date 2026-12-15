---
name: rust
description: Use whenever you write, change, review, debug or design Rust code, pick or audit a crate, or start a Rust project - APIs and services, async and streams, CLIs and TUIs, WebAssembly, graphics and games, embedded and no_std, data and ML, unsafe and FFI, performance, testing, Cargo workspaces and production readiness
---

Write Rust well. $ARGUMENTS

This skill is ten rules that apply to every change, twenty reference files you read only when the
task needs them, and one script that looks things up so you do not guess. All paths below are
relative to this skill's base directory, shown above when the skill loads.

A repository's own rules (its `CLAUDE.md`, `AGENTS.md` or a house Rust skill) win over this one
wherever they disagree.

## The ten rules

1. **Decide who owns each value before you write the code.** Borrow in parameters, own in structs. Most borrow checker errors are this question left unanswered.
2. **Put the rules about your data into types.** A newtype with a private field and a checked constructor is validated once. A `String` is validated wherever someone remembers.
3. **Libraries return typed errors. Applications add context and report once.** `thiserror` where code reacts, `anyhow` where a person reads. Panics are for bugs.
4. **Never block an async worker, and never hold a lock across `.await`.** Blocking calls go to `spawn_blocking`, CPU work goes to rayon, and guards are dropped before you wait.
5. **Bound every queue, buffer and length.** Unbounded channels and unchecked length fields are how a slow consumer or one hostile packet takes the process down.
6. **Write a function before a generic, a generic before a trait, a trait before a macro.** Stop at the first one that works. Each step up costs readers and compile time.
7. **Measure before you optimise.** Profile a release build, fix the top entry, measure again. The usual culprit is allocation in a hot loop.
8. **Keep `unsafe` small, and write down why it is sound.** A `// SAFETY:` comment on every block, a safe API around it, and Miri in CI.
9. **Declare versions and lints once, at the workspace root.** Then enforce them: `fmt`, `clippy -D warnings`, tests and `cargo deny` on every pull request.
10. **Clone, `Arc<Mutex>` and `dyn` are fine with a reason.** They are a problem only as a reflex. If you cannot say why one is there, restructure.

## How to work

1. **Find out what the project is.** Run `python3 scripts/rust.py detect <project dir>`. It reads
   every `Cargo.toml` and prints which reference files match, plus any dependency on the avoid list.
2. **Read the references it names, and the ones the task names.** Use the table below. One or two
   files is normal. Do not read all twenty.
3. **Write the code.** Follow the "Prefer" samples in the references. They parse, but they are
   fragments and were not type-checked, so trust the compiler over the sample.
4. **Check before you say done.** Run `python3 scripts/rust.py check <project dir>`. It runs
   `fmt`, `clippy -D warnings`, the tests and an advisory scan, and it fails if any of them fail.

## Which reference to read

| The task touches | Read |
|---|---|
| Lifetimes, borrow errors, `Rc`/`Arc`, interior mutability | `references/ownership.md` |
| Public APIs, newtypes, traits, generics, builders | `references/types.md` |
| `Result`, error enums, `?`, panics, context | `references/errors.md` |
| Iterators, pattern matching, `macro_rules!`, proc macros | `references/idioms.md` |
| `unsafe`, raw pointers, C, C++, Python or Node bindings | `references/unsafe.md` |
| Tokio, tasks, cancellation, channels, locks, threads | `references/async.md` |
| Streams, backpressure, Kafka or NATS, pipelines | `references/streams.md` |
| Data structures, allocation, SIMD, profiling, benchmarks | `references/performance.md` |
| HTTP or gRPC services, middleware, auth, OpenAPI | `references/web.md` |
| SQL, ORMs, serde, caches, DataFrames, file formats | `references/data.md` |
| Sockets, protocols, parsers, TLS, cryptography | `references/network.md` |
| Command line tools, terminal UIs, desktop apps | `references/cli.md` |
| Browser wasm, WASI, the component model | `references/wasm.md` |
| Rendering, wgpu, Bevy, game loops, physics | `references/graphics.md` |
| Microcontrollers, `no_std`, Embassy, HALs | `references/embedded.md` |
| Linear algebra, numerics, inference, training | `references/ml.md` |
| Unit, property, snapshot and fuzz tests, CI | `references/testing.md` |
| Workspaces, features, dependencies, releases | `references/cargo.md` |
| Logs, traces, metrics, shutdown, containers | `references/production.md` |
| Editions and features stabilised recently | `references/language.md` |

Three more: `references/decisions.md` has the decision trees (which pointer, which error type,
async or threads or rayon). `references/stacks.md` has a starter stack for ten kinds of project.
`references/review.md` is the review checklist.

## Choosing a crate

Never add a dependency from memory. Crates die quietly, and yours is a guess from training data.

1. `python3 scripts/rust.py recommend "<job>"` prints the pick, the alternatives and what to avoid.
   Example jobs: `"http client"`, `"embedded logging"`, `"property testing"`.
2. `python3 scripts/rust.py crate <name>` confirms it today: latest version, release date,
   downloads, MSRV and open advisories. It sends the crate name to crates.io and osv.dev, so do
   not run it on the name of a private crate.
3. If the two disagree, the live facts win. A "use" verdict on a crate with no release in two
   years is stale. Say so and pick the alternative.

Prefer the standard library, then a crate already in `Cargo.lock`, then a new one.

## Starting a project

`python3 scripts/rust.py new <stack> <name>` creates the project, adds the stack's crates at
their latest versions, appends the lint block and writes `clippy.toml`. Stacks: `api`, `cli`,
`tui`, `game`, `data`, `lib`. Desktop, web front end, embedded and FFI projects start from their
own upstream templates: read `references/stacks.md` for the picks.

For an existing project, offer to paste `assets/lints.toml` into its `Cargo.toml`. It turns about
thirty of these rules into compiler warnings. Expect a first wave of warnings on old code, so
ask before you add it and fix what it finds in a separate change.

## Reviewing Rust

1. Run `detect` and `check` and report what they print.
2. Read `references/review.md` and the references that match the code under review.
3. Report each finding with the file and line, the rule it breaks, why it matters here and the
   fix. Put real bugs first: blocking in async, locks held across `.await`, unbounded queues,
   unsound `unsafe`, swallowed errors. Style comes last, and only if the user wants it.

## What this skill does not know

- The crate verdicts are a snapshot from December 2026. `crate` exists to correct them.
- The samples show the shape of a solution. Their imports and exact signatures may have moved.
- When a reference and the compiler disagree, the compiler is right. Say which rule was stale.
