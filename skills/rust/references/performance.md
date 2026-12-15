# Algorithms and performance

Idiomatic Rust is already fast. Extra speed comes from measuring, then allocating less, then choosing the right collection, in that order.

## Principles

- **Profile before you change anything.** Guesses about hot spots are wrong more often than right, including yours and mine.
- **Allocation is the usual cost.** Every `String`, `Vec`, `Box` and `format!` asks the allocator for memory. Count them in hot paths.
- **Write the simple version first.** Iterators and std collections compile to tight code. Keep the clever version for what a benchmark proves.
- **Build settings are free speed.** A release profile with LTO costs compile time, not engineering time.

## Rules

### 1. Profile a release build with line tables, using samply or cargo-flamegraph.

Debug builds are 10x to 100x slower and misleading. Line tables give the profiler names and line numbers at no run-time cost.

Prefer:

```ini
[profile.release]
debug = "line-tables-only"

# then:  samply record ./target/release/myapp
```

### 2. Benchmark with criterion or divan, and pass inputs through `black_box`.

Without it the optimizer may compute the answer at compile time and you measure nothing.

Prefer:

```rust
c.bench_function("parse", |b| {
    b.iter(|| parse(std::hint::black_box(INPUT)))
});
```

### 3. Reuse buffers. Preallocate with `with_capacity` when you know the size.

`clear()` keeps the memory, so a buffer declared outside the loop is allocated once. `write!` into an existing `String` beats `format!` making a new one.

Avoid:

```rust
for line in lines {
    let key = format!("{}:{}", prefix, line); // allocates every turn
    sink.send(key)?;
}
```

Prefer:

```rust
let mut key = String::with_capacity(64);
for line in lines {
    key.clear();
    write!(key, "{prefix}:{line}")?;
    sink.send(&key)?;
}
```

### 4. Keep iterator chains lazy. `collect()` once, at the end.

A `collect()` in the middle of a chain builds a `Vec` only to iterate it again. Often you need no `Vec` at all: `sum`, `fold`, `any` and `for_each` consume the chain directly.

Avoid:

```rust
let evens: Vec<_> = xs.iter().filter(|x| *x % 2 == 0).collect();
let total: u64 = evens.iter().map(|x| *x * 2).sum();
```

Prefer:

```rust
let total: u64 = xs.iter().filter(|x| *x % 2 == 0).map(|x| x * 2).sum();
```

### 5. Pick the collection by the operation you do most.

`Vec` for almost everything: contiguous memory wins. `VecDeque` for queues, `HashMap` for lookup, `BTreeMap` when you need order or ranges, `BinaryHeap` for a priority queue. A linked list is nearly never the answer.

### 6. Keep the default hasher for keys an outsider can choose.

std's SipHash resists collision attacks on purpose. Switch to `rustc-hash` or `foldhash` for internal keys such as integers and interned IDs, and only when the profile shows hashing.

### 7. Sort with `sort_unstable` unless you need equal items kept in order.

It is faster and allocates nothing. Use `sort_by_cached_key` when computing the key is expensive, and `select_nth_unstable` when you only need the top k.

### 8. Set the release profile for shipped binaries.

One codegen unit and LTO let the compiler optimise across crates, often worth 10 to 20 percent. `panic = "abort"` shrinks the binary. All three cost build time, so keep them out of dev.

Prefer:

```ini
[profile.release]
lto = "fat"
codegen-units = 1
panic = "abort"
```

### 9. Remove bounds checks by restructuring, not with `get_unchecked`.

Iterate with `iter()`, `zip` and `chunks_exact` and there is no index to check. If you must index, one `assert!(i < v.len())` before the loop often lets the compiler drop the rest.

### 10. Try a different allocator only with a benchmark in hand.

`mimalloc` or `jemalloc` can give a real gain in allocation-heavy, multi-threaded servers, and none in other programs. It is a two-line change, so test it on your workload.

## Anti-patterns

- **Optimising without a profile.** You make the code worse and the hot spot is somewhere else. Fix: Profile, fix the top entry, measure again.
- **Benchmarking a debug build.** The numbers describe a program you will never ship. Fix: `cargo bench` or `--release`.
- **`clone()` in a hot loop.** Each one is an allocation plus a copy. Fix: Borrow, or move the value on its last use.
- **`Vec<Vec<f64>>` as a matrix.** Every row is its own allocation, so the cache misses on each one. Fix: One flat `Vec<f64>` indexed by `row * width + col`, or `ndarray`.
- **`String` keys built per lookup.** Allocating a key just to look something up. Fix: Look up with `&str`, or intern keys to integers.
- **`target-cpu=native` in a shipped binary.** It crashes with an illegal instruction on older CPUs. Fix: Set a baseline such as `x86-64-v3`, or detect features at run time.

## Decisions

- **Iterator chain or `for` loop?** Whichever reads better. They compile to the same code. Use a loop when you need early exits with complicated state.
- **criterion or divan?** criterion: statistics, regression detection, widely used. divan has a nicer attribute API but has not had a release since early 2025.
- **How do I do SIMD on stable?** First write a plain loop over slices and check that the compiler vectorises it. If not, use the `wide` crate. `std::simd` is still nightly only.
- **`SmallVec` or `Vec`?** `Vec`. Move to `SmallVec` when a profile shows many tiny short-lived vectors, and to `ArrayVec` when there is a hard maximum.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `criterion` | use | Statistical benchmarks with regression detection. |  |
| `samply` | use | Sampling profiler for macOS, Linux and Windows, viewed in the Firefox profiler. |  |
| `cargo-flamegraph` | use | Records a profile and draws a flame graph. |  |
| `hashbrown` | use | The hash map inside std, with extra APIs. |  |
| `indexmap` | use | A hash map that remembers insertion order. |  |
| `memchr` | use | SIMD byte and substring search. |  |
| `petgraph` | use | Graph data structures and algorithms. |  |
| `wide` | use | Portable SIMD types on stable Rust. |  |
| `divan` | alternative | Lightweight benchmarks with attribute macros. | No release since April 2025. |
| `rustc-hash` | alternative | Very fast hashing for integer keys. | Not safe for attacker-chosen keys. |
| `foldhash` | alternative | Fast general-purpose hashing with random seeds. |  |
| `ahash` | alternative | Fast hashing with some collision resistance. |  |
| `arrayvec` | alternative | A fixed-capacity vector that never touches the heap. |  |
| `mimalloc` | alternative | Drop-in global allocator. |  |
| `tikv-jemallocator` | alternative | jemalloc as the global allocator, with heap profiling. |  |
| `bumpalo` | niche | Arena allocation: many small objects freed all at once. |  |
| `cargo-pgo` | niche | Profile-guided optimisation builds. |  |
