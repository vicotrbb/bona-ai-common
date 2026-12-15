# Review checklist

Report each miss with the item it breaks and the file and line.

## Design

- [ ] Every value has one clear owner, and structs own their data.
- [ ] Parameters take `&str`, `&[T]` and `&T`, not references to owned containers.
- [ ] IDs, units and validated values are newtypes. No `bool` or stringly typed parameters.
- [ ] States are enums. No combination of fields can represent nonsense.
- [ ] Each `clone()`, `Arc`, `Mutex` and `dyn` has a reason you can state.

## Errors

- [ ] No `unwrap()` on anything the outside world controls. Each `expect()` states its invariant.
- [ ] Library errors are typed enums. Application errors carry context at each layer.
- [ ] Every error is logged or reported exactly once.
- [ ] No `Result` is discarded without a comment.

## Async and concurrency

- [ ] No blocking call or long computation runs on an async worker.
- [ ] No lock guard is held across an `.await`.
- [ ] Every channel and concurrent stream has a bound.
- [ ] Every spawned task has a handle, and shutdown waits for it with a deadline.
- [ ] Every outbound call has a timeout.
- [ ] Each `select!` branch is cancel-safe.

## Safety and security

- [ ] Each `unsafe` block is minimal and has a `// SAFETY:` comment.
- [ ] Lengths and sizes from untrusted input are checked against a maximum.
- [ ] SQL uses bound parameters only.
- [ ] Secrets are wrapped, never logged, and compared in constant time.
- [ ] TLS verification is on everywhere.

## Tests and tooling

- [ ] New logic has a test that fails without it.
- [ ] Parsers and codecs have a round-trip property test or a fuzz target.
- [ ] `cargo fmt --check` and `cargo clippy -- -D warnings` pass.
- [ ] `cargo deny check` passes and `Cargo.lock` is committed.
- [ ] New dependencies were checked for maintenance and size.
- [ ] Public API changes were run through `cargo-semver-checks`.

## Production

- [ ] Functions on the request path are instrumented, with secrets skipped.
- [ ] Metric labels come from a small fixed set.
- [ ] Configuration is validated at startup.
- [ ] The service handles SIGTERM and drains.
