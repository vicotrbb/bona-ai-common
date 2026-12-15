# Idioms and macros

Write a function first, a generic second, a trait third. Write a macro only when the syntax itself has to change.

## Principles

- **Use the least magic that works.** Function, then generic, then trait, then `macro_rules!`, then a proc macro. Stop at the first one that does the job.
- **Let the compiler nag you, on your terms.** Set lints once in `Cargo.toml` and fix what they find. Suppress one with `#[expect(..., reason = "...")]`, which warns you when the excuse stops being needed.
- **Prefer expressions.** `if`, `match` and blocks return values. Use that instead of declaring a variable and assigning it in three branches.

## Rules

### 1. Reach for iterators and combinators before index loops.

An iterator chain states what you want, skips bounds checks the compiler cannot remove from indexing, and never goes off by one.

Avoid:

```rust
let mut names = Vec::new();
for i in 0..users.len() {
    if users[i].active {
        names.push(users[i].name.clone());
    }
}
```

Prefer:

```rust
let names: Vec<_> = users.iter()
    .filter(|u| u.active)
    .map(|u| u.name.clone())
    .collect();
```

### 2. Use `let ... else` and `if let` chains to keep the happy path flat.

Early returns for the failure cases leave the main logic unindented. Let chains (stable in the 2024 edition) remove the last reason for nested `if let`.

Avoid:

```rust
if let Some(user) = find(id) {
    if let Some(email) = user.email {
        if email.verified {
            send(email);
        }
    }
}
```

Prefer:

```rust
let Some(user) = find(id) else { return };

if let Some(email) = user.email && email.verified {
    send(email);
}
```

### 3. Implement `From` for conversions and let `?` and `.into()` use it.

One `From` impl gives you `Into` for free and lets `?` convert errors without `map_err`. Use `TryFrom` when the conversion can fail.

### 4. Implement `Default` and use struct update syntax for options.

Callers set the two fields they care about and take the rest. You can add fields later without touching them.

Prefer:

```rust
let opts = Options { retries: 5, ..Default::default() };
```

### 5. Write a function before a macro.

A function is type-checked, shows up in docs, has good errors and evaluates its arguments once. A macro that repeats an argument evaluates it twice.

Avoid:

```rust
macro_rules! square { ($x:expr) => { $x * $x }; }
square!(next_id()); // calls next_id twice
```

Prefer:

```rust
fn square(x: u64) -> u64 { x * x }
```

### 6. Use `macro_rules!` for repetition a function cannot express, and keep it small.

Its honest uses are implementing a trait for a list of types, and tiny DSLs. It needs no extra crate and no extra compile step.

Prefer:

```rust
macro_rules! impl_id {
    ($($t:ident),*) => { $(
        impl Id for $t { fn raw(&self) -> u64 { self.0 } }
    )* };
}
impl_id!(UserId, OrderId, InvoiceId);
```

### 7. Write a proc macro only when you must read the shape of a type.

A derive has to see fields and attributes, so it has to be a proc macro. It also needs its own crate and adds compile time for every user. Parse with `syn`, generate with `quote`, read attributes with `darling`.

### 8. Report proc macro errors with `syn::Error`, never with `panic!`.

A panic points at the derive line and says little. A spanned error underlines the exact token the user got wrong. Test both with `trybuild`.

Prefer:

```rust
return syn::Error::new_spanned(&field.ty, "expected a String field")
    .to_compile_error()
    .into();
```

### 9. Set lints in `Cargo.toml`. Do not put `#![deny(warnings)]` in the source.

With `deny(warnings)` in the code, a new compiler release that adds a lint breaks your build and everyone who depends on you. Deny warnings in CI instead.

Prefer:

```ini
[workspace.lints.rust]
unsafe_code = "forbid"

[workspace.lints.clippy]
unwrap_used = "warn"
dbg_macro = "deny"
```

## Anti-patterns

- **Writing Java in Rust.** Trait hierarchies, getters and setters for everything, and `Box<dyn>` fields to imitate inheritance. Fix: Data in structs and enums, behaviour in functions and small traits, composition by holding fields.
- **Sentinel values.** `-1` or an empty string meaning `none` will be used as a real value one day. Fix: `Option<T>`.
- **Enormous `match` arms.** Two hundred lines per arm hide the shape of the decision. Fix: One function per arm. The `match` then reads as a table.
- **`#[allow]` without a reason.** Nobody remembers why, so nobody dares to remove it. Fix: `#[expect(lint, reason = "...")]`.
- **A macro to save ten lines.** Readers must expand it in their heads and tools lose track of the code. Fix: A function or a generic.

## Decisions

- **`macro_rules!` or a proc macro?** `macro_rules!` when matching tokens is enough. A proc macro when you need field names, types or attributes.
- **Const generic or a run-time length?** A const generic when the size is part of the type, like `Matrix<3, 3>`. A slice or `Vec` when the length comes from input.
- **`impl Trait` or a named generic?** `impl Trait` for simple arguments and return types. A named generic when two parameters must be the same type or callers need turbofish.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `syn` | use | Parses Rust code inside proc macros. | Major versions change the syntax tree. Pin one. |
| `quote` | use | Generates Rust code inside proc macros. |  |
| `darling` | use | Reads `#[attribute(options)]` into a typed struct with good errors. |  |
| `trybuild` | use | Tests that code fails to compile with the message you expect. |  |
| `cargo-expand` | use | Shows what a macro expands to. | Needs a nightly toolchain installed. |
| `itertools` | use | The iterator methods std is missing: `chunks`, `join`, `sorted`, `dedup_by`. |  |
| `paste` | AVOID | Builds identifiers in `macro_rules!`. | Archived by its author. Prefer a proc macro if you need this. |
