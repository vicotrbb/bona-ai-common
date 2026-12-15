# Async and concurrency

Async is for waiting, threads are for computing. Use tokio, bound every queue, and treat every `.await` as a place where your code may simply stop.

## Principles

- **Cancellation is a drop.** Any future can vanish at any `.await`. Keep state consistent across each one, or run the critical part in a spawned task that cannot be dropped by the caller.
- **Give each piece of mutable state one owner.** A task that owns the state and reads commands from a channel needs no lock and cannot deadlock.
- **Bound everything.** Channels, in-flight requests and blocking pools all need a number. A queue without a limit turns a slow consumer into an out-of-memory crash.
- **Shutdown is a feature.** Signal it with a `CancellationToken`, wait for tasks to finish, and put a deadline on the wait.

## Rules

### 1. Never block an async worker. Send blocking calls to `spawn_blocking` and CPU work to rayon.

Anything that takes more than about 100 microseconds between awaits starves other tasks. That includes `std::fs`, `std::thread::sleep`, password hashing and big JSON parses.

Avoid:

```rust
async fn handler(body: Bytes) -> Hash {
    argon2_hash(&body) // 80 ms on the async worker
}
```

Prefer:

```rust
async fn handler(body: Bytes) -> Result<Hash> {
    let hash = tokio::task::spawn_blocking(move || argon2_hash(&body)).await?;
    Ok(hash)
}
```

### 2. Use `std::sync::Mutex` for short critical sections, and never hold its guard across an `.await`.

The std mutex is faster and is what the tokio docs recommend for plain data. `tokio::sync::Mutex` is only for the rare lock that must stay held while awaiting, such as one shared connection. Clippy's `await_holding_lock` catches mistakes.

Avoid:

```rust
let mut cache = state.cache.lock().unwrap();
let user = db.fetch(id).await?;   // guard held across await
cache.insert(id, user);
```

Prefer:

```rust
let user = db.fetch(id).await?;
state.cache.lock().unwrap().insert(id, user);
```

### 3. Use bounded channels and `.send().await`.

When the channel is full the sender waits, so a slow consumer slows the producer instead of filling memory. Use `try_send` only when dropping the message is the designed answer. Play with the demo above to see the difference.

Avoid:

```rust
let (tx, rx) = mpsc::unbounded_channel();
```

Prefer:

```rust
let (tx, rx) = mpsc::channel(1024);
tx.send(job).await?; // waits when the worker is behind
```

### 4. Put only cancel-safe futures in `select!`.

`select!` drops the branches that lose. A dropped `read_exact` or `write_all` has already moved some bytes, and they are gone. `recv()`, `accept()` and `Interval::tick()` are safe. Check the docs of each method.

Avoid:

```rust
loop {
    tokio::select! {
        r = stream.read_exact(&mut buf) => handle(r?), // loses bytes if cancelled
        _ = shutdown.cancelled() => break,
    }
}
```

Prefer:

```rust
let mut frames = FramedRead::new(stream, LengthDelimitedCodec::new());
loop {
    tokio::select! {
        Some(frame) = frames.next() => handle(frame?), // buffer survives
        _ = shutdown.cancelled() => break,
    }
}
```

### 5. Keep a handle to every task you spawn.

A detached task that panics or fails does so silently. A `JoinSet` collects results as they finish and aborts what is left when it is dropped.

Avoid:

```rust
tokio::spawn(async move { sync_account(id).await }); // errors vanish
```

Prefer:

```rust
let mut tasks = JoinSet::new();
for id in ids { tasks.spawn(sync_account(id)); }
while let Some(res) = tasks.join_next().await {
    res??; // first ? is a panic or abort, second is the task's error
}
```

### 6. Limit concurrency with a number, not with hope.

Spawning a task per item for a million items opens a million connections. `buffer_unordered(n)` on a stream or a `Semaphore` keeps a fixed number in flight.

Prefer:

