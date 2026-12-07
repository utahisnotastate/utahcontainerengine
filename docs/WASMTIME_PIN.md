# Wasmtime pin (Golden Master Dec 2026)

UCE currently ships a Python zero-daemon isolation stack. When WASI plugins are wired (via `utah-wasi-world-gate`), host dependencies **must** pin:

```text
wasmtime >= 51.0.1
```

Released **2026-12-04**. Do **not** use `51.0.0`.

## Why

v51.0.1 closed 18 security advisories after Cranelift CVSS 9.9 escapes in the 50.x line, including missing Spectre guards on bulk memory ops and component-model async host aborts.

## Workload split (target architecture)

| Workload | Runtime |
|----------|---------|
| Stateless AI tool plugins / event handlers | Wasmtime ≥51.0.1 + WASI 0.3 WIT |
| Ephemeral untrusted Python acceptance tests | Firecracker microVM |
| Long-lived tenant services / GPU | Cloud Hypervisor v55.0 / Asterinas 0.19.0 |

Enforce `cargo audit` in any Rust host crate that embeds Wasmtime.
