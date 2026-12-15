# Decision trees

## Which pointer do I need?

- How many owners does the value have?
  - One
    - What do you need from it?
      - Just hold it
          → **T**. Keep it as a plain value on the stack or inside its parent struct. No pointer is the fastest pointer.
      - Look at it for a while
          → **&T or &mut T**. Borrow it. Take `&str` and `&[T]` in function arguments rather than `&String` and `&Vec<T>`, so callers can pass any view.
      - It is recursive, huge or a trait object
          → **Box<T>**. One owner, value on the heap. Use it for recursive types, for `Box<dyn Trait>`, and to keep a large variant from bloating an enum.
      - Sometimes borrowed, sometimes owned
          → **Cow<'a, T>**. Borrow in the common case and allocate only when you must change the data. A good return type for functions that usually pass input through untouched.
  - Several
    - Do the owners live on different threads or tasks?
      - No, one thread
        - Do the owners need to change it?
          - No
              → **Rc<T>**. Shared read-only ownership on one thread. Use `Weak` for back-pointers so cycles do not leak.
          - Yes
              → **Rc<RefCell<T>>**. It works, but the borrow check moves to run time and a mistake is a panic. First ask whether one owner plus indices would do: for graphs and trees, store nodes in a `Vec` or `slotmap` and link them by index.
      - Yes
        - How is it changed?
          - Never
              → **Arc<T>**. Shared read-only ownership across threads. Cloning an `Arc` copies a pointer and bumps a counter. It does not copy the data.
          - A counter or flag
              → **AtomicU64 / AtomicBool**. A single number or flag needs no lock. Use `Ordering::Relaxed` for plain counters and think harder only when one atomic guards other data.
          - Short updates
              → **Arc<Mutex<T>>**. Use `std::sync::Mutex` and keep the lock for a few lines. Never hold it across an `.await`. Reach for `tokio::sync::Mutex` only when you truly must hold a lock while awaiting.
          - Read often, replaced rarely
              → **Arc<RwLock<T>> or ArcSwap<T>**. For config and routing tables that are read on every request and replaced now and then, `arc-swap` gives lock-free reads. `RwLock` is fine when writes are rare and short.
          - Long work that awaits
              → **One owner task + a channel**. Give the state to a single task and send it messages over a bounded `mpsc` channel. No lock is held across an await because there is no lock.

## Which error type do I return?

- Who deals with this failure?
  - Calling code that must react to each case
      → **enum Error + thiserror**. Libraries and domain crates return a typed enum so callers can `match` on it. Keep variants about what went wrong for the caller, not about which dependency you used.
  - A person reading a log or terminal
      → **anyhow::Result<T> + .context()**. Application code mostly reports errors rather than handling them. Add one line of context at each layer so the final message reads like a story of what the program was trying to do.
  - Nobody. It means my code has a bug
      → **panic: expect("why this cannot fail")**. A broken invariant is a bug, not an error. Panic with a message that states the invariant. Do not turn bugs into `Result`s that every caller must pretend to handle.
  - It is not a failure, the value is just missing
      → **Option<T>**. Absence is not an error. Return `Option` and let the caller decide whether missing is a problem, with `.ok_or(...)` or `.context(...)`.

## Async, threads or rayon?

- What does the work spend its time waiting on?
  - Network or disk, many things at once
      → **async on tokio**. Async exists to hold thousands of waiting connections cheaply. Tokio is the runtime the ecosystem assumes, so choosing it means every library works.
  - The CPU
    - Can the data be split into independent pieces?
      - Yes, it is a collection
          → **rayon: .par_iter()**. Change `.iter()` to `.par_iter()` and rayon spreads the work over all cores with work stealing. Async would add cost here and no speed.
      - No, it is a few long jobs
          → **std::thread::scope + channels**. Plain threads are the right tool for a handful of long-running jobs. Scoped threads can borrow from the stack, so you often need no `Arc`.
  - Both, in one server
      → **tokio + spawn_blocking or rayon**. Keep the async workers free. Anything that runs longer than about 100 microseconds without an `.await` goes to `spawn_blocking` (blocking IO) or to rayon with a `oneshot` channel for the reply (CPU work).
  - A few calls in a script or CLI
      → **Plain blocking code**. A runtime is not free: it costs compile time, binary size and coloured functions. A CLI that makes three requests is simpler and just as fast with blocking calls.