```rust
stream::iter(urls)
    .map(|url| fetch(url))
    .buffer_unordered(32)      // at most 32 requests at once
    .try_collect::<Vec<_>>()
    .await?;
```

### 7. Shut down with a `CancellationToken` and a `TaskTracker`.

Cancellation is cooperative: tasks must watch the token. Waiting on the tracker makes shutdown finish when the work does, and a timeout around the wait stops one stuck task from blocking a deploy.

Prefer:

```rust
let token = CancellationToken::new();
let tracker = TaskTracker::new();
tracker.spawn(worker(token.clone()));

shutdown_signal().await;
token.cancel();
tracker.close();
let _ = tokio::time::timeout(Duration::from_secs(30), tracker.wait()).await;
```

### 8. Put a timeout on every call that leaves the process.

A peer that accepts the connection and then says nothing will hold your task forever. `reqwest::Client` has no overall timeout unless you set one.

### 9. Write `async fn` in traits directly, and add `Send` where you spawn.

Async functions in traits are stable. Their futures carry no `Send` promise, so generic code that spawns them needs `trait_variant::make` or an explicit bound. For `dyn Trait` you still need `async-trait` or a boxed future.

## Anti-patterns

- **Blocking in async code.** One slow call stalls every task on that worker. Latency spikes with no CPU use. Fix: `spawn_blocking`, async IO, or rayon behind a `oneshot`.
- **`tokio::spawn` and forget.** Panics and errors disappear, and tasks outlive shutdown. Fix: `JoinSet` or `TaskTracker`.
- **Unbounded channels by default.** Memory grows until the process is killed. Fix: `mpsc::channel(n)`. Choose `n` from measured load.
- **`Arc<Mutex<Vec<Job>>>` as a queue.** You have rebuilt a channel without wake-ups or backpressure. Fix: A channel and one owner task.
- **A new `sleep` in every `select!` loop turn.** The timer restarts each time another branch wins, so it may never fire. Fix: Create the timer once outside the loop, or use `interval`.
- **`par_iter` inside a handler.** Rayon blocks the calling thread, which here is an async worker. Fix: `rayon::spawn` plus a `oneshot` reply, with a semaphore to cap batches.

## Decisions

- **tokio or another runtime?** tokio. The ecosystem assumes it. `async-std` is discontinued and points to `smol`, which is fine for small programs. `glommio` and `monoio` (io_uring, thread per core) have had no release since 2024.
- **`join!` or `select!`?** `join!` when you need every result. `select!` when the first to finish decides and the rest should be cancelled.
- **Which channel?** `tokio::sync::mpsc` for work queues, `oneshot` for a single reply, `watch` for the latest value of a setting, `broadcast` for events to many listeners. `crossbeam-channel` in code with no async.
- **`spawn_blocking` or rayon?** `spawn_blocking` for blocking IO and library calls that finish. Rayon for CPU work that can be split, because its pool is sized to your cores.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `tokio` | use | The async runtime: tasks, timers, IO, channels. | Has LTS release lines for slow-moving projects. |
| `tokio-util` | use | `CancellationToken`, `TaskTracker`, codecs. |  |
| `futures` | use | Stream combinators, `join_all`, `select` helpers. |  |
| `rayon` | use | Data parallelism for CPU work: `par_iter`. |  |
| `crossbeam-channel` | use | Fast channels for threaded, non-async code. |  |
| `trait-variant` | use | Generates the `Send` version of a trait with async methods. |  |
| `async-trait` | alternative | Async methods on `dyn Trait`. | Boxes each returned future. |
| `flume` | alternative | One channel type for both sync and async callers. | Maintenance mode: critical fixes only. |
| `smol` | alternative | A small runtime made of separate pieces. | Last release in 2024. |
| `loom` | niche | Tests every interleaving of concurrent code that uses atomics and locks. |  |
| `tokio-console` | niche | A live view of tasks: which are stuck, which never yield. |  |
| `async-std` | AVOID | Older runtime. | Discontinued. Its README recommends `smol`. |
