# Networking, parsing and cryptography

Every byte from the wire is hostile until it has been bounded, parsed and turned into a type. And never write your own cryptography.

## Principles

- **Parse at the edge, into domain types.** Wire structs carry offsets, tags and version bytes. Convert once and keep those details out of your logic.
- **Borrow from the input.** A parser that returns `&str` slices of its input allocates nothing. Copy only what you keep.
- **One TLS stack, one crypto provider.** Mixing rustls with OpenSSL, or two providers, doubles the build and the attack surface.
- **Secrets get special handling.** Compare them in constant time, wipe them on drop, and keep them out of `Debug` output.

## Rules

### 1. Check every length from the peer against a maximum before allocating.

The peer picks the number. Several QUIC advisories in 2026 were unbounded buffering from exactly this.

Avoid:

```rust
let len = u32::from_be_bytes(header) as usize;
let mut body = vec![0u8; len]; // peer chooses how much you allocate
```

Prefer:

```rust
const MAX_FRAME: usize = 1 << 20;

let len = u32::from_be_bytes(header) as usize;
if len > MAX_FRAME { return Err(ProtoError::FrameTooLarge(len)); }
let mut body = vec![0u8; len];
```

### 2. Read fixed-layout structs from bytes with `zerocopy`, never a pointer cast.

A pointer cast skips the alignment, size and padding checks, so short or misaligned input is undefined behaviour. `zerocopy` proves those at compile time and returns an error on short input.

Avoid:

```rust
let hdr = unsafe { &*(buf.as_ptr() as *const Header) };
```

Prefer:

```rust
#[derive(FromBytes, KnownLayout, Immutable)]
#[repr(C)]
struct Header { kind: u8, flags: u8, len: U16<BigEndian> }

let (hdr, rest) = Header::ref_from_prefix(buf).map_err(|_| ProtoError::Short)?;
```

### 3. Use rustls for TLS, with the default `aws-lc-rs` provider.

rustls is memory-safe, drops obsolete protocol versions and is what reqwest, hyper and quinn use. `aws-lc-rs` needs a C compiler to build. Fall back to `ring` only if that fails on your target, and to `native-tls` only when policy requires the operating system's TLS.

### 4. Never disable certificate verification to make something work.

With verification off, anyone on the network path can be your server. For tests, add your test CA to the root store. Grep for `danger` in review.

### 5. Hash passwords with Argon2id and a random salt per password.

SHA-256 is built to be fast, so a GPU tries billions of guesses per second. Argon2id is built to be slow and memory-hungry. Run it in `spawn_blocking`: it takes tens of milliseconds on purpose.

Prefer:

```rust
use argon2::{Argon2, PasswordHasher, PasswordVerifier, password_hash::{SaltString, PasswordHash}};

let salt = SaltString::generate(&mut OsRng);
let hash = Argon2::default().hash_password(password, &salt)?.to_string();

let parsed = PasswordHash::new(&hash)?;
Argon2::default().verify_password(password, &parsed)?;
```

### 6. Compare secrets in constant time.

`==` stops at the first byte that differs, so response time tells an attacker how many leading bytes were right.

Avoid:

```rust
if provided_token == expected_token { /* ... */ }
```

Prefer:

```rust
use subtle::ConstantTimeEq;

if provided_token.ct_eq(expected_token).into() { /* ... */ }
```

### 7. Wrap secrets so they are wiped on drop and never printed.

Freed memory keeps its contents, and a derived `Debug` will happily write a key into your logs. `secrecy::SecretString` zeroes on drop and prints `[REDACTED]`.

### 8. Use an AEAD and never reuse a nonce with the same key.

`aes-gcm` and `chacha20poly1305` give you encryption and tamper detection together. Reusing a nonce with either one breaks both. Generate nonces randomly or from a counter you persist.

### 9. Write parsers with combinators, and fuzz them.

Hand-rolled index arithmetic over bytes is where the panics and overflows live. `winnow` handles text and binary input with no copying. A parser of untrusted input should have a `cargo fuzz` target.

## Anti-patterns

- **Rolling your own crypto.** It passes every test you can think of and fails against an attacker. Fix: RustCrypto crates, `aws-lc-rs`, rustls.
- **Fast hashes for passwords.** MD5 and SHA-2 are brute-forced at billions per second. Fix: `argon2`.
- **`danger_accept_invalid_certs(true)`.** Removes the whole point of TLS. Fix: Trust the right CA.
- **Trusting `Content-Length` or any length prefix.** Memory exhaustion in one packet. Fix: A maximum, checked first.
- **Logging request bodies and headers wholesale.** Tokens and passwords end up in your log store. Fix: Log chosen fields. Wrap secrets in `secrecy`.

## Decisions

- **Which parser library?** `winnow` by default. `chumsky` when you need error recovery and good messages, as in a language. `pest` if you want the grammar in its own file. `logos` for the lexer. `nom` has had no release since January 2025.
- **`zerocopy`, `bytemuck` or `binrw`?** `zerocopy` for fixed layouts you read in place. `binrw` for formats with magic numbers, offsets and conditionals. `bytemuck` for simple plain-data casts, common in graphics.
- **QUIC, or peer-to-peer?** `quinn` for plain QUIC between hosts you can address. `iroh` when peers sit behind NAT and you dial them by public key. `libp2p` when you need its protocol ecosystem.
- **rustls or native-tls?** rustls. It can still use the operating system's trust store through `rustls-platform-verifier`.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `rustls` | use | TLS in pure Rust. |  |
| `aws-lc-rs` | use | Crypto provider for rustls, with post-quantum key exchange. |  |
| `quinn` | use | QUIC transport. |  |
| `argon2` | use | Password hashing. |  |
| `sha2` | use | SHA-256 and SHA-512. `blake3` when you want speed and control both ends. |  |
| `chacha20poly1305` | use | Authenticated encryption. `aes-gcm` is the alternative. |  |
| `subtle` | use | Constant-time comparison. |  |
| `zeroize` | use | Wipes memory on drop. |  |
| `secrecy` | use | Secret wrapper types that redact themselves. |  |
| `winnow` | use | Parser combinators for text and binary. |  |
| `logos` | use | Fast lexer derived from an enum. |  |
| `zerocopy` | use | Checked casts between bytes and structs. |  |
| `ring` | alternative | Fallback crypto provider. | No release since March 2025. |
| `iroh` | alternative | Peer-to-peer connections dialled by public key, with hole punching. |  |
| `libp2p` | alternative | Modular peer-to-peer stack. |  |
| `chumsky` | alternative | Parser combinators with error recovery. |  |
| `pest` | alternative | PEG parser generated from a grammar file. |  |
| `binrw` | alternative | Declarative reading and writing of binary formats. |  |
| `native-tls` | niche | TLS through the operating system's stack. |  |
| `h3` | niche | HTTP/3 on top of quinn. | Still labelled experimental. |
| `hickory-resolver` | niche | DNS resolver in pure Rust. |  |
| `nom` | niche | The older combinator library `winnow` forked from. | Development has slowed. |
