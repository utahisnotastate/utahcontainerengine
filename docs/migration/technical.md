# Technical Migration Guide — Docker / Compose → Utah Container Engine

Target repository: [utahisnotastate/utahcontainerengine](https://github.com/utahisnotastate/utahcontainerengine)

---

## Why migrate immediately (engineering view)

1. **Daemon tax removed** — `UtahEngineCore` spawns isolated processes; no `dockerd` socket, no containerd shim chain.
2. **Storage path** — `DirectMapFilesystem` bind-mounts host paths into scope roots without overlay graph drivers.
3. **Network path** — `UtahNetworkBridge` uses `asyncio` TCP relay per manifest port mapping; no iptables userland proxy daemon.
4. **Stateful ops** — `InertialMemoryOrchestrator` + optional CRIU; metadata snapshots every 5s minimum.
5. **Scheduling** — `NeuralScheduler` scores nodes on live `psutil` telemetry and job history.
6. **Cross-arch** — `BinaryTranslationLayer` wraps QEMU user-mode when image arch ≠ host.
7. **Mesh** — `MeshNode.broadcast_state` replicates IMM payloads across `local://` or HTTP peers.

---

## Prerequisites

| Component | Version / notes |
|-----------|-----------------|
| Python | 3.10+ |
| pip | `pip install -e .` from repo root |
| Linux (prod) | `unshare`, `chroot`; optional `criu`, `qemu-user-static` |
| Windows (dev) | Scoped launch + Studio; namespaces via Linux VM/WSL2 for parity |

Dependencies (from `pyproject.toml`): `psutil`, `numpy`.

---

## Install

```bash
git clone https://github.com/utahisnotastate/utahcontainerengine.git
cd utahcontainerengine
python -m pip install -e .
```

Optional Linux packages:

```bash
# Debian/Ubuntu example
sudo apt install criu qemu-user-static
```

---

## Manifest translation

UCE accepts JSON with a top-level `services` object (Compose-compatible shape).

### Docker Compose export → UCE JSON

**Before (compose excerpt):**

```yaml
services:
  web_app:
    image: nginx:alpine
    ports:
      - "8080:80"
    environment:
      PRODUCTION: "TRUE"
    volumes:
      - ./data:/var/www
```

**After (`my_stack.json`):**

```json
{
  "services": {
    "web_app": {
      "image": "nginx:alpine",
      "ports": ["8080:80"],
      "environment": { "PRODUCTION": "TRUE" },
      "volumes": ["./data:/var/www"]
    }
  }
}
```

Internal translation (`UtahParser.translate_legacy_spec`) produces:

```json
{
  "engine_version": "1.0",
  "runtime_profiles": {
    "web_app": {
      "execution_binary": "nginx:alpine",
      "environment_matrix": { "PRODUCTION": "TRUE" },
      "network_allocations": { "8080": 80 },
      "storage_mounts": { "/abs/path/data": "/var/www" },
      "isolation_level": "maximum"
    }
  }
}
```

---

## Deployment surfaces

### 1. CLI (automation / CI)

```bash
python utah_cli.py start examples/web_app.json
```

Pipeline inside `UtahDeploymentController`:

1. `NeuralScheduler.predict_optimal_node`
2. `UtahResourceManager.verify_and_allocate` (ports + directories)
3. `UtahRuntimeSandbox.deploy_isolated_environment` → `UtahEngineCore.spawn_isolated_process`
4. `InertialMemoryOrchestrator.register` + optional `MeshNode.broadcast_state`
5. `UtahNetworkBridgeManager` if port mappings exist

### 2. Lumen orchestrator (full autonomic stack)

```python
from lumen_orchestrator import LumenOrchestrator

orch = LumenOrchestrator(on_log=print)
result = orch.deploy_with_placement("api", legacy_service_dict)
orch.restore_profile("api", legacy_service_dict)
```

### 3. Utah Container Studio (operator UI)

```bash
python utah_studio_complete.py
```

- Vault: `projects.json` (gitignored; use templates under `projects/templates/`)
- IMM checkpoints gossip via GP2PM
- Chrono-Debugger hooks stderr from sandboxes

---

## Cutover checklist

- [ ] Export Compose → JSON per environment
- [ ] Map host paths for `volumes` (UCE resolves relative paths to absolute)
- [ ] Confirm host ports free (`UtahResourceManager._verify_network_ports`)
- [ ] Pilot deploy with `utah_cli.py start`
- [ ] Compare RSS/CPU vs Docker (`ps`, `psutil`, or Studio telemetry)
- [ ] Enable CRIU on Linux stateful services
- [ ] Register mesh peers in `.uce/mesh_registry.json` (auto-created) or HTTP endpoints
- [ ] Disable `dockerd` on pilot node after soak period
- [ ] Run `python -m unittest discover -v` in CI

---

## API reference (core modules)

| Module | Entry point |
|--------|-------------|
| `utah_parser.py` | `UtahParser.translate_legacy_spec` |
| `utah_engine_core.py` | `UtahEngineCore.spawn_isolated_process` |
| `utah_deploy.py` | `UtahDeploymentController.deploy_profile` |
| `inertial_memory.py` | `InertialMemoryOrchestrator` |
| `neural_scheduler.py` | `NeuralScheduler.predict_optimal_node` |
| `binary_translation.py` | `BinaryTranslationLayer.wrap_command` |
| `peer_mesh.py` | `MeshNode.broadcast_state` |
| `chrono_debugger.py` | `ChronoDebugger.analyze_runtime_log` |
| `utah_network.py` | `run_bridges_for_spec` |

---

## Platform matrix

| Feature | Linux | Windows |
|---------|-------|---------|
| Namespace + chroot | Yes (`unshare`) | Scoped folder launch |
| CRIU IMM | Yes | Metadata only |
| QEMU BTL | Yes | Yes (if QEMU installed) |
| Studio GUI | Yes | Yes |
| cgroups v2 limits | Best-effort | No |

---

## Troubleshooting

| Symptom | Action |
|---------|--------|
| Port in use | Change host port in manifest or stop conflicting process |
| CRIU dump fails | Fall back to metadata IMM; check `criu` caps |
| ARM image on x86 | Install `qemu-aarch64`; verify BTL log line |
| Empty Studio project list | Press Refresh; import JSON; compile vibe |
| Mesh not replicating | Check peer `endpoint` (`local://id` or `http://host:port/gossip`) |

---

## Testing

```bash
python -m unittest discover -v
```

Key suites: `test_utah_core`, `test_utah_resources`, `test_utah_network`, `test_inertial_memory`, `test_neural_scheduler`, `test_peer_mesh`, `test_chrono_debugger`, `test_studio_topology`.

---

## Further reading

- [Architecture overview](../architecture/overview.md)
- [Getting started](../getting-started.md)
- [README API cheat sheet](../../README_MIGRATION.md)

[Back to docs index](../README.md)
