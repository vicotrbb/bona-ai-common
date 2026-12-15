# Testing and code quality

Match the test to the way the code fails: examples for logic, properties for invariants, fuzzing for parsers, real dependencies for SQL. Then let CI enforce all of it.

## Principles

- **Test behaviour through the public API.** Tests tied to private details break on every refactor and catch nothing new.
- **Use the real thing when its behaviour is the point.** A mocked database does not reject your invalid SQL.
- **Coverage tells you what ran, not what was checked.** A line can be covered by a test with no assertion. Mutation testing finds those.
- **CI is the standard.** A rule that is not enforced by a machine is a suggestion.

## Rules

### 1. Put unit tests in a `#[cfg(test)]` module next to the code and integration tests in `tests/`.

Unit tests can reach private functions. Each file in `tests/` is compiled as a separate crate that sees only your public API, which is exactly what an integration test should see. Shared helpers go in `tests/common/mod.rs`.

Prefer:

```rust
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_empty_name() {
        assert_eq!(Name::parse(""), Err(NameError::Empty));
    }
}
```

### 2. Keep `main.rs` thin and put the logic in `lib.rs`.

Integration tests can only import a library. A crate that is only a binary cannot be tested from `tests/` at all.

### 3. Run tests with `cargo nextest`, and doctests with `cargo test --doc`.

nextest runs each test in its own process, in parallel, with clearer output and retries for flaky tests. It does not run doctests, so CI needs both commands.

### 4. Use `rstest` for tables of cases.

Each case becomes its own named test, so a failure tells you which row broke.

Prefer:

```rust
#[rstest]
#[case("1h", 3600)]
#[case("90s", 90)]
#[case("2m", 120)]
fn parses_durations(#[case] input: &str, #[case] seconds: u64) {
    assert_eq!(parse_duration(input).unwrap().as_secs(), seconds);
}
```

### 5. Use `proptest` for invariants, and commit its regression files.

Round trips, idempotence, ordering and "never panics" are properties. The tool shrinks a failure to a minimal input and records it, so the bug stays covered after the fix.

Prefer:

```rust
proptest! {
    #[test]
    fn roundtrip(msg in any::<Message>()) {
        prop_assert_eq!(decode(&encode(&msg))?, msg);
    }
}
```

### 6. Use `insta` snapshots for large output, and review every change.

A snapshot shows the whole output in code review. Run `cargo insta review` to accept changes one at a time. In CI, insta refuses to write new snapshots, so a missing one fails the build.

### 7. Mock at a trait you own. Use a real instance for databases and queues.

`mockall` is right for a clock or a payment client behind your own trait. For SQL, `testcontainers` starts a real Postgres per test run and catches what a mock never will. For outbound HTTP, `wiremock` checks the real requests.

### 8. Fuzz every parser that takes untrusted bytes.

A fuzzer finds the panic on input nobody would write by hand. `cargo fuzz` needs nightly and a Unix-like system. Commit the corpus so CI replays it.

Prefer:

```rust
#![no_main]
libfuzzer_sys::fuzz_target!(|data: &[u8]| {
    let _ = my_crate::parse(data); // must never panic
});
```

### 9. Never `sleep` in a test to wait for another thread.

Sleeps make tests slow and still flaky. Wait on a channel, a `Barrier` or a join handle. For lock-free code, `loom` runs every possible interleaving.

### 10. Enforce formatting and lints in CI.

Without a gate, style is argued in every review. With one, it is never discussed again.

Prefer:

```bash
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features -- -D warnings
cargo nextest run --workspace --all-features
cargo test --doc --workspace
cargo deny check
```

### 11. Turn on a deliberate set of clippy lints, not everything.

`pedantic` at warn finds real problems. The `restriction` group contradicts itself by design, so pick single lints from it, such as `unwrap_used` and `dbg_macro`.

## Anti-patterns

- **Testing private internals.** Every refactor breaks tests that protect nothing. Fix: Test the behaviour callers see.
- **Accepting snapshot changes without reading.** The test now asserts the bug. Fix: `cargo insta review`, one diff at a time.
- **A coverage percentage as the goal.** People write tests that run code and assert nothing. Fix: Read coverage next to `cargo-mutants` results.
- **Mocking the database.** The tests pass and the query is wrong. Fix: `testcontainers`, or `sqlx::test`.
- **`#[ignore]` left to rot.** Ignored tests are deleted tests that still cost reading time. Fix: Fix, delete, or run them in a scheduled job.
- **Tests that depend on order or shared state.** They pass alone and fail together, or the reverse. Fix: Give each test its own data. nextest's process isolation helps.

## Decisions

- **`proptest` or `quickcheck`?** `proptest`: per-value strategies and better shrinking. `quickcheck` is maintained again but less flexible.
- **`mockall` or hand-written fakes?** A hand-written fake for simple traits: it is plain code and reads easily. `mockall` when you need to assert on calls.
- **How do I check unsafe code?** Run the tests under Miri. For hard guarantees on small functions, Kani proves properties by bounded model checking.
- **Which coverage tool?** `cargo-llvm-cov`. It uses the compiler's own instrumentation and works with nextest.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `cargo-nextest` | use | Faster test runner with process isolation and retries. |  |
| `rstest` | use | Parameterised tests and fixtures. |  |
| `proptest` | use | Property-based testing with shrinking. |  |
| `insta` | use | Snapshot testing, with `cargo-insta` to review. |  |
| `mockall` | use | Generated mocks for traits. |  |
| `wiremock` | use | Mock HTTP server for testing clients. | No release since August 2025. |
| `testcontainers` | use | Real databases and brokers in Docker for tests. |  |
| `cargo-llvm-cov` | use | Code coverage. |  |
| `cargo-mutants` | use | Mutation testing: finds code no test would notice changing. |  |
| `cargo-fuzz` | use | Coverage-guided fuzzing with libFuzzer. |  |
| `arbitrary` | use | Turns fuzzer bytes into structured values. |  |
| `loom` | use | Explores thread interleavings for concurrent code. |  |
| `clippy` | use | The linter. A rustup component. |  |
| `rustfmt` | use | The formatter. A rustup component. |  |
| `kani-verifier` | alternative | Model checker that proves properties of Rust code. |  |
| `quickcheck` | niche | Simpler property testing. |  |
