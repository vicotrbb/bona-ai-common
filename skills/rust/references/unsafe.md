# Unsafe and FFI

`unsafe` does not turn the rules off. It moves the proof from the compiler to you, so write the proof down and keep the area it covers small.

## Principles

- **A safe function must be sound for every input.** If safe code can cause undefined behaviour through your API, the bug is yours, whatever the caller did.
- **Every unsafe block carries its proof.** A `// SAFETY:` comment names the invariant and where it is established. Without it a reviewer has nothing to check.
- **Generate the boundary, do not type it.** Hand-copied C declarations drift from the header and still compile. The mismatch shows up as memory corruption.
- **Tools are evidence, not proof.** Miri and sanitizers find bugs on the paths your tests run. They say nothing about paths that did not run.

## Rules

### 1. Put a `// SAFETY:` comment on every unsafe block.

It is the proof the compiler no longer does for you. Clippy's `undocumented_unsafe_blocks` enforces it.

Avoid:

```rust
let first = unsafe { *ptr };
```

Prefer:

```rust
// SAFETY: ptr came from Box::into_raw in new() and is freed
// only in Drop, so it is valid and aligned here.
let first = unsafe { *ptr };
```

### 2. Keep each unsafe block to one operation, even inside an `unsafe fn`.

A wide block hides which line needs the proof. The 2024 edition warns when an `unsafe fn` body does unsafe things without its own block.

### 3. Document an `unsafe fn` with a `# Safety` section that lists what the caller must guarantee.

The contract moves to the caller, so the caller has to be able to read it. Each call site then answers it in its own SAFETY comment.

### 4. Use `MaybeUninit` for uninitialised memory. Never `mem::zeroed` or `mem::uninitialized`.

All zeros is not a valid value for references, `NonNull`, `bool`-like enums and many other types. Creating one is undefined behaviour at once, even if you never read it.

Avoid:

```rust
let mut cfg: Config = unsafe { std::mem::zeroed() };
c_fill(&mut cfg);
```

Prefer:

```rust
let mut cfg = MaybeUninit::<Config>::uninit();
// SAFETY: c_fill writes every field before returning 0.
let cfg = unsafe {
    if c_fill(cfg.as_mut_ptr()) != 0 { return Err(Error::Fill); }
    cfg.assume_init()
};
```

### 5. Model a nullable pointer as `Option<NonNull<T>>` or `Option<&T>`.

References are never null. `Option` of a reference uses null for `None` at no cost, and the type forces the null check.

### 6. Generate C bindings with `bindgen` from the real header.

The compiler cannot check a hand-written `extern` declaration against C. One wrong integer width corrupts the stack silently. `bindgen` needs libclang at build time, so some projects commit the generated file instead.

### 7. Mark every type that crosses the boundary `#[repr(C)]` and use the `std::ffi` types.

Rust may reorder struct fields. `repr(C)` fixes the layout C expects, and `c_int`, `c_char` and `CStr` match C's sizes on every platform. Write C strings as `c"literal"`.

### 8. Write 2024-edition FFI: `unsafe extern` blocks and `#[unsafe(no_mangle)]`.

Symbol names are one global namespace the compiler cannot check, so the edition makes you say `unsafe` where you rely on it.

Prefer:

```rust
unsafe extern "C" {
    pub safe fn abs(x: c_int) -> c_int;       // no preconditions
    pub unsafe fn strlen(s: *const c_char) -> usize;
}

#[unsafe(no_mangle)]
pub extern "C" fn mylib_version() -> u32 { 3 }
```

### 9. Give every object that crosses the boundary one `create` and one `free`, on the same side.

Memory allocated by Rust must be freed by Rust, and the same for C, because the allocators differ. Wrap foreign handles in a Rust type whose `Drop` calls the free function.

Prefer:

```rust
#[unsafe(no_mangle)]
pub extern "C" fn engine_new() -> *mut Engine {
    Box::into_raw(Box::new(Engine::default()))
}

/// # Safety
/// `e` must come from engine_new and not be used afterwards.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn engine_free(e: *mut Engine) {
    if !e.is_null() { drop(unsafe { Box::from_raw(e) }); }
}
```

### 10. Run Miri on tests of pure-Rust unsafe code, and sanitizers on tests that link C or C++.

Miri catches aliasing and provenance bugs but cannot see into native code. Sanitizers see native code only if it was built with the same `-fsanitize` flag. You need both to cover a mixed codebase.

## Anti-patterns

- **A safe wrapper that trusts its caller.** A safe `fn get(&self, i: usize)` that skips the bounds check is unsound, however careful today's callers are. Fix: Check inside, return `Option`, or mark the function `unsafe`.
- **`transmute` to convert.** It checks only size. A wrong enum value or a null reference is instant undefined behaviour. Fix: `as` casts, `from_bits`, `TryFrom`, or `bytemuck` and `zerocopy`, which check at compile time.
- **`static mut`.** Any reference to it is a data race waiting to happen. The 2024 edition rejects it. Fix: An atomic, a `Mutex`, or `OnceLock`.
- **Unsafe for speed without a benchmark.** `get_unchecked` rarely beats an iterator, and now you own a proof obligation. Fix: Measure. Restructure so the compiler can remove the check.
- **Passing `&T` or `&mut T` across FFI.** The other side does not know Rust's aliasing rules and will break them. Fix: Raw pointers at the boundary, turned into references inside a justified block.

## Decisions

- **Which binding tool?** C: `bindgen` to call it, `cbindgen` to be called. C++: `cxx`. Python: `pyo3` with `maturin`. Node: `napi-rs`. Swift and Kotlin from one core: `uniffi`.
- **`extern "C"` or `extern "C-unwind"`?** `extern "C"`. A panic that reaches it aborts the process, which is safe. Use `catch_unwind` inside if you would rather return an error code. `C-unwind` is only for unwinding through C++ frames on purpose.
- **Write unsafe or use a crate?** std first, then a vetted crate (`bytemuck`, `zerocopy`, `memmap2`). Write your own only when neither fits, behind a small safe API.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `miri` | use | Interpreter that detects undefined behaviour in Rust code. | A rustup component on nightly. Cannot check native code. |
| `bindgen` | use | Generates Rust declarations from C headers. |  |
| `cbindgen` | use | Generates a C header from your Rust API. |  |
| `cxx` | use | Safe two-way interop with C++. |  |
| `pyo3` | use | Python extension modules in Rust. |  |
| `maturin` | use | Builds and publishes `pyo3` wheels. |  |
| `napi-rs` | use | Node.js native addons with generated TypeScript types. |  |
| `uniffi` | use | Kotlin, Swift, Python and Ruby bindings from one Rust interface. |  |
| `cc` | use | Compiles C and C++ sources from `build.rs`. |  |
| `libc` | use | C types and function declarations for the platform. |  |
| `bytemuck` | use | Safe casts between plain-data types and bytes. |  |
| `cargo-careful` | niche | Runs tests with extra std debug checks. Faster than Miri, catches less. |  |
