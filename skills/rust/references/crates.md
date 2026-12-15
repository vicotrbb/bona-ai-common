# Crate index

Prefer `scripts/rust.py recommend "<job>"` over reading this file. Verdicts date from December 2026.

| Crate | Verdict | Chapter | For | Note |
|---|---|---|---|---|
| `slotmap` | use | ownership | Generational arena for graphs, trees and entity stores. |  |
| `parking_lot` | alternative | ownership | Smaller, faster `Mutex` and `RwLock` without poisoning. |  |
| `arc-swap` | alternative | ownership | Lock-free reads of a value that is replaced now and then, such as config. |  |
| `dashmap` | alternative | ownership | Concurrent hash map. | Easy to deadlock if you hold a reference while calling back into the map. |
| `smallvec` | niche | ownership | A `Vec` that keeps a few items inline. Measure before adopting. |  |
| `dhat` | niche | ownership | Heap profiler that shows which clones and allocations are hot. |  |
| `once_cell` | niche | ownership | Lazy cells from before std had them. | Still maintained. Prefer std in new code. |
| `lazy_static` | AVOID | ownership | Old lazy statics. | Replaced by `std::sync::LazyLock`. |
| `generational-arena` | AVOID | ownership | Older arena crate. | No release since 2023. Use `slotmap`. |
| `bon` | use | types | Compile-time-checked builders and named arguments. |  |
| `typed-builder` | alternative | types | Compile-time-checked builders for structs. |  |
| `derive_builder` | niche | types | Run-time-checked builders. | No release since 2024. |
| `bitflags` | use | types | Sets of on/off options that combine. |  |
| `derive_more` | alternative | types | Derives `Display`, `From`, `Add` and friends for newtypes. |  |
| `strum` | alternative | types | Derives string conversion and iteration for enums. |  |
| `cargo-semver-checks` | use | types | Finds semver-breaking API changes in CI. |  |
| `thiserror` | use | errors | Derives `Error`, `Display` and `From` for typed errors. |  |
| `anyhow` | use | errors | One error type for applications, with context and backtraces. |  |
| `snafu` | alternative | errors | Typed context selectors on every error. |  |
| `eyre` | alternative | errors | An `anyhow` fork with pluggable report formats. |  |
| `color-eyre` | niche | errors | Coloured, sectioned error reports for CLIs. |  |
| `miette` | niche | errors | Diagnostics that point at spans of source text, for parsers and compilers. | No release since April 2025. Check activity first. |
| `error-stack` | niche | errors | Errors with attachments and a report stack. |  |
| `ariadne` | niche | errors | Pretty diagnostics against source text. |  |
| `failure` | AVOID | errors | Old error crate. | Its job moved into std. Same for `error-chain`. |
| `syn` | use | idioms | Parses Rust code inside proc macros. | Major versions change the syntax tree. Pin one. |
| `quote` | use | idioms | Generates Rust code inside proc macros. |  |
| `darling` | use | idioms | Reads `#[attribute(options)]` into a typed struct with good errors. |  |
| `trybuild` | use | idioms | Tests that code fails to compile with the message you expect. |  |
| `cargo-expand` | use | idioms | Shows what a macro expands to. | Needs a nightly toolchain installed. |
| `itertools` | use | idioms | The iterator methods std is missing: `chunks`, `join`, `sorted`, `dedup_by`. |  |
| `paste` | AVOID | idioms | Builds identifiers in `macro_rules!`. | Archived by its author. Prefer a proc macro if you need this. |
| `miri` | use | unsafe | Interpreter that detects undefined behaviour in Rust code. | A rustup component on nightly. Cannot check native code. |
| `bindgen` | use | unsafe | Generates Rust declarations from C headers. |  |
| `cbindgen` | use | unsafe | Generates a C header from your Rust API. |  |
| `cxx` | use | unsafe | Safe two-way interop with C++. |  |
| `pyo3` | use | unsafe | Python extension modules in Rust. |  |
| `maturin` | use | unsafe | Builds and publishes `pyo3` wheels. |  |
| `napi-rs` | use | unsafe | Node.js native addons with generated TypeScript types. |  |
| `uniffi` | use | unsafe | Kotlin, Swift, Python and Ruby bindings from one Rust interface. |  |
| `cc` | use | unsafe | Compiles C and C++ sources from `build.rs`. |  |
| `libc` | use | unsafe | C types and function declarations for the platform. |  |
| `bytemuck` | use | unsafe | Safe casts between plain-data types and bytes. |  |
| `cargo-careful` | niche | unsafe | Runs tests with extra std debug checks. Faster than Miri, catches less. |  |
| `tokio` | use | async | The async runtime: tasks, timers, IO, channels. | Has LTS release lines for slow-moving projects. |
| `tokio-util` | use | async | `CancellationToken`, `TaskTracker`, codecs. |  |
| `futures` | use | async | Stream combinators, `join_all`, `select` helpers. |  |
| `rayon` | use | async | Data parallelism for CPU work: `par_iter`. |  |
| `crossbeam-channel` | use | async | Fast channels for threaded, non-async code. |  |
| `trait-variant` | use | async | Generates the `Send` version of a trait with async methods. |  |
| `async-trait` | alternative | async | Async methods on `dyn Trait`. | Boxes each returned future. |
| `flume` | alternative | async | One channel type for both sync and async callers. | Maintenance mode: critical fixes only. |
| `smol` | alternative | async | A small runtime made of separate pieces. | Last release in 2024. |
| `loom` | niche | async | Tests every interleaving of concurrent code that uses atomics and locks. |  |
| `tokio-console` | niche | async | A live view of tasks: which are stuck, which never yield. |  |
| `async-std` | AVOID | async | Older runtime. | Discontinued. Its README recommends `smol`. |
| `tokio-stream` | use | streams | Adapters that turn tokio channels and intervals into streams. |  |
| `bytes` | use | streams | `Bytes` and `BytesMut`: cheap shared byte buffers. |  |
| `async-stream` | alternative | streams | Write a stream as a generator with `yield`. |  |
| `rdkafka` | use | streams | Kafka producer and consumer. | Wraps the C library librdkafka. |
| `async-nats` | use | streams | NATS client, including JetStream. |  |
| `lapin` | use | streams | RabbitMQ client (AMQP 0-9-1). |  |
| `arrow` | use | streams | Columnar arrays and record batches in memory. |  |
| `parquet` | use | streams | Reads and writes Parquet files. | Keep on the same version line as `arrow`. |
| `polars` | use | streams | DataFrames with lazy queries. |  |
| `datafusion` | use | streams | Embeddable SQL query engine on Arrow. |  |
| `object_store` | use | streams | One async API for S3, GCS, Azure and local files. |  |
| `criterion` | use | performance | Statistical benchmarks with regression detection. |  |
| `divan` | alternative | performance | Lightweight benchmarks with attribute macros. | No release since April 2025. |
| `samply` | use | performance | Sampling profiler for macOS, Linux and Windows, viewed in the Firefox profiler. |  |
| `cargo-flamegraph` | use | performance | Records a profile and draws a flame graph. |  |
| `hashbrown` | use | performance | The hash map inside std, with extra APIs. |  |
| `rustc-hash` | alternative | performance | Very fast hashing for integer keys. | Not safe for attacker-chosen keys. |
| `foldhash` | alternative | performance | Fast general-purpose hashing with random seeds. |  |
| `ahash` | alternative | performance | Fast hashing with some collision resistance. |  |
| `indexmap` | use | performance | A hash map that remembers insertion order. |  |
| `arrayvec` | alternative | performance | A fixed-capacity vector that never touches the heap. |  |
| `bumpalo` | niche | performance | Arena allocation: many small objects freed all at once. |  |
| `memchr` | use | performance | SIMD byte and substring search. |  |
| `petgraph` | use | performance | Graph data structures and algorithms. |  |
| `mimalloc` | alternative | performance | Drop-in global allocator. |  |
| `tikv-jemallocator` | alternative | performance | jemalloc as the global allocator, with heap profiling. |  |
| `wide` | use | performance | Portable SIMD types on stable Rust. |  |
| `cargo-pgo` | niche | performance | Profile-guided optimisation builds. |  |
| `axum` | use | web | Web framework: routing, extractors, responses, WebSocket and SSE. |  |
| `tower` | use | web | The `Service` and `Layer` traits that middleware is built from. |  |
| `tower-http` | use | web | Ready-made layers: tracing, timeout, CORS, compression, body limits. |  |
| `actix-web` | alternative | web | Mature, fast web framework with its own middleware system. |  |
| `loco-rs` | alternative | web | Rails-style framework on top of axum. |  |
| `rocket` | niche | web | Macro-heavy, friendly framework. | Development is intermittent. |
| `salvo` | niche | web | Framework with built-in OpenAPI and ACME. |  |
| `poem` | AVOID | web | Framework with OpenAPI derive. | No release since July 2025. Fine for existing code. |
| `reqwest` | use | web | HTTP client. | 0.13 uses rustls by default, and `json` is an opt-in feature. |
| `hyper` | niche | web | The HTTP implementation under axum and reqwest. Use it directly only for custom protocols. |  |
| `tonic` | use | web | gRPC server and client. |  |
| `prost` | use | web | Protocol Buffers code generation. |  |
| `async-graphql` | use | web | GraphQL server with axum integration. |  |
| `utoipa` | use | web | OpenAPI spec generated from code. |  |
| `aide` | niche | web | Another code-first OpenAPI generator for axum. |  |
| `jsonwebtoken` | use | web | JWT signing and validation. | v12 needs a crypto backend feature: `aws_lc_rs` or `rust_crypto`. |
| `tower-sessions` | use | web | Server-side sessions as a tower layer. |  |
| `oauth2` | use | web | OAuth 2 client flows. Use `openidconnect` for OIDC. |  |
| `garde` | use | web | Derive-based input validation. `validator` is the older alternative. |  |
| `tower_governor` | alternative | web | Rate limiting as a tower layer. |  |
| `sqlx` | use | data | Async SQL with queries checked against the schema at build time. | 0.9: runtime and driver are opt-in features. |
| `diesel` | use | data | Typed query builder and ORM. Async through `diesel-async`. |  |
| `sea-orm` | alternative | data | Entity-based async ORM built on sqlx. |  |
| `tokio-postgres` | alternative | data | Low-level Postgres driver with pipelining. |  |
| `rusqlite` | use | data | SQLite bindings. |  |
| `redis` | use | data | Redis and Valkey client. |  |
| `fred` | AVOID | data | Alternative Redis client. | No release since February 2025. |
| `redb` | use | data | Embedded ACID key-value store in pure Rust. |  |
| `rocksdb` | alternative | data | Bindings to RocksDB for write-heavy storage. |  |
| `fjall` | niche | data | LSM-tree key-value store in pure Rust. |  |
| `turso` | niche | data | SQLite rewritten in Rust. | Pre-1.0. |
| `sled` | AVOID | data | Embedded store. | Still beta. On-disk format will change. |
| `serde` | use | data | The serialisation framework everything plugs into. |  |
| `serde_json` | use | data | JSON. |  |
| `postcard` | use | data | Compact binary format with a stable spec. |  |
| `rkyv` | alternative | data | Zero-copy deserialisation. |  |
| `bincode` | AVOID | data | Old binary format. | Archived. Pin 2.x only to read old data. |
| `jiff` | use | data | Dates, times, zones and spans. |  |
| `chrono` | alternative | data | Long-established date and time crate with the widest integration. |  |
| `rust_decimal` | use | data | Exact decimal numbers for money. |  |
| `uuid` | use | data | UUIDs, including time-ordered v7. |  |
| `rustls` | use | network | TLS in pure Rust. |  |
| `aws-lc-rs` | use | network | Crypto provider for rustls, with post-quantum key exchange. |  |
| `ring` | alternative | network | Fallback crypto provider. | No release since March 2025. |
| `native-tls` | niche | network | TLS through the operating system's stack. |  |
| `quinn` | use | network | QUIC transport. |  |
| `h3` | niche | network | HTTP/3 on top of quinn. | Still labelled experimental. |
| `iroh` | alternative | network | Peer-to-peer connections dialled by public key, with hole punching. |  |
| `libp2p` | alternative | network | Modular peer-to-peer stack. |  |
| `hickory-resolver` | niche | network | DNS resolver in pure Rust. |  |
| `argon2` | use | network | Password hashing. |  |
| `sha2` | use | network | SHA-256 and SHA-512. `blake3` when you want speed and control both ends. |  |
| `chacha20poly1305` | use | network | Authenticated encryption. `aes-gcm` is the alternative. |  |
| `subtle` | use | network | Constant-time comparison. |  |
| `zeroize` | use | network | Wipes memory on drop. |  |
| `secrecy` | use | network | Secret wrapper types that redact themselves. |  |
| `winnow` | use | network | Parser combinators for text and binary. |  |
| `chumsky` | alternative | network | Parser combinators with error recovery. |  |
| `pest` | alternative | network | PEG parser generated from a grammar file. |  |
| `logos` | use | network | Fast lexer derived from an enum. |  |
| `nom` | niche | network | The older combinator library `winnow` forked from. | Development has slowed. |
| `zerocopy` | use | network | Checked casts between bytes and structs. |  |
| `binrw` | alternative | network | Declarative reading and writing of binary formats. |  |
| `clap` | use | cli | Argument parsing. | `clap_complete` and `clap_mangen` generate completions and man pages. |
| `ratatui` | use | cli | Terminal user interfaces. |  |
| `crossterm` | use | cli | Cross-platform terminal control, the default ratatui backend. |  |
| `indicatif` | use | cli | Progress bars and spinners on stderr. |  |
| `anstream` | use | cli | Output streams that strip colour when not on a terminal. |  |
| `owo-colors` | alternative | cli | Colour methods on any value. | Enable `supports-colors` for terminal detection. |
| `dialoguer` | alternative | cli | Prompts, confirmations and selections. `inquire` is similar. |  |
| `figment` | alternative | cli | Layered configuration. | No release since May 2024. |
| `config` | alternative | cli | Layered configuration from files and environment. |  |
| `directories` | use | cli | The right config, cache and data folders on each platform. |  |
| `assert_cmd` | use | cli | Runs your binary in tests. |  |
| `cargo-dist` | use | cli | Release builds, installers and CI workflow. | The installed binary is named `dist`. |
| `tauri` | use | cli | Desktop and mobile apps with a web front end and a Rust back end. |  |
| `egui` | use | cli | Immediate-mode GUI for tools. `eframe` is its app wrapper. |  |
| `slint` | alternative | cli | Declarative GUI for desktop and embedded. | GPL, a royalty-free licence with conditions, or commercial. |
| `iced` | alternative | cli | Elm-style native GUI. | Describes itself as experimental. |
| `dioxus` | alternative | cli | React-style UI for web, desktop and mobile. |  |
| `gpui` | niche | cli | The GPU-accelerated toolkit behind the Zed editor. |  |
| `xilem` | niche | cli | Experimental reactive GUI from the Linebender project. |  |
| `wasm-bindgen` | use | wasm | Bindings between Rust and JavaScript. |  |
| `web-sys` | use | wasm | Typed browser APIs. `js-sys` covers JavaScript built-ins. |  |
| `wasm-bindgen-futures` | use | wasm | Bridges Rust futures and JavaScript promises. |  |
| `serde-wasm-bindgen` | use | wasm | Converts Rust types to JavaScript values through serde. | No release since February 2024. |
| `gloo` | alternative | wasm | Friendlier wrappers over `web-sys`: timers, events, storage, fetch. |  |
| `trunk` | use | wasm | Bundler and dev server for client-side apps. |  |
| `wasm-pack` | alternative | wasm | Builds and packages a crate for npm. |  |
| `leptos` | use | wasm | Full-stack web framework with signals and server rendering. | Pre-1.0. Pin it. |
| `yew` | alternative | wasm | Component-based web framework. |  |
| `sycamore` | niche | wasm | Reactive web UI without a virtual DOM. |  |
| `wasmtime` | use | wasm | Runtime for embedding WebAssembly modules and components. | Releases monthly. |
| `wasmer` | niche | wasm | Alternative runtime. |  |
| `wit-bindgen` | use | wasm | Generates guest bindings from WIT interfaces. |  |
| `worker` | alternative | wasm | Cloudflare Workers in Rust (`workers-rs`). |  |
| `spin-sdk` | alternative | wasm | Serverless components on Spin. |  |
| `twiggy` | alternative | wasm | Shows what takes space in a `.wasm` file. |  |
| `wasm-opt` | use | wasm | Post-link size and speed optimiser from Binaryen. |  |
| `wee_alloc` | AVOID | wasm | Small allocator. | Unmaintained. |
| `bevy` | use | graphics | ECS game engine with rendering, assets, input and audio. | Breaking release roughly every three to four months. |
| `wgpu` | use | graphics | Portable GPU API over Vulkan, Metal, DX12 and WebGPU. | Major versions change the API. Pin it. |
| `winit` | use | graphics | Windows and input events. |  |
| `glam` | use | graphics | Fast vector, matrix and quaternion math. |  |
| `nalgebra` | alternative | graphics | General linear algebra. |  |
| `avian3d` | use | graphics | Physics built on Bevy's ECS. `avian2d` for 2D. |  |
| `rapier3d` | use | graphics | Standalone physics engine. `bevy_rapier3d` is its Bevy plugin. |  |
| `encase` | alternative | graphics | Computes WGSL-compatible layouts for uniforms. |  |
| `naga` | use | graphics | Shader translation and validation, used inside wgpu. |  |
| `gltf` | use | graphics | Loads glTF scenes and models. |  |
| `image` | use | graphics | Decodes and encodes image formats. |  |
| `rodio` | use | graphics | Audio playback and simple mixing. |  |
| `kira` | alternative | graphics | Game audio: tweens, clocks, spatial sound. |  |
| `cpal` | niche | graphics | Low-level audio device access. |  |
| `macroquad` | alternative | graphics | Simple cross-platform 2D game library. |  |
| `fyrox` | alternative | graphics | Game engine with a scene editor. |  |
| `spirv-builder` | niche | graphics | Builds shaders written in Rust with rust-gpu. |  |
| `embedded-hal` | use | embedded | The 1.0 trait layer for GPIO, SPI, I2C and delays. | `embedded-hal-async` holds the async versions. |
| `embedded-io` | use | embedded | Byte stream traits that replaced the old serial traits. |  |
| `embassy-executor` | use | embedded | Async executor for microcontrollers. |  |
| `embassy-time` | use | embedded | Timers and delays. |  |
| `embassy-sync` | use | embedded | Channels, signals and mutexes that work with interrupts. |  |
| `embassy-net` | use | embedded | TCP/IP stack. `embassy-usb` covers USB devices. |  |
| `rtic` | alternative | embedded | Real-time tasks with priorities checked at compile time. |  |
| `esp-hal` | use | embedded | HAL for Espressif chips. |  |
| `probe-rs` | use | embedded | Flashing, logging and debugging over a debug probe. |  |
| `defmt` | use | embedded | Deferred-formatting logging. `defmt-rtt` is the transport. |  |
| `panic-probe` | use | embedded | Panic handler that reports through the probe. |  |
| `heapless` | use | embedded | Fixed-capacity collections and queues. |  |
| `static_cell` | use | embedded | Statics initialised at run time, without `static mut`. |  |
| `critical-section` | use | embedded | A portable way to disable interrupts briefly. |  |
| `portable-atomic` | use | embedded | Atomics for chips without compare-and-swap. |  |
| `embedded-alloc` | alternative | embedded | A heap for `no_std` when you need one. |  |
| `embedded-graphics` | use | embedded | 2D drawing for small displays. |  |
| `svd2rust` | use | embedded | Generates register access crates from vendor SVD files. |  |
| `probe-run` | AVOID | embedded | Older runner. | Replaced by `probe-rs run`. Same for `cargo-embed`. |
| `ndarray` | use | ml | N-dimensional arrays with views and slicing. |  |
| `faer` | alternative | ml | Fast dense and sparse decompositions on large matrices. |  |
| `ort` | use | ml | ONNX Runtime bindings for serving models. | 2.0 is release candidates only. Pin exactly. |
| `tract` | alternative | ml | ONNX inference in pure Rust. |  |
| `candle` | alternative | ml | Minimal tensor library from Hugging Face, aimed at inference. |  |
| `burn` | alternative | ml | Deep learning framework with training and swappable backends. | Its LibTorch backend was deprecated in 0.22. |
| `tch` | niche | ml | Bindings to LibTorch, for existing TorchScript models. |  |
| `linfa` | niche | ml | Classical ML: clustering, regression, SVMs. |  |
| `tokenizers` | use | ml | The Hugging Face tokenizer library. |  |
| `safetensors` | use | ml | Safe, fast format for model weights. |  |
| `rand` | use | ml | Random numbers and distributions. | 0.10 renamed core traits. Check which version examples assume. |
| `statrs` | alternative | ml | Statistical distributions and functions. |  |
| `rig-core` | alternative | ml | One interface over many LLM providers, with agents and retrieval. |  |
| `async-openai` | niche | ml | Typed client for the OpenAI API. |  |
| `cubecl` | niche | ml | GPU compute kernels written in Rust. |  |
| `cargo-nextest` | use | testing | Faster test runner with process isolation and retries. |  |
| `rstest` | use | testing | Parameterised tests and fixtures. |  |
| `proptest` | use | testing | Property-based testing with shrinking. |  |
| `quickcheck` | niche | testing | Simpler property testing. |  |
| `insta` | use | testing | Snapshot testing, with `cargo-insta` to review. |  |
| `mockall` | use | testing | Generated mocks for traits. |  |
| `wiremock` | use | testing | Mock HTTP server for testing clients. | No release since August 2025. |
| `testcontainers` | use | testing | Real databases and brokers in Docker for tests. |  |
| `cargo-llvm-cov` | use | testing | Code coverage. |  |
| `cargo-mutants` | use | testing | Mutation testing: finds code no test would notice changing. |  |
| `cargo-fuzz` | use | testing | Coverage-guided fuzzing with libFuzzer. |  |
| `arbitrary` | use | testing | Turns fuzzer bytes into structured values. |  |
| `kani-verifier` | alternative | testing | Model checker that proves properties of Rust code. |  |
| `clippy` | use | testing | The linter. A rustup component. |  |
| `rustfmt` | use | testing | The formatter. A rustup component. |  |
| `cargo-deny` | use | cargo | Checks advisories, licences, bans and sources. |  |
| `cargo-audit` | alternative | cargo | Checks the lockfile against the RustSec advisory database. |  |
| `cargo-vet` | niche | cargo | Records and shares audits of dependencies. |  |
| `cargo-machete` | use | cargo | Finds unused dependencies quickly. |  |
| `cargo-udeps` | alternative | cargo | Finds unused dependencies precisely. | Needs nightly. |
| `cargo-hack` | use | cargo | Checks each feature and feature combination. |  |
| `cargo-chef` | use | cargo | Caches dependency builds in Docker layers. |  |
| `sccache` | alternative | cargo | Shared compiler cache for CI and teams. |  |
| `mold` | alternative | cargo | Very fast linker for Linux. `wild` is a newer one written in Rust. |  |
| `release-plz` | use | cargo | Release pull requests, changelogs and publishing from CI. |  |
| `cargo-release` | alternative | cargo | Releases driven from your machine. |  |
| `cargo-zigbuild` | alternative | cargo | Cross-compilation using Zig as the linker. |  |
| `cross` | niche | cargo | Cross-compilation in containers. | Install from the repository. The crates.io release is from 2023. |
| `cargo-binstall` | use | cargo | Installs prebuilt binaries of cargo tools. |  |
| `bacon` | use | cargo | Runs check, clippy or tests on every save. |  |
| `tracing` | use | production | Structured events and spans. |  |
| `tracing-subscriber` | use | production | Formats, filters and layers for tracing output. |  |
| `tracing-opentelemetry` | alternative | production | Sends tracing spans to OpenTelemetry. |  |
| `opentelemetry` | alternative | production | The OpenTelemetry API. Use with `opentelemetry_sdk` and `opentelemetry-otlp`. | Pin all the OTel crates to matching versions. |
| `metrics` | use | production | Metrics facade: `counter!`, `gauge!`, `histogram!`. |  |
| `metrics-exporter-prometheus` | use | production | Prometheus endpoint for the `metrics` facade. |  |
| `sentry` | alternative | production | Error and panic reporting to Sentry. |  |
| `console-subscriber` | niche | production | Feeds `tokio-console` with live task data. |  |
| `pprof` | niche | production | CPU profiles from a running service. |  |
| `tracing-appender` | niche | production | Non-blocking log files. Containers should log to stdout. |  |
| `rustup` | use | language | Installs and switches toolchains. |  |
| `rust-analyzer` | use | language | The language server for editors. |  |
| `structopt` | AVOID | language | Old derive for arguments. | Merged into clap's derive API. |
| `ureq` | alternative | language | Small blocking HTTP client for programs with no async runtime. |  |
| `bpaf` | niche | language | Argument parser that compiles faster than clap. |  |
