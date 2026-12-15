# Observability and production

Four things get decided once, in `main`: where telemetry goes, how the process shuts down, how secrets are held, and what runs in the container.

## Principles

- **Libraries emit, binaries configure.** A library that installs a logger breaks the application's own setup.
- **Structured fields, not formatted strings.** `user_id = %id` can be searched and counted. A sentence with the ID inside it cannot.
- **Telemetry has a budget.** Every distinct label value is a new time series. A user ID in a metric label will take down your metrics store.
- **Fail loudly at startup, never silently later.** Check config, connections and migrations before you accept traffic.

## Rules

### 1. Install one subscriber in `main`: JSON in production, filtered by `RUST_LOG`.

One place owns format and level. JSON lines are what log pipelines parse. Flush any exporter only after the server has drained.

Prefer:

```rust
tracing_subscriber::fmt()
    .json()
    .with_env_filter(EnvFilter::try_from_default_env().unwrap_or_else(|_| "info".into()))
    .init();
```

### 2. Instrument functions and record fields. Skip secrets and large arguments.

`#[instrument]` opens a span per call and records the arguments, so every event inside carries the context. It records everything by default, including passwords.

Avoid:

```rust
info!("user {} placed order {} for {}", user.id, order.id, order.total);
```

Prefer:

```rust
#[tracing::instrument(skip_all, fields(user_id = %user.id, order_id = %order.id))]
async fn place_order(user: &User, order: Order, card: &Card) -> Result<Receipt> {
    let receipt = charge(card, order.total).await?;
    tracing::info!(total = %order.total, "order placed");
    Ok(receipt)
}
```

### 3. Keep metric labels to a small fixed set.

Use the route template (`/users/{id}`), the method and the status class. Per-user detail belongs in traces and logs.

Avoid:

```rust
counter!("requests_total", "path" => req.uri().path().to_owned()).increment(1);
```

Prefer:

```rust
counter!("http_requests_total", "route" => "/users/{id}", "status" => "2xx").increment(1);
```

### 4. Handle SIGTERM, stop taking work, drain with a deadline.

Orchestrators send SIGTERM, wait a grace period, then kill. Cancel a root token, let tasks finish, and give up before the kill arrives so you can still flush logs.

Prefer:

```rust
async fn shutdown_signal() {
    let ctrl_c = tokio::signal::ctrl_c();
    #[cfg(unix)]
    {
        use tokio::signal::unix::{signal, SignalKind};
        let mut term = signal(SignalKind::terminate()).expect("install SIGTERM handler");
        tokio::select! { _ = ctrl_c => {}, _ = term.recv() => {} }
    }
    #[cfg(not(unix))]
    let _ = ctrl_c.await;
}
```

### 5. Hold secrets in `SecretString`.

Its `Debug` prints `[REDACTED]`, it is wiped on drop, and reading it takes an explicit `expose_secret()` that is easy to find in review.

Prefer:

```rust
#[derive(Debug, Deserialize)]
struct Config {
    database_url: SecretString,
    listen_addr: SocketAddr,
}

let pool = PgPool::connect(config.database_url.expose_secret()).await?;
```

### 6. Load and validate all configuration at startup, into one typed struct.

A missing variable should stop the deploy, not the first request that needs it an hour later.

### 7. Expose separate liveness and readiness endpoints.

Liveness says the process is not stuck. Readiness says it can serve, and should start failing as soon as shutdown begins so the load balancer stops sending traffic.

### 8. Log panics through tracing and decide what a panic does.

By default a panic in a spawned task kills that task quietly. Install a panic hook that logs. For a service where a broken invariant must not linger, `panic = "abort"` lets the orchestrator restart a clean process.

### 9. Ship a small image that runs as non-root.

A static musl binary on `distroless/static:nonroot` is a few megabytes, with no shell and no package manager to exploit. It keeps CA certificates, which `scratch` lacks. Use rustls so you need no OpenSSL.

Prefer:

```bash
FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=builder /app/target/x86_64-unknown-linux-musl/release/server /server
ENTRYPOINT ["/server"]
```

### 10. Tell tokio how many CPUs the container really has.

A runtime that starts 64 workers inside a 2-CPU limit spends its time being throttled. Recent Rust versions read cgroup limits. Set `worker_threads` explicitly if latency looks odd under a CPU quota.

## Anti-patterns

- **`println!` as logging.** No levels, no fields, no context, and it blocks on stdout. Fix: `tracing`.
- **A subscriber installed inside a library.** Conflicts with the application's, or silently drops events. Fix: Only `main` installs.
- **Secrets in `#[derive(Debug)]` structs.** The first debug log of the config leaks them. Fix: `SecretString`.
- **High-cardinality metric labels.** Memory blow-up in the metrics backend and a large bill. Fix: Bounded labels.
- **Shutdown that waits forever.** One stuck task holds the deploy until the kill signal. Fix: A timeout around the drain.
- **Running as root with a full OS image.** A larger attack surface and a slower pull, for nothing. Fix: Distroless, non-root.

## Decisions

- **`tracing` or `log`?** `tracing`. It understands spans across `.await` and still collects records from crates that use `log`.
- **Prometheus or OpenTelemetry for metrics?** The `metrics` crate with the Prometheus exporter when Prometheus scrapes you. OpenTelemetry when one pipeline must carry traces, metrics and logs.
- **glibc or musl?** musl for a static binary and the smallest image. Its allocator is slow under threads, so pair it with `mimalloc` or `jemalloc`. glibc on `distroless/cc` when a dependency needs it.
- **How do I find a stuck task?** `tokio-console` in staging. It needs a special build flag, so keep it behind a feature that is off in release.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `tracing` | use | Structured events and spans. |  |
| `tracing-subscriber` | use | Formats, filters and layers for tracing output. |  |
| `metrics` | use | Metrics facade: `counter!`, `gauge!`, `histogram!`. |  |
| `metrics-exporter-prometheus` | use | Prometheus endpoint for the `metrics` facade. |  |
| `secrecy` | use | Secret wrappers that redact and zero themselves. |  |
| `tokio-util` | use | `CancellationToken` and `TaskTracker` for shutdown. |  |
| `tracing-opentelemetry` | alternative | Sends tracing spans to OpenTelemetry. |  |
| `opentelemetry` | alternative | The OpenTelemetry API. Use with `opentelemetry_sdk` and `opentelemetry-otlp`. | Pin all the OTel crates to matching versions. |
| `sentry` | alternative | Error and panic reporting to Sentry. |  |
| `console-subscriber` | niche | Feeds `tokio-console` with live task data. |  |
| `pprof` | niche | CPU profiles from a running service. |  |
| `tracing-appender` | niche | Non-blocking log files. Containers should log to stdout. |  |
