# CLI, terminal and desktop apps

A command-line tool lives in pipes: data goes to stdout, messages go to stderr, and the exit code is part of the API. Put the real logic in a library so any front end can call it.

## Principles

- **stdout is for data, stderr is for people.** Progress bars, warnings and prompts go to stderr so scripts can consume the output.
- **Parse arguments once, into a typed struct.** After `main`, no code should look at strings from the command line or the environment.
- **Logic lives in a crate with no UI imports.** The CLI, the TUI and the GUI are shells around the same library, and that library is what you test.
- **Undo what you do to the terminal.** Raw mode and the alternate screen must be restored on every exit path, including a panic.

## Rules

### 1. Parse arguments with clap's derive API.

You get `--help`, `--version`, validation, suggestions for typos and exit code 2 for bad usage. Doc comments become the help text.

Prefer:

```rust
/// Sync a folder to a bucket
#[derive(clap::Parser)]
#[command(version)]
struct Cli {
    /// Folder to upload
    source: PathBuf,
    /// Show what would change without uploading
    #[arg(long)]
    dry_run: bool,
    #[arg(long, env = "SYNC_BUCKET")]
    bucket: String,
}
```

### 2. Keep `main` thin: call `run()`, print the error once, return an exit code.

One place decides what the user sees and what scripts get. `{:#}` on an `anyhow::Error` prints the whole chain on one line.

Prefer:

```rust
fn main() -> ExitCode {
    match run(Cli::parse()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("error: {e:#}");
            ExitCode::FAILURE
        }
    }
}
```

### 3. Check `is_terminal()` before printing colours, progress or prompts.

`std::io::IsTerminal` tells you whether a person is watching. `anstream` and `owo-colors` do this for colour and also honour `NO_COLOR`. `indicatif` hides its bars when stderr is not a terminal.

Avoid:

```rust
println!("\x1b[32mdone\x1b[0m"); // escape codes land in files and pipes
```

Prefer:

```rust
use std::io::IsTerminal;

if std::io::stderr().is_terminal() {
    eprintln!("{}", "done".green());
}
```

### 4. Layer configuration: flags beat environment, environment beats file, file beats defaults.

Users need to know which source wins, and they expect that order. Load everything into one typed struct with serde. clap covers flags and environment. `figment` or `config` merge in the file.

### 5. Handle a closed pipe without panicking.

`mytool | head -1` closes stdout early and `println!` panics on the next write. Write with `writeln!` to a locked stdout and exit quietly on `BrokenPipe`.

### 6. In a TUI, use `ratatui::init()` and `restore()`, and never block the draw loop.

`init()` enters raw mode and installs a panic hook that puts the terminal back. Slow work goes to a thread or task that reports over a channel, so keys and redraws stay responsive.

Prefer:

```rust
let mut terminal = ratatui::init();
let result = App::new().run(&mut terminal);
ratatui::restore();
result
```

### 7. Give Tauri windows the smallest set of capabilities, and validate every command in Rust.

The web view runs JavaScript, possibly from dependencies you did not read. Treat each command it can call as a public API under attack.

### 8. Test a CLI by running the binary.

`assert_cmd` runs the real program and checks output and exit code. `insta` or `trycmd` snapshot the text so a changed message shows up as a diff.

Prefer:

```rust
Command::cargo_bin("mytool")?
    .args(["list", "--json"])
    .assert()
    .success()
    .stdout(predicate::str::contains("\"items\""));
```

### 9. Ship with cargo-dist.

`dist init` writes a CI workflow that builds every target and publishes archives, checksums and installers to a GitHub release. Hand-written release scripts rot.

## Anti-patterns

- **Status messages on stdout.** They corrupt the data a script is reading. Fix: stderr.
- **Hand-parsing `std::env::args()`.** No help, no validation, wrong exit codes. Fix: clap.
- **`std::env::var` calls scattered through the code.** Nobody can list the settings, and precedence is an accident. Fix: One config struct loaded at startup.
- **Business logic in button callbacks.** It cannot be tested without a window or reused by the CLI. Fix: A UI-free crate.
- **An unpinned pre-1.0 GUI toolkit.** A minor release rewrites your widget tree. Fix: Pin the exact version and upgrade on purpose.

## Decisions

- **Which GUI toolkit?** Tauri if your team builds web UIs, or you need mobile. egui for internal tools and debug panels. Slint for polished product UI or embedded screens: check its licence first. iced for an all-Rust app in the Elm style. Dioxus for one React-like codebase across web, desktop and mobile.
- **clap or something lighter?** clap, unless the tool has three flags and startup size matters. Then `lexopt` or `pico-args`.
- **`figment` or `config`?** Check their latest releases first: `figment` has had none since May 2024. For one file plus the environment, serde with `toml` and clap's `env` is enough.
- **Is Tauri ready for mobile?** Usable, with gaps. Check that each plugin you need supports iOS and Android before you commit.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `clap` | use | Argument parsing. | `clap_complete` and `clap_mangen` generate completions and man pages. |
| `ratatui` | use | Terminal user interfaces. |  |
| `crossterm` | use | Cross-platform terminal control, the default ratatui backend. |  |
| `indicatif` | use | Progress bars and spinners on stderr. |  |
| `anstream` | use | Output streams that strip colour when not on a terminal. |  |
| `directories` | use | The right config, cache and data folders on each platform. |  |
| `assert_cmd` | use | Runs your binary in tests. |  |
| `cargo-dist` | use | Release builds, installers and CI workflow. | The installed binary is named `dist`. |
| `tauri` | use | Desktop and mobile apps with a web front end and a Rust back end. |  |
| `egui` | use | Immediate-mode GUI for tools. `eframe` is its app wrapper. |  |
| `owo-colors` | alternative | Colour methods on any value. | Enable `supports-colors` for terminal detection. |
| `dialoguer` | alternative | Prompts, confirmations and selections. `inquire` is similar. |  |
| `figment` | alternative | Layered configuration. | No release since May 2024. |
| `config` | alternative | Layered configuration from files and environment. |  |
| `slint` | alternative | Declarative GUI for desktop and embedded. | GPL, a royalty-free licence with conditions, or commercial. |
| `iced` | alternative | Elm-style native GUI. | Describes itself as experimental. |
| `dioxus` | alternative | React-style UI for web, desktop and mobile. |  |
| `gpui` | niche | The GPU-accelerated toolkit behind the Zed editor. |  |
| `xilem` | niche | Experimental reactive GUI from the Linebender project. |  |
