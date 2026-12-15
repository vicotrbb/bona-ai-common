# The language in late 2026

Use stable Rust and the 2024 edition. Most of what older tutorials worked around with crates and macros is now in the language.

## Principles

- **Stay on stable.** Nightly features change or disappear. Production code that needs nightly has a permanent maintenance cost.
- **Use the newest edition for new crates.** Editions are opt-in per crate and mix freely, so one crate can move without the others. `cargo fix --edition` does most of the migration.
- **Prefer std to a crate when std has it.** Fewer dependencies, no version skew, and it will be maintained as long as Rust is.

## Rules

### 1. Set `edition = "2024"` in new crates.

It makes `unsafe` requirements explicit in `extern` blocks and attributes, tightens the lifetime of temporaries in `if let`, makes `std::env::set_var` unsafe (it was never thread-safe), and enables let chains.

### 2. Write `async fn` in traits directly, and use async closures.

Async functions in traits have been stable since 1.75, and async closures (`async || {}` with the `AsyncFn` traits) since 1.85. Keep `async-trait` only for `dyn Trait`.

Avoid:

```rust
#[async_trait]
trait Store {
    async fn get(&self, key: &str) -> Option<Bytes>;
}
```

Prefer:

```rust
trait Store {
    fn get(&self, key: &str) -> impl Future<Output = Option<Bytes>> + Send;
}
// in a private trait, plain `async fn get(...)` is fine
```

### 3. Replace `lazy_static!` and `once_cell` with `LazyLock` and `OnceLock`.

Both are in std (1.80 and 1.70), with the same behaviour and no dependency.

### 4. Use `#[expect]` instead of `#[allow]`.

Stable since 1.81. It suppresses a lint and warns you when the lint no longer fires, so suppressions do not outlive their reason.

Prefer:

```rust
#[expect(clippy::too_many_arguments, reason = "mirrors the C API one to one")]
fn configure(a: u8, b: u8, c: u8, d: u8, e: u8, f: u8, g: u8, h: u8) {}
```

### 5. Use `let ... else` and let chains for control flow.

`let else` (1.65) handles the failure case and keeps going. Let chains (1.88, 2024 edition) combine patterns and conditions in one `if`.

### 6. Return `impl Trait` freely, including from trait methods.

Return-position `impl Trait` in traits is stable, so an iterator-returning trait method needs no `Box<dyn Iterator>`.

### 7. Use `&raw const` and `&raw mut` for pointers to places you must not reference.

They create a raw pointer without an intermediate reference, which matters for packed fields and statics. They replace the `addr_of!` macros.

### 8. Keep `rust-analyzer`, `clippy` and `rustfmt` on, and pin the toolchain.

A `rust-toolchain.toml` in the repository gives every developer and CI job the same compiler and components.

Prefer:

```ini
# rust-toolchain.toml
[toolchain]
channel = "stable"
components = ["clippy", "rustfmt", "rust-analyzer"]
```

## Anti-patterns

- **Following a 2019 tutorial line by line.** `failure`, `error-chain`, `lazy_static`, `structopt` and `async-std` are all retired or replaced. Fix: Check the crate's status and this chapter first.
- **Depending on nightly for convenience.** Your build breaks on someone else's schedule. Fix: Stable, and a crate or a few more lines.
- **Waiting for a feature that is still unstable.** Generators, specialisation, async drop and `std::simd` have been close for years. Fix: Design with what is stable today.
- **`async-trait` on every trait.** An allocation per call that most traits no longer need. Fix: Native async in traits.

## Decisions

- **What is still unstable that I might expect?** Async iterators and `gen` blocks, async drop, specialisation, `std::simd`, return type notation and most of const generic expressions. Use `futures::Stream`, explicit cleanup and the `wide` crate in their place.
- **How do I learn Rust properly?** The Rust Book, then Rustlings for practice, then build something real. Read Rust for Rustaceans and Effective Rust once you have shipped something.
- **Which style guides are authoritative?** The Rust API Guidelines for library design, Rust Design Patterns for idioms, the Rust Performance Book for speed, the Rustonomicon for unsafe, and Microsoft's Pragmatic Rust Guidelines for large codebases.
- **Where do I find a good crate for X?** blessed.rs for a curated list, lib.rs for search with maintenance signals, and the crate's own repository for the truth.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `rustup` | use | Installs and switches toolchains. |  |
| `rust-analyzer` | use | The language server for editors. |  |
| `ureq` | alternative | Small blocking HTTP client for programs with no async runtime. |  |
| `bpaf` | niche | Argument parser that compiles faster than clap. |  |
| `structopt` | AVOID | Old derive for arguments. | Merged into clap's derive API. |
