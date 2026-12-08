# Upstream v0.1.2 status

Checked 2026-12-08 Asia/Shanghai.

- Annotated tag: `v0.1.2`
- Annotated tag object: `df3b3fa4a933b2f331f871b6f952dc1228530f62`
- Target commit: `12ef20c7bf41b080c575b66813ca70712aa25d3d`
- Source disclosure: `Cargo.toml`, `build.rs`, `src/lib.rs`, `src/ffi.rs`, `src/types.rs`, `src/error.rs`, `include/liutls.h`, Rust examples and WebSocket demo.
- Native artifacts: four platform libraries under `libs/`, with SHA-256 inventory in `libs/SHA256SUMS.txt`.
- Wheels: four `liutls-0.1.2` platform wheels.

## Interpretation

`v0.1.2` is a substantive upstream source disclosure. The Rust files are an SDK and C-ABI dynamic loader around precompiled native libraries; the native TLS/HTTP2/HTTP3 engine remains represented by those platform libraries. The old `0.1.0` Python wrapper baseline and the independent `source-reconstruction` implementation remain separate evidence objects.

## Repository transition

The fork `main` is synchronized to the upstream `v0.1.2` target commit. `source-reconstruction` remains the historical reconstruction branch and is not rebased onto the new upstream source. GitHub Actions workflow `Reconstruction checks` was disabled on the repository on this date to stop hosted CI consumption; local gates remain the maintenance baseline.
