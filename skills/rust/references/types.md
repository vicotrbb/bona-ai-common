# Types and API design

The type system is the cheapest reviewer you will ever have. Put each rule about your data into a type, and the compiler checks it on every build, forever.

## Principles

- **Make illegal states unrepresentable.** If a combination of values should never exist, shape the type so it cannot be written down.
- **Every public item is a promise.** Callers will depend on anything you expose. Keep the surface small and plan for change from the first release.
- **Static dispatch by default.** Generics and `impl Trait` cost nothing at run time. Keep `dyn Trait` for the places that need a mixed collection or a plugin point.
- **The signature should say what the call means.** A reader should understand `resize(img, Fit::Cover)` without opening the docs.

## Rules

### 1. Wrap values that share a representation but differ in meaning in a newtype.

The compiler then refuses to swap a `UserId` for an `OrderId`. A type alias does not help, because an alias is the same type.

Avoid:

```rust
fn transfer(from: u64, to: u64, cents: u64) { /* ... */ }
transfer(amount, alice, bob); // compiles, moves the wrong money
```

Prefer:

```rust
struct AccountId(u64);
struct Cents(u64);

fn transfer(from: AccountId, to: AccountId, amount: Cents) { /* ... */ }
```

### 2. Parse, don't validate: private field, fallible constructor.

A public field lets anyone build an invalid value. With a private field the check runs once, at the edge, and every function downstream can rely on it.

Prefer:

```rust
pub struct Email(String);

impl Email {
    pub fn parse(s: &str) -> Result<Self, EmailError> {
        if s.contains('@') { Ok(Self(s.to_owned())) } else { Err(EmailError) }
    }
    pub fn as_str(&self) -> &str { &self.0 }
}
```

### 3. Model states as an enum that carries only the data valid in each state.

A struct with `Option` fields and a status flag allows combinations that make no sense. An enum makes the compiler handle every real case and no fake ones.

Avoid:

```rust
struct Connection {
    state: State,
    socket: Option<TcpStream>,   // Some only when connected?
    retry_at: Option<Instant>,   // Some only when waiting?
}
```

Prefer:

```rust
enum Connection {
    Idle,
    Connected { socket: TcpStream },
    Waiting { retry_at: Instant },
}
```

### 4. Replace `bool` parameters with enums.

`connect("db", true, false)` tells the reader nothing, and two bools are easy to swap. An enum names the choice and can grow a third option later.

Avoid:

```rust
render(page, true, false);
```

Prefer:

```rust
render(page, Theme::Dark, Toolbar::Hidden);
```

### 5. Use typestate when calling things in the wrong order is a real bug.

Each state is a zero-sized marker type, so `send()` exists only on a request that has a URL. Keep this for small, fixed sets of states. If the state depends on data, return a `Result` instead.

Prefer:

```rust
struct Request<S> { url: Option<Url>, _s: PhantomData<S> }
struct NoUrl; struct Ready;

impl Request<NoUrl> { fn url(self, u: Url) -> Request<Ready> { /* ... */ } }
impl Request<Ready> { fn send(self) -> Response { /* ... */ } }
// Request::new().send() does not compile
```

### 6. Give a type with many optional settings a builder, and fail only in `build()`.

A builder lets you add settings later without breaking callers. Setters that return `Result` add noise and cannot check settings against each other.

### 7. Use an enum, not `dyn Trait`, when you know every implementation.

A closed set as an enum needs no boxing, keeps dispatch visible and lets `match` check that you handled every case. `dyn` is for sets that others extend.

### 8. Mark public enums and structs `#[non_exhaustive]`, and seal traits only you should implement.

Adding a variant to a public enum breaks every exhaustive `match` downstream. Adding a required method to an open trait breaks every implementor. Both attributes buy you room to grow.

Prefer:

```rust
#[non_exhaustive]
pub enum Error { NotFound, Timeout }

mod private { pub trait Sealed {} }
pub trait Backend: private::Sealed { /* only this crate can implement */ }
```

### 9. Derive the common traits on public types, and do not repeat derive bounds on the struct.

Users expect `Debug`, `Clone`, `PartialEq` and `Default` where they make sense, and they cannot add them for you. A bound like `struct W<T: Clone>` forces every user to meet it. Put bounds on the `impl` that needs them.

### 10. Run `cargo-semver-checks` in CI for every published library.

Semver in Rust has surprises: a new defaulted trait method can still break callers through name clashes, and raising the minimum Rust version deserves a minor bump. A tool catches what review misses.

## Anti-patterns

- **Stringly typed APIs.** `status: String` accepts `"actve"` and fails far from the typo. Fix: An enum, with `FromStr` or serde doing the parsing at the edge.
- **Public fields on a type with rules.** Anyone can build an invalid value and skip your check. Fix: Private fields, a constructor, read-only accessors.
- **`dyn Trait` everywhere.** Heap allocation and virtual calls by default, plus the limits of dyn compatibility. `async fn` in traits is not dyn compatible. Fix: Generics for arguments, an enum for closed sets, `dyn` at one boundary.
- **Over-generic signatures.** Five type parameters and a `where` clause no one can read, to support one caller. Fix: Start concrete. Add a generic when the second real caller shows up.
- **`Deref` used as inheritance.** Hides which methods exist and confuses `self`. Fix: Forwarding methods or a trait. `Deref` is for smart pointers.

## Decisions

- **Generics or `dyn Trait`?** Generics or `impl Trait` for arguments. `dyn` when you need a `Vec` of mixed types, a plugin point, or shorter compile times at a boundary.
- **`impl Into<String>` or `&str` in a parameter?** `&str` if you only read. `impl Into<String>` if you are going to store it, so callers with a `String` avoid a copy.
- **Which builder derive?** `bon` for new code: it checks required fields at compile time and also gives functions named arguments. `typed-builder` is the established alternative.
- **Is adding a trait method a breaking change?** Without a default: yes, major. With a default: usually fine, but it can clash with a method of the same name. Sealing the trait removes the risk.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `bon` | use | Compile-time-checked builders and named arguments. |  |
| `bitflags` | use | Sets of on/off options that combine. |  |
| `cargo-semver-checks` | use | Finds semver-breaking API changes in CI. |  |
| `typed-builder` | alternative | Compile-time-checked builders for structs. |  |
| `derive_more` | alternative | Derives `Display`, `From`, `Add` and friends for newtypes. |  |
| `strum` | alternative | Derives string conversion and iteration for enums. |  |
| `derive_builder` | niche | Run-time-checked builders. | No release since 2024. |
