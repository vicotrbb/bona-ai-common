# Ownership and borrowing

Decide who owns each value before you write the code. Most fights with the borrow checker are an ownership question you have not answered yet.

## Principles

- **Ownership is a design decision.** Pick the owner first, then write signatures. Compiler errors after that point at real design problems.
- **Borrow in parameters, own in structs.** A borrowed parameter accepts more callers. An owned field keeps lifetime parameters from spreading through every type that touches it.
- **Every clone, `Arc` and lock is a cost you chose.** Each is fine with a reason. A clone added only to quiet the compiler hides the question instead of answering it.
- **Link with indices when data has cycles.** Graphs, trees with parent links and entity stores work best as a `Vec` or `slotmap` plus keys. Keys are `Copy`, carry no lifetime and cannot leak.

## Rules

### 1. Take `&str`, `&[T]` and `&T` in parameters, never `&String`, `&Vec<T>` or `&Box<T>`.

The borrowed form accepts literals, slices and owned values alike, and it removes one pointer hop. Clippy flags the other form as `ptr_arg`.

Avoid:

```rust
fn shout(name: &String) -> String { name.to_uppercase() }
// shout("ferris") does not compile
```

Prefer:

```rust
fn shout(name: &str) -> String { name.to_uppercase() }
// accepts &String, &str and literals
```

### 2. Own long-lived data in structs. Give a struct a lifetime only when it is a short-lived view.

A reference field forces a lifetime parameter on every type that contains the struct. A parser over an input buffer earns that. Application state does not.

Avoid:

```rust
struct App<'a> {
    config: &'a Config,
    cache: &'a Cache,
}
```

Prefer:

```rust
struct App {
    config: Arc<Config>, // shared, owned
    cache: Cache,
}

struct Tokens<'src> { src: &'src str } // a view: fine
```

### 3. Restructure the borrow before you reach for `.clone()`.

Most borrow errors come from one borrow covering too much of `self`. Borrow the fields separately, shorten the scope, or move the value out with `mem::take`.

Avoid:

```rust
for item in self.items.clone() { // copies the whole Vec
    self.total += item.price;
}
```

Prefer:

```rust
for item in &self.items {       // borrows one field
    self.total += item.price;   // mutates another: allowed
}

let old = std::mem::take(&mut self.buffer); // move out, leave empty
```

### 4. Return `Cow` when a function usually passes its input through unchanged.

`Cow` borrows on the common path and allocates only on the path that edits. Callers who need a `String` call `.into_owned()`.

Prefer:

```rust
use std::borrow::Cow;

fn expand_tabs(s: &str) -> Cow<'_, str> {
    if s.contains('\t') {
        Cow::Owned(s.replace('\t', "    "))
    } else {
        Cow::Borrowed(s)
    }
}
```

### 5. Store graph nodes in an arena and link them by key.

`Rc<RefCell<Node>>` with parent pointers leaks on cycles and turns borrow mistakes into run-time panics. Generational keys also reject a key whose node was deleted.

Avoid:

```rust
struct Node {
    parent: Option<Rc<RefCell<Node>>>,
    children: Vec<Rc<RefCell<Node>>>,
}
```

Prefer:

```rust
slotmap::new_key_type! { struct NodeId; }

struct Node {
    parent: Option<NodeId>,
    children: Vec<NodeId>,
}
let mut nodes: SlotMap<NodeId, Node> = SlotMap::with_key();
```

### 6. Keep lock guards for a few lines, and never across an `.await` or a blocking call.

A guard held across an await stalls every task that wants the lock, and with a std `Mutex` it often will not compile at all. Copy out what you need, then drop the guard.

Avoid:

```rust
let mut state = shared.lock().unwrap();
let fresh = fetch_remote().await; // lock held while waiting
state.apply(fresh);
```

Prefer:

```rust
let fresh = fetch_remote().await;
shared.lock().unwrap().apply(fresh); // guard lives one statement
```

### 7. Use `LazyLock` and `OnceLock` from std for globals.

`LazyLock` (Rust 1.80) replaces `lazy_static!` when the initialiser is fixed. `OnceLock` (1.70) fits when the value is set later from inputs. New code needs neither `lazy_static` nor `once_cell`.

Prefer:

```rust
use std::sync::LazyLock;

static WORD: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\w+").expect("valid regex"));
```

### 8. If you take two locks, always take them in the same order.

Two threads that lock A then B, and B then A, will deadlock eventually. Write the order down next to the fields, or merge the two into one lock.

## Anti-patterns

- **Clone to satisfy the borrow checker.** Creates a second copy that silently drifts from the first, and hides an ownership problem. Fix: Narrow the borrow, split the struct, or pass ownership by value.
- **`Rc<RefCell<T>>` everywhere.** Moves borrow checking to run time, where a mistake is a panic. Fix: One owner plus `&mut`, or an arena with keys. Use `Weak` for back-links if you must use `Rc`.
- **`Arc<Mutex<T>>` as the default for shared state.** Every access becomes a lock, and lock scopes grow until one crosses an await. Fix: Give the state to one task and send it messages. Lock only what is truly shared.
- **Self-referential structs built with raw pointers.** Moving the struct leaves the pointer dangling. No stable language feature makes this safe. Fix: Store an index or a `Range` into the owned buffer.
- **Calling `.lock().unwrap()` without a poisoning policy.** A panic in one thread then cascades into every thread that touches the lock. Fix: Decide per lock: propagate the panic on purpose, recover with `into_inner`, or use `parking_lot`, which has no poisoning.

## Decisions

- **`Rc` or `Arc`?** `Rc` on one thread, `Arc` as soon as the value crosses a thread or a spawned task. The compiler tells you when you guessed wrong.
- **`Cell` or `RefCell`?** `Cell` for small `Copy` values: it cannot panic. `RefCell` for everything else on one thread.
- **std `Mutex` or `parking_lot`?** std by default. Move to `parking_lot` when a profile shows contention or you want no poisoning.
- **Clone or `Cow`?** `Cow` when most calls only read. A plain clone when you always edit.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `slotmap` | use | Generational arena for graphs, trees and entity stores. |  |
| `parking_lot` | alternative | Smaller, faster `Mutex` and `RwLock` without poisoning. |  |
| `arc-swap` | alternative | Lock-free reads of a value that is replaced now and then, such as config. |  |
| `dashmap` | alternative | Concurrent hash map. | Easy to deadlock if you hold a reference while calling back into the map. |
| `smallvec` | niche | A `Vec` that keeps a few items inline. Measure before adopting. |  |
| `dhat` | niche | Heap profiler that shows which clones and allocations are hot. |  |
| `once_cell` | niche | Lazy cells from before std had them. | Still maintained. Prefer std in new code. |
| `lazy_static` | AVOID | Old lazy statics. | Replaced by `std::sync::LazyLock`. |
| `generational-arena` | AVOID | Older arena crate. | No release since 2023. Use `slotmap`. |
