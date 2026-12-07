# Security Policy

## Wasm / plugin hosts

If this repository (or a sibling) embeds Wasmtime for WASI plugins, pin **wasmtime >= 51.0.1**. See [docs/WASMTIME_PIN.md](docs/WASMTIME_PIN.md).

## Isolation

- Prefer scrubbed environments for untrusted workloads.
- Do not expose studio / CLI control planes on public unauthenticated tunnels.
- Prefer Tailscale or loopback for operator endpoints.

Report vulnerabilities privately to the repository owner.
