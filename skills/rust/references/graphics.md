# Graphics, 3D and games

Pick the highest layer that fits: Bevy for a game, wgpu for your own renderer. Then keep three clocks apart: the render frame, the fixed simulation step and the audio callback.

## Principles

- **Start at the highest layer that fits.** Bevy gives you a renderer, assets, input and audio. Drop to wgpu when you need control Bevy does not offer.
- **Data layout is the design.** Small components and systems that sweep over them are both faster and easier to change than deep object graphs.
- **One math crate per project.** Use `glam` and convert at the edges. Two vector types in one code path means bugs at every seam.
- **Upgrade on purpose.** Bevy and wgpu break their APIs several times a year. Pin the version and read the migration guide.

## Rules

### 1. Write Bevy systems as plain functions with typed parameters.

From `Query` and `Res` types Bevy knows what each system reads and writes, and runs the ones that do not conflict in parallel. A system that takes `&mut World` blocks all others.

Avoid:

```rust
fn movement(world: &mut World) { /* everything else waits */ }
```

Prefer:

```rust
fn movement(time: Res<Time>, mut q: Query<(&mut Transform, &Velocity)>) {
    for (mut transform, velocity) in &mut q {
        transform.translation += velocity.0 * time.delta_secs();
    }
}
```

### 2. Run physics and gameplay in `FixedUpdate`.

A fixed step gives the same result at any frame rate and keeps physics stable. Avian and Rapier both expect it.

Prefer:

```rust
App::new()
    .add_plugins(DefaultPlugins)
    .add_systems(FixedUpdate, (apply_forces, integrate).chain())
    .add_systems(Update, (read_input, animate_sprites))
    .run();
```

### 3. Keep components small and query only what you need.

A `Player` struct with forty fields makes every system that touches the player conflict with every other one. `Health`, `Velocity` and `Inventory` as separate components can be processed independently, and pack tightly in memory.

### 4. Give GPU-facing structs `#[repr(C)]` and the padding WGSL expects.

Rust may reorder fields, and WGSL aligns a `vec3` to 16 bytes. A mismatch compiles fine and draws garbage. `bytemuck` checks the cast, and `encase` works out the padding for you.

Prefer:

```rust
#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable)]
struct CameraUniform {
    view_proj: [[f32; 4]; 4],
    position: [f32; 3],
    _pad: f32, // vec3 is padded to 16 bytes in WGSL
}
```

### 5. Create pipelines, layouts and long-lived buffers once.

Building a render pipeline compiles shaders and can take milliseconds. Doing it every frame is the most common cause of slow wgpu code. Update buffer contents, not the buffers.

### 6. Handle a stale surface in the render loop.

Resizing or minimising the window makes the surface outdated. That is a normal event: reconfigure and try the next frame. A panic there crashes the app when the user drags a corner.

### 7. With winit, implement `ApplicationHandler` and create the window in `resumed()`.

Mobile platforms only allow a window to exist after that event, and it is the supported place on desktop too. The old closure-based `run` is gone.

### 8. Load assets in the background.

Decoding a 4K texture inside the frame drops frames. Bevy's `AssetServer` returns a handle at once and loads on another thread.

### 9. Never allocate, lock or do IO in the audio callback.

It runs on a real-time thread with a deadline of a few milliseconds. Any stall is an audible click. Decode ahead of time and pass samples through a lock-free ring buffer.

### 10. Test game logic headless.

Most rules need no window. Build an `App` with `MinimalPlugins`, run a few updates and assert on the world. It runs in CI with no GPU.

Prefer:

```rust
let mut app = App::new();
app.add_plugins(MinimalPlugins).add_systems(Update, apply_damage);
let id = app.world_mut().spawn((Health(10), Poisoned)).id();
app.update();
assert_eq!(app.world().get::<Health>(id).unwrap().0, 9);
```

## Anti-patterns

- **Simulation on the frame delta.** Behaviour changes with frame rate and physics explodes on a slow frame. Fix: A fixed step.
- **`.chain()` on every system.** You have turned a parallel schedule into a single thread. Fix: Order only where data really flows.
- **Object-oriented entity hierarchies.** `Rc<RefCell<GameObject>>` trees fight the borrow checker and the cache. Fix: An ECS, or plain arrays indexed by ID.
- **Rebuilding GPU resources each frame.** Frame time spikes and driver stalls. Fix: Create once, update contents.
- **Mixing `glam` and `nalgebra` in hot code.** Conversion noise and subtle convention mismatches. Fix: One crate, converted at the boundary.

## Decisions

- **Bevy or wgpu directly?** Bevy for games and interactive tools. wgpu with winit when you are writing your own renderer, or the app is not shaped like entities and systems.
- **Other engines?** `macroquad` for small 2D games and jams. `fyrox` if you want a scene editor and a more traditional engine. `ggez` for simple 2D.
- **glam or nalgebra?** `glam` for games and rendering. `nalgebra` for general linear algebra: solvers, decompositions, robotics.
- **Avian or Rapier?** Avian inside Bevy, because it is built on Bevy's ECS. Rapier outside Bevy or when you need its bindings to other languages.
- **WGSL or Rust shaders?** WGSL. `rust-gpu` is active but still a specialist tool.
- **rodio, kira or cpal?** `rodio` to play sounds. `kira` for game audio with tweens and spatial mixing. `cpal` only when you write your own mixer.

## Crates

Verdicts date from December 2026. Run `scripts/rust.py crate <name>` before adding one.

| Crate | Verdict | For | Note |
|---|---|---|---|
| `bevy` | use | ECS game engine with rendering, assets, input and audio. | Breaking release roughly every three to four months. |
| `wgpu` | use | Portable GPU API over Vulkan, Metal, DX12 and WebGPU. | Major versions change the API. Pin it. |
| `winit` | use | Windows and input events. |  |
| `glam` | use | Fast vector, matrix and quaternion math. |  |
| `avian3d` | use | Physics built on Bevy's ECS. `avian2d` for 2D. |  |
| `rapier3d` | use | Standalone physics engine. `bevy_rapier3d` is its Bevy plugin. |  |
| `bytemuck` | use | Safe casts from structs to bytes for GPU buffers. |  |
| `naga` | use | Shader translation and validation, used inside wgpu. |  |
| `egui` | use | Immediate-mode UI for editors and debug overlays. |  |
| `gltf` | use | Loads glTF scenes and models. |  |
| `image` | use | Decodes and encodes image formats. |  |
| `rodio` | use | Audio playback and simple mixing. |  |
| `nalgebra` | alternative | General linear algebra. |  |
| `encase` | alternative | Computes WGSL-compatible layouts for uniforms. |  |
| `kira` | alternative | Game audio: tweens, clocks, spatial sound. |  |
| `macroquad` | alternative | Simple cross-platform 2D game library. |  |
| `fyrox` | alternative | Game engine with a scene editor. |  |
| `cpal` | niche | Low-level audio device access. |  |
| `spirv-builder` | niche | Builds shaders written in Rust with rust-gpu. |  |
