# Data and persistence

Let the database and the compiler check each other. Write real SQL that is verified at build time, and use types that cannot hold a wrong value.

## Principles

- **One pool per process.** Create it in `main` and clone the handle. A pool per request is no pool.
- **Transactions are short.** Do network calls before you open one. An open transaction holds locks and a connection.
- **Types match the domain.** `Decimal` for money, UTC instants for time, UUIDv7 for keys.
- **Anything you write to disk needs a version.** The format will outlive the code that wrote it.

## Rules

### 1. Write SQL as a checked static string. Never build it with `format!`.

Bound parameters cannot become SQL text, which removes injection. `query_as!` also checks column names and types against the real schema. Commit the `.sqlx` directory from `cargo sqlx prepare` so builds work offline.

Avoid:

```rust
let q = format!("SELECT * FROM users WHERE email = '{email}'");
sqlx::query(&q).fetch_one(&pool).await?;
```

Prefer:

```rust
let user = sqlx::query_as!(
    User,
    "SELECT id, email, created_at FROM users WHERE email = $1",
    email,
)
.fetch_optional(&pool)
.await?;
```

### 2. Wrap every multi-statement write in a transaction and commit explicitly.

A transaction that is dropped rolls back, so an early `?` return leaves the database clean. Forgetting `commit()` also rolls back, which is the safe way to fail.

Prefer:

```rust
let mut tx = pool.begin().await?;
sqlx::query!("UPDATE accounts SET balance = balance - $1 WHERE id = $2", amount, from)
    .execute(&mut *tx).await?;
sqlx::query!("UPDATE accounts SET balance = balance + $1 WHERE id = $2", amount, to)
    .execute(&mut *tx).await?;
tx.commit().await?;
```

### 3. Embed migrations and never edit one that has run.

Databases that already applied the old version will not see your edit, so environments drift apart silently. Add a new migration instead.

Prefer:

```rust
sqlx::migrate!("./migrations").run(&pool).await?;
```

### 4. Store money as `rust_decimal::Decimal`, or as integer cents.

`0.1 + 0.2` is not `0.3` in binary floating point. Serialise decimals as strings in JSON so the client cannot round them either.

Avoid:

```rust
struct Invoice { total: f64 }
```

Prefer:

```rust
struct Invoice {
    #[serde(with = "rust_decimal::serde::str")]
    total: Decimal,
}
```

### 5. Store instants in UTC and apply a time zone only for display.

A local time without its zone is ambiguous when clocks change. Use `jiff` in new code: it ships the time zone database and its arithmetic knows about daylight saving.

### 6. Use UUIDv7 for primary keys.

v7 IDs start with a timestamp, so new rows land next to each other in the index instead of on random pages. The trade-off is that an ID reveals when it was made.

Prefer:

```rust
let id = Uuid::now_v7(); // uuid = { features = ["v7"] }
```

### 7. Turn rows into domain types at the repository boundary.

A struct that derives `FromRow` mirrors a table. If handlers use it directly, every schema change ripples through the whole program. Convert once, where the data enters.

### 8. Use `#[serde(deny_unknown_fields)]` on config, and `#[serde(default)]` on things that evolve.

A typo in a config key should fail at startup, not be ignored. Messages from other services should tolerate new fields, so there you want the opposite.

### 9. Put a version in front of any binary format you persist.

One byte lets future code recognise old data and migrate it. Use `postcard` for compact Rust-to-Rust data: it has a written, stable wire format.

## Anti-patterns

- **N+1 queries.** One query for the list, then one per row. Fast with 10 rows, a timeout with 10,000. Fix: A join, or `WHERE id = ANY($1)`.
- **Holding a transaction across an HTTP call.** Locks and a pooled connection stay busy for as long as the remote takes. Fix: Call first, then open the transaction.
- **`f64` for money.** Rounding errors add up and reconciliations fail by a cent. Fix: `Decimal` or integer minor units.
- **An ORM entity as the API response.** Your database schema becomes your public contract. Fix: A separate response type with `From`.
- **New work on `bincode` or `sled`.** `bincode` is archived and its 3.0 release is a deliberate compile error. `sled` has been in beta for years with a format change pending. Fix: `postcard` and `redb`.

## Decisions

- **sqlx, diesel or SeaORM?** `sqlx` if you like writing SQL and want it checked. `diesel` if you prefer a typed query builder and the strongest compile-time guarantees. `sea-orm` if you want entities and relations in the ActiveRecord style.
- **chrono, time or jiff?** `jiff` for new code that touches time zones. `chrono` when a dependency such as `sqlx` needs it: `sqlx` has no `jiff` feature yet.
- **Which embedded store?** SQLite through `rusqlite` when you want queries. `redb` for a pure-Rust key-value store. `rocksdb` when you need its write throughput and accept a C++ build.
- **Which binary format?** `postcard` between Rust programs. Protobuf (`prost`) across languages. `rkyv` when you must read huge data with no decoding step.
- **Which Redis client?** `redis` with a `ConnectionManager` created once. `fred` has had no release since early 2025.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `sqlx` | use | Async SQL with queries checked against the schema at build time. | 0.9: runtime and driver are opt-in features. |
| `diesel` | use | Typed query builder and ORM. Async through `diesel-async`. |  |
| `rusqlite` | use | SQLite bindings. |  |
| `redis` | use | Redis and Valkey client. |  |
| `redb` | use | Embedded ACID key-value store in pure Rust. |  |
| `serde` | use | The serialisation framework everything plugs into. |  |
| `serde_json` | use | JSON. |  |
| `postcard` | use | Compact binary format with a stable spec. |  |
| `jiff` | use | Dates, times, zones and spans. |  |
| `rust_decimal` | use | Exact decimal numbers for money. |  |
| `uuid` | use | UUIDs, including time-ordered v7. |  |
| `sea-orm` | alternative | Entity-based async ORM built on sqlx. |  |
| `tokio-postgres` | alternative | Low-level Postgres driver with pipelining. |  |
| `rocksdb` | alternative | Bindings to RocksDB for write-heavy storage. |  |
| `rkyv` | alternative | Zero-copy deserialisation. |  |
| `chrono` | alternative | Long-established date and time crate with the widest integration. |  |
| `fjall` | niche | LSM-tree key-value store in pure Rust. |  |
| `turso` | niche | SQLite rewritten in Rust. | Pre-1.0. |
| `fred` | AVOID | Alternative Redis client. | No release since February 2025. |
| `sled` | AVOID | Embedded store. | Still beta. On-disk format will change. |
| `bincode` | AVOID | Old binary format. | Archived. Pin 2.x only to read old data. |
