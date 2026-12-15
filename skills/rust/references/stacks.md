# Starter stacks

## HTTP API

| Job | Pick | Why |
|---|---|---|
| Runtime | `tokio` | Everything else assumes it. |
| Framework | `axum + tower-http` | Typed extractors, and middleware shared with the whole tower ecosystem. |
| Database | `sqlx` | Real SQL, checked against your schema at build time. |
| Serialisation | `serde + serde_json` | The standard every crate integrates with. |
| Errors | `thiserror + anyhow` | Typed in the domain, contextual at the top. |
| Outbound HTTP | `reqwest` | One shared client with a timeout. |
| Telemetry | `tracing + metrics` | Spans with fields, and bounded-label metrics. |
| API docs | `utoipa` | OpenAPI generated from the handlers. |
| Tests | `nextest + testcontainers` | Fast runs against a real Postgres. |

## CLI tool

| Job | Pick | Why |
|---|---|---|
| Arguments | `clap (derive)` | Help, validation and completions from one struct. |
| Errors | `anyhow` | Readable chains printed once in `main`. |
| Output | `anstream + indicatif` | Colour and progress that turn off in pipes. |
| Config | `serde + toml` | One typed struct. Flags beat environment beats file. |
| HTTP | `ureq or reqwest` | `ureq` if you have no other reason for an async runtime. |
| Tests | `assert_cmd + insta` | Run the real binary and snapshot what it prints. |
| Release | `cargo-dist` | Binaries and installers for every platform from CI. |

## Terminal UI

| Job | Pick | Why |
|---|---|---|
| Rendering | `ratatui` | The maintained TUI library, with a large widget set. |
| Terminal | `crossterm` | Works on Linux, macOS and Windows. |
| Background work | `tokio or threads + channels` | Keeps the draw loop responsive. |
| Errors | `color-eyre` | Readable reports after the terminal is restored. |

## Desktop app

| Job | Pick | Why |
|---|---|---|
| Web UI skills | `tauri` | Small binaries, system web view, Rust back end. |
| Pure Rust, tools | `egui + eframe` | A working UI in an afternoon. |
| Polished or embedded | `slint` | Declarative UI with a designer. Check the licence. |
| Cross-platform incl. web | `dioxus` | One React-style codebase. |
| Logic | `a UI-free crate` | The same code serves the GUI, the CLI and the tests. |

## Game or 3D

| Job | Pick | Why |
|---|---|---|
| Engine | `bevy` | ECS, renderer, assets, input and audio together. |
| Custom renderer | `wgpu + winit` | One GPU API over Vulkan, Metal, DX12 and WebGPU. |
| Math | `glam` | What the graphics ecosystem uses. |
| Physics | `avian or rapier` | Avian inside Bevy, Rapier elsewhere. |
| Tool UI | `egui` | Debug panels and editors. |
| Audio | `rodio or kira` | Simple playback, or game audio with mixing. |

## Web front end

| Job | Pick | Why |
|---|---|---|
| Framework | `leptos` | Fine-grained reactivity with server rendering. |
| Build | `trunk or cargo-leptos` | Runs the wasm tooling and bundles assets. |
| JS interop | `wasm-bindgen + web-sys` | Typed browser APIs. |
| Data across the boundary | `serde-wasm-bindgen` | No JSON round trip. |
| Size | `wasm-opt + twiggy` | Shrink, then see what is left. |

## Data pipeline

| Job | Pick | Why |
|---|---|---|
| DataFrames | `polars` | Lazy, parallel queries. |
| SQL engine | `datafusion` | Embeddable query engine on Arrow. |
| Files | `arrow + parquet` | Columnar in memory and on disk. |
| Object storage | `object_store` | S3, GCS and Azure behind one API. |
| Messaging | `rdkafka / async-nats` | The established broker clients. |
| CPU parallelism | `rayon` | `par_iter` across all cores. |

## Embedded

| Job | Pick | Why |
|---|---|---|
| Scheduling | `embassy` | Async tasks, timers and drivers without an RTOS. |
| Hardware traits | `embedded-hal 1.0` | Drivers that run on any chip. |
| Collections | `heapless` | Fixed capacity, no heap. |
| Logging | `defmt + defmt-rtt` | Tiny log frames, formatted on the host. |
| Flash and debug | `probe-rs` | `cargo run` flashes and streams logs. |
| Panics | `panic-probe` | Reports through the debug probe. |

## Library crate

| Job | Pick | Why |
|---|---|---|
| Errors | `thiserror` | A typed, non-exhaustive enum. |
| API checks | `cargo-semver-checks` | Catches breaking changes before publishing. |
| Features | `cargo-hack` | Tests every feature on its own. |
| Docs | `rustdoc + doctests` | Examples that are compiled and run. |
| Release | `release-plz` | Changelog and publishing from CI. |
| Dependencies | `as few as possible` | Each one is passed on to every user. |

## FFI and bindings

| Job | Pick | Why |
|---|---|---|
| Call C | `bindgen` | Declarations generated from the header. |
| Be called from C | `cbindgen` | A header generated from your Rust. |
| C++ | `cxx` | A checked bridge in both directions. |
| Python | `pyo3 + maturin` | Native modules published as wheels. |
| Node.js | `napi-rs` | Addons with TypeScript types. |
| Swift and Kotlin | `uniffi` | One interface definition, many languages. |
