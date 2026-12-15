# Web APIs and services

Start with axum on tokio and tower. Keep handlers thin, put cross-cutting work in layers, and send every failure through one error type.

## Principles

- **Handlers are thin.** Extract, call one service function, map the result. Nothing else.
- **Cross-cutting behaviour lives in tower layers.** Tracing, timeouts, auth, compression and limits are written once and apply to every route.
- **One error type decides every status code.** Handlers use `?`. The mapping to HTTP is in one place and cannot drift.
- **Own the edges.** Timeouts, body limits, shutdown and token validation have defaults you did not choose. Set them on purpose.

## Rules

### 1. Return `Result<T, AppError>` from handlers and implement `IntoResponse` once.

Every route then gets the same status codes and error body, and internal details never reach the client. Log the full error there, once.

Prefer:

```rust
#[derive(Debug, thiserror::Error)]
enum AppError {
    #[error("not found")]
    NotFound,
    #[error(transparent)]
    Internal(#[from] anyhow::Error),
}

impl IntoResponse for AppError {
    fn into_response(self) -> Response {
        let status = match &self {
            AppError::NotFound => StatusCode::NOT_FOUND,
            AppError::Internal(e) => {
                tracing::error!(error = ?e, "request failed");
                StatusCode::INTERNAL_SERVER_ERROR
            }
        };
        (status, Json(json!({ "error": status.canonical_reason() }))).into_response()
    }
}
```

### 2. Keep SQL and business rules out of handlers.

A service function that takes plain types can be tested with a function call. A handler full of logic needs an HTTP client to test.

Avoid:

```rust
async fn create(State(db): State<PgPool>, Json(b): Json<NewUser>) -> Response {
    if b.email.is_empty() { return StatusCode::BAD_REQUEST.into_response(); }
    sqlx::query!("INSERT INTO users ...").execute(&db).await.unwrap();
    // 60 more lines
}
```

Prefer:

```rust
async fn create(
    State(app): State<AppState>,
    Json(body): Json<NewUser>,
) -> Result<(StatusCode, Json<User>), AppError> {
    let user = app.users.register(body.try_into()?).await?;
    Ok((StatusCode::CREATED, Json(user)))
}
```

### 3. Make state cheap to clone: pools and clients are already handles.

Axum clones state for every request. `PgPool` and `reqwest::Client` are `Arc`s inside, so cloning them is a counter bump. Wrap anything else in `Arc`.

Prefer:

```rust
#[derive(Clone)]
struct AppState {
    db: PgPool,
    http: reqwest::Client,
    config: Arc<Config>,
}
```

### 4. Create one `reqwest::Client` at startup, with a timeout.

The client owns the connection pool. A new client per request redoes the TLS handshake every time. It also has no overall timeout unless you set one.

Prefer:

```rust
let http = reqwest::Client::builder()
    .timeout(Duration::from_secs(10))
    .build()?;
```

### 5. Stack middleware with `ServiceBuilder` and read it top to bottom.

Inside `ServiceBuilder` the first layer listed sees the request first. With repeated `.layer()` calls on a router the order is reversed, which is how timeouts end up inside the thing they should wrap.

Prefer:

```rust
let app = Router::new()
    .route("/users/{id}", get(get_user))
    .layer(
        ServiceBuilder::new()
            .layer(TraceLayer::new_for_http())                 // outermost
            .layer(TimeoutLayer::new(Duration::from_secs(15)))
            .layer(CompressionLayer::new()),
    )
    .with_state(state);
```

### 6. Validate input at the extractor, into a type that proves it.

`Json<T>` already rejects wrong shapes. For field rules, convert the wire type into a domain type with `TryFrom`, or use `garde` or `validator` in a `ValidatedJson` extractor. Handlers then never see bad data.

### 7. Shut down gracefully on SIGTERM, with a deadline.

Containers stop a service with SIGTERM, not Ctrl-C. Without handling it, every deploy cuts off requests in flight. Open WebSocket and SSE connections never finish by themselves, so cap the wait.

Prefer:

