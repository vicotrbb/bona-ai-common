# Error handling

Libraries return typed errors that callers can match on. Applications add context and report once at the top. Panics are for bugs.

## Principles

- **An error type is part of your public API.** Callers write code against its variants, so design it as carefully as your functions.
- **A panic means the program is wrong.** Bad input, a missing file and a dropped connection are expected. They return `Result`.
- **Never lose the cause.** Wrap the underlying error as a source. Formatting it into a string throws away its type and its backtrace.
- **Report an error once.** Log it where it is handled. Logging at every level turns one failure into five log lines.

## Rules

### 1. In a library, return an enum that derives `thiserror::Error`.

Callers can match on the variant they care about, and the error is `Send + Sync + 'static`, so it crosses threads and fits inside `anyhow`. Mark it `#[non_exhaustive]` so you can add variants.

Prefer:

```rust
#[derive(Debug, thiserror::Error)]
#[non_exhaustive]
pub enum StoreError {
    #[error("key {0:?} not found")]
    NotFound(String),
    #[error("reading the store file")]
    Io(#[from] std::io::Error),
}
```

### 2. In an application, return `anyhow::Result` and add `.context()` at each step.

Application code mostly reports errors. One line of context per layer makes the final message read as the story of what the program was doing.

Avoid:

```rust
let text = std::fs::read_to_string(path)?;
// Error: No such file or directory (os error 2)
```

Prefer:

```rust
use anyhow::{Context, Result};

let text = std::fs::read_to_string(path)
    .with_context(|| format!("reading config {}", path.display()))?;
// Error: reading config /etc/app.toml
// Caused by: No such file or directory (os error 2)
```

### 3. Never use `String`, `()` or `Box<dyn Error>` as the error type of a public function.

A caller cannot match on a string, and `()` says nothing at all. A typed error costs ten lines with `thiserror`.

### 4. Use `?` to propagate. Keep `unwrap()` for tests, and write `expect()` with the reason it cannot fail.

`unwrap` on anything the outside world controls is a crash waiting for the right input. An `expect` message states the invariant, so the next reader can check it.

Avoid:

```rust
let port: u16 = std::env::var("PORT").unwrap().parse().unwrap();
```

Prefer:

```rust
let port: u16 = std::env::var("PORT")
    .context("PORT is not set")?
    .parse()
    .context("PORT is not a number")?;

let re = Regex::new(r"^\d+$").expect("pattern is a valid literal");
```

### 5. Write error messages in lowercase, without a full stop, and without repeating the cause.

Errors get wrapped, so your message lands in the middle of a chain. Describe what this layer was doing and let the source describe itself.

Avoid:

```rust
#[error("Failed to read file: {0}.")]   // cause printed twice in a chain
Io(#[from] std::io::Error),
```

Prefer:

```rust
#[error("reading the store file")]
Io(#[from] std::io::Error),
```

### 6. Convert errors to a response in one place.

In a web service that place is an `IntoResponse` impl for your error type. It picks the status code, logs the full chain once and shows the client a safe message. Handlers just use `?`.

### 7. Do not return `Result` from `main` if a user will read the output.

`fn main() -> Result<(), E>` prints the `Debug` form, which for most enums is unreadable. Use `anyhow::Result` there, which prints the chain, or print it yourself and call `std::process::exit`.

### 8. Do not throw away a `Result` with `let _ =` or `.ok()` unless a comment says why.

Silent failure is the hardest kind to debug. If ignoring it is right, one line of comment proves you thought about it. `inspect_err` lets you log and still pass the error on.

## Anti-patterns

- **`anyhow::Error` in a library's public API.** Callers cannot tell a timeout from a parse failure without downcasting. Fix: A typed enum. Keep `anyhow` for binaries.
- **Log and return.** Every layer logs the same failure. Logs fill with duplicates. Fix: Propagate with context. Log once where the error is handled.
- **`.map_err(|e| e.to_string())`.** Drops the type, the source chain and the backtrace. Fix: A `#[from]` or `#[source]` field.
- **Panics as control flow.** `catch_unwind` does nothing under `panic = "abort"`, and a panic can leave shared state half-updated. Fix: `Result` for anything expected.
- **One giant error enum for the whole crate.** Every function appears able to fail in forty ways, and none of them is accurate. Fix: An error type per module or per operation, when the failure sets differ.

## Decisions

- **`thiserror` or `anyhow`?** Both. `thiserror` where code reacts to errors, `anyhow` where a person reads them. A typical service uses typed errors in the domain and `anyhow` in `main` and glue.
- **`anyhow` or `eyre`?** `anyhow`. Pick `eyre` with `color-eyre` only if you want custom or coloured reports in a CLI.
- **`thiserror` or `snafu`?** `thiserror`. `snafu` suits large codebases that want a typed context struct at every call site.
- **When is `unwrap()` fine?** In tests, in examples, and on a value your own code just made valid. Everywhere else use `?` or `expect` with a reason.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `thiserror` | use | Derives `Error`, `Display` and `From` for typed errors. |  |
| `anyhow` | use | One error type for applications, with context and backtraces. |  |
| `snafu` | alternative | Typed context selectors on every error. |  |
| `eyre` | alternative | An `anyhow` fork with pluggable report formats. |  |
| `color-eyre` | niche | Coloured, sectioned error reports for CLIs. |  |
| `miette` | niche | Diagnostics that point at spans of source text, for parsers and compilers. | No release since April 2025. Check activity first. |
| `error-stack` | niche | Errors with attachments and a report stack. |  |
| `ariadne` | niche | Pretty diagnostics against source text. |  |
| `failure` | AVOID | Old error crate. | Its job moved into std. Same for `error-chain`. |
