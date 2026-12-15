# Streams, messaging and pipelines

Bytes arrive in arbitrary chunks, queues fill up, and data sets outgrow memory. Good pipeline code assumes all three from the first line.

## Principles

- **Every buffer has a bound.** Channels, in-flight futures, frame sizes and batch sizes each get a number you chose.
- **Share buffers, copy on purpose.** `Bytes` lets many tasks hold views of one allocation. Copy a slice out only when you keep it long after the rest.
- **Streams are lazy.** Nothing runs until something polls the stream, and dropping it stops the work.
- **Pick the engine by the shape of the data.** Messages go through a broker client. Tables go through Arrow, with Polars or DataFusion to query them.

## Rules

### 1. Frame byte streams with a `tokio-util` codec.

A `Decoder` keeps the partial data between reads and returns `Ok(None)` until a full frame is there. `LengthDelimitedCodec` and `LinesCodec` cover most protocols.

Avoid:

```rust
let n = socket.read(&mut buf).await?;
let msg: Msg = serde_json::from_slice(&buf[..n])?; // half a message, or two
```

Prefer:

```rust
let mut frames = Framed::new(socket, LengthDelimitedCodec::new());
while let Some(frame) = frames.next().await {
    let msg: Msg = serde_json::from_slice(&frame?)?;
    handle(msg).await?;
}
```

### 2. Cap the frame length on anything that reads from the network.

A peer that sends a length prefix of 4 GB makes your buffer grow until the process dies. Set a maximum and close the connection when it is exceeded.

Prefer:

```rust
let codec = LengthDelimitedCodec::builder()
    .max_frame_length(8 * 1024 * 1024)
    .new_codec();
```

### 3. Build with `BytesMut`, share as `Bytes`.

`freeze()` and `split()` copy nothing, and cloning a `Bytes` bumps a counter. One caveat: a 10-byte slice kept in a cache keeps its whole 64 KB buffer alive. Use `Bytes::copy_from_slice` for small things you keep.

### 4. Flush a sink before you drop it.

`Framed` and `BufWriter` hold written data in memory. Dropping them without `flush()` or `close()` silently loses the tail of your output.

### 5. Bound stream concurrency with `buffer_unordered(n)` or `buffered(n)`.

Both keep at most `n` futures in flight and stop pulling from the source when full. Use `buffered` when output order must match input order.

### 6. Acknowledge a message only after you have handled it.

Ack first and a crash loses the message. Ack after and a crash redelivers it, so handlers must be safe to run twice. With `rdkafka` that means turning off `enable.auto.commit` and `enable.auto.offset.store`, then storing the offset after success.

Prefer:

```rust
let msg = consumer.recv().await?;
handle(&msg).await?;                         // idempotent
consumer.store_offset_from_message(&msg)?;   // only now
```

### 7. Process record batches as a stream. Do not collect the data set.

Arrow and Parquet readers yield batches of a few thousand rows. Collecting them into one `Vec` loads the whole file and throws away the reason to use a columnar format.

### 8. Write aggregations as a lazy query, not a hand loop.

Polars and DataFusion push filters down into the file scan, use every core and can spill past memory. A hand-written loop does none of that.

Prefer:

```rust
let top = LazyFrame::scan_parquet("events/*.parquet", Default::default())?
    .filter(col("status").eq(lit(500)))
    .group_by([col("route")])
    .agg([len().alias("errors")])
    .sort(["errors"], SortMultipleOptions::default().with_order_descending(true))
    .limit(10)
    .collect()?;
```

### 9. End a pipeline by dropping the sender.

A receiver loop ends cleanly when every sender is gone and `recv()` returns `None`. In-flight items are drained, which a hard abort would lose.

## Anti-patterns

- **One read equals one message.** Works locally, breaks when the network splits or merges packets. Fix: A codec.
- **`collect()` on a large stream.** Memory use equals the size of the input. Fix: Fold, write out or forward batch by batch.
- **Spawn per message.** No limit on concurrency, no backpressure to the broker. Fix: `buffer_unordered` or a semaphore sized to what downstream can take.
- **Blocking file IO inside a stream.** Stalls the runtime thread for every other task. Fix: `tokio::fs`, or `spawn_blocking` for Parquet decoding.
- **Upgrading Arrow, DataFusion or Polars casually.** They release often with breaking changes, and Arrow and Parquet versions must match. Fix: Pin them together and read the changelog.

## Decisions

- **Polars or DataFusion?** Polars for DataFrame work inside one program. DataFusion when you want SQL or are building a query engine into a service.
- **Parquet or Arrow IPC?** Parquet for data at rest: compressed and readable by everything. Arrow IPC for passing batches between processes with no decoding.
- **Kafka, NATS or RabbitMQ client?** `rdkafka`, `async-nats` and `lapin`. Each is the established client for its broker.
- **`async-stream` or `stream::unfold`?** `unfold` for a small state machine. The `stream!` macro when you want to write a loop with `yield`.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `tokio-stream` | use | Adapters that turn tokio channels and intervals into streams. |  |
| `bytes` | use | `Bytes` and `BytesMut`: cheap shared byte buffers. |  |
| `rdkafka` | use | Kafka producer and consumer. | Wraps the C library librdkafka. |
| `async-nats` | use | NATS client, including JetStream. |  |
| `lapin` | use | RabbitMQ client (AMQP 0-9-1). |  |
| `arrow` | use | Columnar arrays and record batches in memory. |  |
| `parquet` | use | Reads and writes Parquet files. | Keep on the same version line as `arrow`. |
| `polars` | use | DataFrames with lazy queries. |  |
| `datafusion` | use | Embeddable SQL query engine on Arrow. |  |
| `object_store` | use | One async API for S3, GCS, Azure and local files. |  |
| `async-stream` | alternative | Write a stream as a generator with `yield`. |  |