```rust
axum::serve(listener, app)
    .with_graceful_shutdown(shutdown_signal()) // ctrl_c or SIGTERM
    .await?;
```

### 8. Set a body size limit that matches each route.

Axum's default limit is about 2 MB. Raise it on upload routes with `DefaultBodyLimit` and nowhere else, so one client cannot fill your memory.

### 9. Configure JWT validation explicitly: algorithm, issuer, audience.

Accepting whatever algorithm the token names is the classic JWT hole. Pin the algorithm, set the issuer and audience you expect, and take the key from your own config, never from the token.

### 10. Test the router in process with `tower::ServiceExt::oneshot`.

A `Router` is a tower service. You can send it a request and inspect the response with no socket, which makes handler tests as fast as unit tests.

Prefer:

```rust
let res = app
    .oneshot(Request::get("/users/42").body(Body::empty())?)
    .await?;
assert_eq!(res.status(), StatusCode::OK);
```

## Anti-patterns

- **`e.to_string()` in the response body.** Database errors leak table names, queries and hosts. Fix: A fixed message for the client, the detail in the log.
- **`.unwrap()` in a handler.** The request dies with a dropped connection and no useful response. Fix: `?` into `AppError`.
- **`/:id` paths after moving to axum 0.8.** The syntax is now `/{id}` and `/{*rest}`. Old paths panic at startup. Fix: Update every route.
- **A global `Arc<Mutex<AppState>>`.** Every request waits for the same lock. Fix: Immutable shared state, with locks only around the small parts that change.
- **No limits on GraphQL queries.** One nested query can ask for the whole database. Fix: `limit_depth`, `limit_complexity` and a `DataLoader` for N+1.

## Decisions

- **axum or actix-web?** axum. It shares the tower middleware ecosystem with tonic and hyper, and it is the community default. actix-web is mature and fast, and a fine choice if your team already knows it.
- **A framework with batteries included?** `loco` if you want Rails-style conventions: models, jobs, mailers and generators on top of axum and SeaORM.
- **How do I produce OpenAPI docs?** `utoipa`, which generates the spec from your types and handlers. `aide` is the alternative for axum.
- **gRPC?** `tonic` with `prost`. It is moving under the official gRPC project, whose own `grpc` crate is still a preview.
- **WebSocket or SSE?** SSE (`axum::response::Sse`) for server-to-client updates: it is plain HTTP and reconnects by itself. WebSocket when the client talks back often.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `axum` | use | Web framework: routing, extractors, responses, WebSocket and SSE. |  |
| `tower` | use | The `Service` and `Layer` traits that middleware is built from. |  |
| `tower-http` | use | Ready-made layers: tracing, timeout, CORS, compression, body limits. |  |
| `reqwest` | use | HTTP client. | 0.13 uses rustls by default, and `json` is an opt-in feature. |
| `tonic` | use | gRPC server and client. |  |
| `prost` | use | Protocol Buffers code generation. |  |
| `async-graphql` | use | GraphQL server with axum integration. |  |
| `utoipa` | use | OpenAPI spec generated from code. |  |
| `jsonwebtoken` | use | JWT signing and validation. | v12 needs a crypto backend feature: `aws_lc_rs` or `rust_crypto`. |
| `tower-sessions` | use | Server-side sessions as a tower layer. |  |
| `oauth2` | use | OAuth 2 client flows. Use `openidconnect` for OIDC. |  |
| `garde` | use | Derive-based input validation. `validator` is the older alternative. |  |
| `actix-web` | alternative | Mature, fast web framework with its own middleware system. |  |
| `loco-rs` | alternative | Rails-style framework on top of axum. |  |
| `tower_governor` | alternative | Rate limiting as a tower layer. |  |
| `rocket` | niche | Macro-heavy, friendly framework. | Development is intermittent. |
| `salvo` | niche | Framework with built-in OpenAPI and ACME. |  |
| `hyper` | niche | The HTTP implementation under axum and reqwest. Use it directly only for custom protocols. |  |
| `aide` | niche | Another code-first OpenAPI generator for axum. |  |
| `poem` | AVOID | Framework with OpenAPI derive. | No release since July 2025. Fine for existing code. |
