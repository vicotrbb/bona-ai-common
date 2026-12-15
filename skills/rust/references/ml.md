# Numeric, scientific and ML code

Use the narrowest tool for each stage: an array crate for the math, Polars for tables, ONNX Runtime to serve models. Train in Python unless you have a reason not to.

## Principles

- **Match the array type to the data.** Fixed small vectors and matrices for geometry, N-dimensional arrays for tensors, DataFrames for tables.
- **Load once, run many times.** Loading and optimising a model takes seconds. Inference takes milliseconds. Never do the first per request.
- **Reproducibility is something you write.** Seed a named generator. Default generators may change algorithm between releases.
- **Pre-1.0 means pinned.** `burn`, `candle`, `ort` 2.x and `rig` all change their APIs. Pin exact versions and keep each behind one module of your own.

## Rules

### 1. Take array views or slices in numeric functions.

A view lets the caller pass a column, a window or the whole array with no copy. An owned parameter forces a clone on anyone who wants to keep their data.

Avoid:

```rust
fn mean(xs: Array1<f64>) -> f64 { xs.sum() / xs.len() as f64 }
```

Prefer:

```rust
fn mean(xs: ArrayView1<f64>) -> f64 { xs.sum() / xs.len() as f64 }

let m = mean(matrix.column(2)); // no copy
```

### 2. Use fixed-size types for small geometry.

`Vector3` and `Matrix4` live on the stack and their dimensions are checked at compile time. A dynamic matrix for a 3x3 transform allocates on the heap and checks sizes at run time.

### 3. Operate on whole columns, not rows in a loop.

A column operation runs over one contiguous buffer and vectorises. A row loop with indexed access goes through dynamic typing on every cell and is often 100x slower.

### 4. Build the inference session once at startup and share it.

Creating an `ort` session parses and optimises the graph. Keep sessions in application state, behind a small pool if the run call needs exclusive access.

### 5. Run inference and heavy math off the async workers.

A 40 ms forward pass on an async worker stalls every other request on that thread. Use `spawn_blocking` or a dedicated thread pool sized for your cores or GPU.

Prefer:

```rust
let session = state.session.clone();
let output = tokio::task::spawn_blocking(move || session.run(input)).await??;
```

### 6. Seed a named generator when results must repeat.

`rand::rng()` is right for ordinary randomness. For a test or simulation that asserts exact values, use `ChaCha8Rng::seed_from_u64(n)`: a fixed, published algorithm that gives the same stream on every platform and version.

### 7. Release the Python GIL around Rust computation in PyO3.

While you hold it, every other Python thread waits. `py.detach(...)` (named `allow_threads` before PyO3 0.26) lets them run while Rust works.

Prefer:

```rust
#[pyfunction]
fn pairwise(py: Python<'_>, points: Vec<[f64; 3]>) -> Vec<f64> {
    py.detach(|| compute_distances(&points))
}
```

### 8. Benchmark linear algebra on your own shapes.

Published numbers conflict because the winner depends on matrix size, sparsity and hardware. `nalgebra` wins on small fixed sizes, and `faer` on large dense decompositions.

## Anti-patterns

- **Cloning arrays to pass them.** Gigabytes copied for nothing. Fix: `.view()` and slices.
- **A session or model built per request.** Seconds of latency on every call. Fix: Load at startup.
- **`Vec<Vec<f64>>` as a matrix.** Scattered allocations and no vectorisation. Fix: `ndarray::Array2` or one flat `Vec`.
- **Exact-value tests on an unseeded generator.** Tests that fail at random, or after an upgrade. Fix: A seeded `ChaCha8Rng`.
- **`ort = "2"` in Cargo.toml.** 2.0 has only release candidates, and Cargo skips pre-releases for a plain range. Fix: Pin the exact candidate, such as `=2.0.0-rc.15`.

## Decisions

- **`ndarray` or `nalgebra`?** `ndarray` for N-dimensional data in the NumPy style. `nalgebra` for linear algebra and geometry with sizes known at compile time.
- **`burn` or `candle`?** `candle` to run existing Hugging Face models. `burn` to train in Rust with portable GPU backends. For most teams: train in Python, export to ONNX, serve with `ort`.
- **Pure-Rust inference?** `tract` runs ONNX models with no C++ dependency, which helps on embedded targets and in WebAssembly.
- **How do I call LLM APIs?** A plain `reqwest` client is often enough for one provider. `async-openai` for a typed OpenAI client. `rig` when you want one interface across many providers, with tools and retrieval.
- **How do I ship Rust to Python users?** `pyo3` with `maturin`, plus the `numpy` crate to share arrays without copying.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `ndarray` | use | N-dimensional arrays with views and slicing. |  |
| `nalgebra` | use | Linear algebra with fixed and dynamic sizes. |  |
| `polars` | use | DataFrames with lazy, parallel queries. |  |
| `ort` | use | ONNX Runtime bindings for serving models. | 2.0 is release candidates only. Pin exactly. |
| `tokenizers` | use | The Hugging Face tokenizer library. |  |
| `safetensors` | use | Safe, fast format for model weights. |  |
| `rand` | use | Random numbers and distributions. | 0.10 renamed core traits. Check which version examples assume. |
| `faer` | alternative | Fast dense and sparse decompositions on large matrices. |  |
| `tract` | alternative | ONNX inference in pure Rust. |  |
| `candle` | alternative | Minimal tensor library from Hugging Face, aimed at inference. |  |
| `burn` | alternative | Deep learning framework with training and swappable backends. | Its LibTorch backend was deprecated in 0.22. |
| `statrs` | alternative | Statistical distributions and functions. |  |
| `rig-core` | alternative | One interface over many LLM providers, with agents and retrieval. |  |
| `tch` | niche | Bindings to LibTorch, for existing TorchScript models. |  |
| `linfa` | niche | Classical ML: clustering, regression, SVMs. |  |
| `async-openai` | niche | Typed client for the OpenAI API. |  |
| `cubecl` | niche | GPU compute kernels written in Rust. |  |
