# Embedded and no_std

Embedded Rust is ownership applied to hardware. Each peripheral has one owner, every buffer has a fixed size, and state shared with an interrupt goes through a type that makes the race impossible.

## Principles

- **Drivers depend on traits, not chips.** A sensor driver written against `embedded-hal` runs unchanged on STM32, nRF, RP2040 and ESP32, and on a mock in tests.
- **No heap by default.** Size every buffer and queue at compile time. Running out then becomes a case you handle instead of fragmentation you debug.
- **Share through the scheduler's types.** Embassy channels and signals, RTIC resources or a `critical_section::Mutex`. Never `static mut`.
- **Make failure visible.** A panic that silently loops looks exactly like a hang in the field.

## Rules

### 1. Write drivers generic over `embedded-hal` traits.

The driver becomes portable and testable. Only the board crate should name a concrete chip type.

Avoid:

```rust
struct Tmp102 { i2c: stm32f4xx_hal::i2c::I2c<I2C1> }
```

Prefer:

```rust
struct Tmp102<I2C> { i2c: I2C }

impl<I2C: embedded_hal::i2c::I2c> Tmp102<I2C> {
    fn read_raw(&mut self) -> Result<i16, I2C::Error> {
        let mut buf = [0u8; 2];
        self.i2c.write_read(0x48, &[0x00], &mut buf)?;
        Ok(i16::from_be_bytes(buf) >> 4)
    }
}
```

### 2. Use `heapless` collections and decide what happens when they fill.

The capacity is in the type and `push` returns an error when full. That forces the question you must answer anyway: drop the oldest, drop the newest, or stop.

Prefer:

```rust
let mut samples: heapless::Vec<u16, 64> = heapless::Vec::new();
if samples.push(reading).is_err() {
    flush(&mut samples); // full: a decision, not a crash
}
```

### 3. Pass data between interrupts and tasks with a channel, signal or mutex type.

`static mut` has no protection, so an interrupt can fire in the middle of an update. The 2024 edition rejects references to it. `embassy-sync` types encode the critical section.

Avoid:

```rust
static mut LAST_PRESS: u32 = 0; // written in the ISR, read in main
```

Prefer:

```rust
static PRESSED: Signal<CriticalSectionRawMutex, Instant> = Signal::new();

// interrupt or task A
PRESSED.signal(Instant::now());
// task B
let at = PRESSED.wait().await;
```

### 4. Take the peripherals once and move each piece into the task that uses it.

`init()` gives you the only copy. `steal()` creates a second owner behind the compiler's back, and then two tasks drive the same pin.

### 5. Never busy-wait inside an async task.

Embassy runs all tasks on one executor. A spin loop stalls every other task. `Timer::after` yields, and lets the chip sleep.

Avoid:

```rust
loop { led.toggle(); cortex_m::asm::delay(8_000_000); }
```

Prefer:

```rust
loop {
    led.toggle();
    Timer::after_millis(500).await;
}
```

### 6. Log with `defmt` over RTT.

`defmt` sends an index and raw arguments, and the host does the formatting. Log calls cost bytes instead of kilobytes, and the strings never enter flash.

### 7. Link exactly one panic handler and choose its behaviour per profile.

Use `panic-probe` with `print-defmt` during development so you see the message. In production, reset through the watchdog or halt deliberately.

### 8. Go through the PAC for register access.

The generated API knows each field's width and position from the vendor's SVD file, so a wrong bit is a compile error. A `write_volatile` to a hex address has no such check.

### 9. Flash and debug with `probe-rs`.

Set it as the runner in `.cargo/config.toml` and `cargo run` flashes the chip and streams logs. `probe-run` and `cargo-embed` are being retired in its favour.

Prefer:

```ini
[target.thumbv7em-none-eabihf]
runner = "probe-rs run --chip STM32F411CEUx"
```

## Anti-patterns

- **`static mut` for shared state.** A data race between an interrupt and main that no test will catch. Fix: `Signal`, `Channel`, or `Mutex<RefCell<T>>` with `critical-section`.
- **`alloc::vec::Vec` in a long-running loop.** Fragmentation eventually fails an allocation after days of uptime. Fix: `heapless`, or a pool sized for the worst case.
- **A silent `loop {}` panic handler in the field.** A fault looks like a hang and leaves no evidence. Fix: Log, then reset.
- **Blocking delays in async tasks.** Every other task and timeout stalls. Fix: `Timer::after(...).await`.
- **Float math without checking for an FPU.** Software floats are slow and large on Cortex-M0. Fix: Fixed-point, or `libm` and `micromath` where needed.

## Decisions

- **Embassy or RTIC?** Embassy for most projects: async drivers, timers, networking and USB come with it. RTIC when you need hard real-time guarantees with priorities checked at compile time.
- **`heapless` or an allocator?** `heapless`. Add `embedded-alloc` only when sizes truly vary at run time and you have sized the heap.
- **Which HAL for my chip?** `embassy-stm32`, `embassy-nrf` and `embassy-rp` for those families. `esp-hal` for Espressif: its 1.x line has a stable core, and anything marked unstable needs an exact version pin.
- **Can I write Linux kernel code in Rust?** Yes, for drivers, within the kernel's own abstractions and toolchain rules. It is a separate world from crates.io: no std, no cargo dependencies.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `embedded-hal` | use | The 1.0 trait layer for GPIO, SPI, I2C and delays. | `embedded-hal-async` holds the async versions. |
| `embedded-io` | use | Byte stream traits that replaced the old serial traits. |  |
| `embassy-executor` | use | Async executor for microcontrollers. |  |
| `embassy-time` | use | Timers and delays. |  |
| `embassy-sync` | use | Channels, signals and mutexes that work with interrupts. |  |
| `embassy-net` | use | TCP/IP stack. `embassy-usb` covers USB devices. |  |
| `esp-hal` | use | HAL for Espressif chips. |  |
| `probe-rs` | use | Flashing, logging and debugging over a debug probe. |  |
| `defmt` | use | Deferred-formatting logging. `defmt-rtt` is the transport. |  |
| `panic-probe` | use | Panic handler that reports through the probe. |  |
| `heapless` | use | Fixed-capacity collections and queues. |  |
| `static_cell` | use | Statics initialised at run time, without `static mut`. |  |
| `critical-section` | use | A portable way to disable interrupts briefly. |  |
| `portable-atomic` | use | Atomics for chips without compare-and-swap. |  |
| `embedded-graphics` | use | 2D drawing for small displays. |  |
| `svd2rust` | use | Generates register access crates from vendor SVD files. |  |
| `rtic` | alternative | Real-time tasks with priorities checked at compile time. |  |
| `embedded-alloc` | alternative | A heap for `no_std` when you need one. |  |
| `probe-run` | AVOID | Older runner. | Replaced by `probe-rs run`. Same for `cargo-embed`. |
