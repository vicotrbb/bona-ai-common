# WebAssembly

WebAssembly has two real costs: calls across the boundary and bytes shipped. Keep the boundary coarse, and measure the binary before you try to shrink it.

## Principles

- **Keep the seam narrow and coarse.** A few calls that carry a lot of data beat many calls that carry a little.
- **Measure size, then cut.** `twiggy` shows what is in the binary. The culprit is usually formatting and panic machinery, not your code.
- **The host owns the event loop.** In a browser there is no tokio. Futures are driven by the JavaScript event loop through `wasm-bindgen-futures`.
- **Pin everything.** The `wasm-bindgen` crate and its CLI must be the exact same version, and the UI frameworks are pre-1.0.

## Rules

### 1. Batch work across the JavaScript boundary.

Each crossing marshals its arguments. Pass one slice or typed array instead of calling per element.

Avoid:

```rust
for p in &points {
    ctx.fill_rect(p.x, p.y, 1.0, 1.0); // 50,000 crossings
}
```

Prefer:

```rust
let pixels: Vec<u8> = rasterize(&points);          // all in Rust
let image = ImageData::new_with_u8_clamped_array(Clamped(&pixels), width)?;
ctx.put_image_data(&image, 0.0, 0.0)?;             // one crossing
```

### 2. Set a size-focused release profile and run `wasm-opt`.

These settings commonly halve the binary. Try both `s` and `z`: `s` is sometimes smaller.

Prefer:

```ini
[profile.release]
opt-level = "s"
lto = true
codegen-units = 1
panic = "abort"
strip = true

# then:  wasm-opt -Os -o out.wasm in.wasm
```

### 3. Pin `wasm-bindgen` and `wasm-bindgen-cli` to the same exact version.

The CLI writes glue code that must match the library's internal schema. A mismatch fails the build with a confusing error. Tools like Trunk manage this for you.

Prefer:

```ini
[dependencies]
wasm-bindgen = "=0.2.130"

# cargo install wasm-bindgen-cli --version 0.2.130 --locked
```

### 4. Pass structured data with `serde-wasm-bindgen`, not JSON strings.

It converts directly between Rust types and JavaScript values, which is smaller and usually faster than serialising to a string and parsing it again.

### 5. Enable only the `web-sys` features you use.

Every browser API is behind a Cargo feature, and each one adds binding code to your binary.

### 6. Use `wasm-bindgen-futures` in the browser. No tokio, no threads by default.

`wasm32-unknown-unknown` has no threads and no blocking. `spawn_local` schedules a future on the browser's event loop. Any dependency that needs tokio's runtime will not compile.

### 7. In Wasmtime, build the `Engine` and compile each component once. Create a `Store` per request.

Compilation is the expensive step and the result is made to be shared. A `Store` holds one instance's state and is cheap. For untrusted code, also set fuel or epoch limits and memory limits on the store.

### 8. Build portable server-side modules as WASI components with WIT interfaces.

A component declares typed imports and exports, so hosts in any language can load it. WASI 0.3, ratified in June 2026, adds native async. Check which WASI version your runtime supports before you choose a target.

## Anti-patterns

- **Per-element JavaScript calls in a loop.** Boundary overhead dominates the run time. Fix: One call with a buffer.
- **Shipping a debug or unoptimised build.** Megabytes of download for kilobytes of logic. Fix: Release profile, `wasm-opt`, then measure.
- **`format!` and `unwrap()` throughout size-critical code.** They drag in the formatting and panic machinery. Fix: Simple error enums and `Option` handling.
- **A Wasmtime `Engine` per request.** You pay full compilation on every call. Fix: Compile once at startup.
- **`wee_alloc`.** Unmaintained, with a known memory leak. Fix: The default allocator.
- **Tracking a framework's git `main`.** Your build breaks on someone else's Tuesday. Fix: A pinned crates.io release.

## Decisions

- **Leptos, Dioxus or Yew?** Leptos for a web-first app with server rendering and fine-grained reactivity. Dioxus if you want one codebase for web, desktop and mobile. Yew if you prefer its component model: it is stable, but slower moving.
- **`wasm-pack` or `wasm-bindgen-cli`?** Trunk or `cargo-leptos` for apps, since they run the CLI for you. `wasm-pack` when you publish an npm package.
- **Which target?** `wasm32-unknown-unknown` for browsers and JavaScript-hosted edge runtimes. `wasm32-wasip2` for components on Wasmtime today.
- **Wasmtime or Wasmer?** Wasmtime. It is the reference runtime for the component model and WASI.
- **Rust on Cloudflare Workers?** It works through `workers-rs`, and the project itself warns of rough edges: D1 is alpha and Queues are beta. Choose it when the logic is already in Rust.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `wasm-bindgen` | use | Bindings between Rust and JavaScript. |  |
| `web-sys` | use | Typed browser APIs. `js-sys` covers JavaScript built-ins. |  |
| `wasm-bindgen-futures` | use | Bridges Rust futures and JavaScript promises. |  |
| `serde-wasm-bindgen` | use | Converts Rust types to JavaScript values through serde. | No release since February 2024. |
| `trunk` | use | Bundler and dev server for client-side apps. |  |
| `leptos` | use | Full-stack web framework with signals and server rendering. | Pre-1.0. Pin it. |
| `wasmtime` | use | Runtime for embedding WebAssembly modules and components. | Releases monthly. |
| `wit-bindgen` | use | Generates guest bindings from WIT interfaces. |  |
| `wasm-opt` | use | Post-link size and speed optimiser from Binaryen. |  |
| `gloo` | alternative | Friendlier wrappers over `web-sys`: timers, events, storage, fetch. |  |
| `wasm-pack` | alternative | Builds and packages a crate for npm. |  |
| `dioxus` | alternative | React-style UI across web, desktop and mobile. |  |
| `yew` | alternative | Component-based web framework. |  |
| `worker` | alternative | Cloudflare Workers in Rust (`workers-rs`). |  |
| `spin-sdk` | alternative | Serverless components on Spin. |  |
| `twiggy` | alternative | Shows what takes space in a `.wasm` file. |  |
| `sycamore` | niche | Reactive web UI without a virtual DOM. |  |
| `wasmer` | niche | Alternative runtime. |  |
| `wee_alloc` | AVOID | Small allocator. | Unmaintained. |
