# Utah Container Engine — API & Quick Migration Cheat Sheet

**Bare-Metal Speed. Zero Daemon. Maximum Isolation.**

> **Full documentation:** [README.md](README.md) · [Docs index](docs/README.md) · [Kids](docs/migration/for-kids.md) · [Non-technical](docs/migration/non-technical.md) · [Technical](docs/migration/technical.md)

## Docker-killer core features

| Feature | UCE implementation |
|---------|-------------------|
| Zero-daemon | `UtahEngineCore` — no `dockerd`; process-scoped runtime only |
| Direct-map filesystem | `DirectMapFilesystem` — host folders mapped into scope without overlay-fs |
| Namespace isolation | `unshare` + `chroot` on Linux; scoped-folder launch on Windows |
| Arch translation | `ArchTranslator` — QEMU wrapper when image arch ≠ host |
| Stateful snapshots | `UtahSnapshotManager` — restorable deployment metadata checkpoints |
| Vibe compiler | `UtahStudioEngine` — plain-language → runtime profiles |

### Low-level API

```python
from utah_engine_core import UtahEngineCore

core = UtahEngineCore()
pid = core.spawn_isolated_process(
    image_id="nginx:alpine",
    command=["echo", "hello"],
    environment={"MODE": "PRODUCTION"},
    storage_mounts={"./app_storage": "/var/www"},
)
```

### LumenRuntime API

```python
from lumen_core import LumenEngine

engine = LumenEngine(root_dir="./my_app")
stdout, stderr = engine.execute("python app.py", {"ENV": "prod"})
```

### Inertial Memory Module (IMM)

Automatic checkpoints every 5s (CRIU on Linux when installed, metadata fallback otherwise):

```python
from lumen_orchestrator import LumenOrchestrator

orch = LumenOrchestrator()
orch.deploy_with_placement("web", {"image": "nginx:alpine", "ports": ["8080:80"]})
orch.restore_profile("web", {"image": "nginx:alpine", "ports": ["8080:80"]})
```

### Neural-Network Scheduler (NNS)

Predictive node placement from CPU/RAM/thermal headroom:

```python
from neural_scheduler import NeuralScheduler

scheduler = NeuralScheduler.default_cluster()
decision = scheduler.predict_optimal_node({"memory_mb": 512, "cpu_weight": 0.4})
print(decision.node_id, decision.rationale)
```

### Binary Translation Layer (BTL)

```python
from binary_translation import BinaryTranslationLayer

btl = BinaryTranslationLayer()
cmd = btl.wrap_command("myapp:arm64", ["./app", "--serve"])
```

### Global Peer-to-Peer Mesh (GP2PM)

IMM checkpoints gossip to edge nodes automatically during deploy:

```python
from peer_mesh import build_default_mesh

mesh = build_default_mesh("local")
mesh.broadcast_state({"profile_name": "web", "mode": "criu", "region": "us-west"})
```

### Chrono-Debugger

```python
from chrono_debugger import ChronoDebugger

report = ChronoDebugger().analyze_runtime_log(error_log, code_path="app.py")
print(report)
```

## Why switch from Docker?

Traditional container engines use a massive background process (the daemon) that constantly consumes CPU and RAM, acting as a middleman for every file change and network request.

UCE completely removes the middleman. It parses your existing `docker-compose.yml` or JSON manifests and launches them directly into native OS sandboxes.

## The Migration (1-Minute Setup)

You do not need to rewrite your applications.

1. **Install the Engine:**

   ```bash
   pip install utah-engine
   ```

   Or run from source:

   ```bash
   cd utahcontainerengine
   py -m pip install -e .
   ```

2. **Launch your existing configuration:**

   ```bash
   py utah_cli.py start my_legacy_compose.json
   ```

The engine will automatically translate your environmental variables, map your network ports using the `UtahNetworkBridge`, and isolate your storage. Your app will run identically, but with lower RAM and CPU overhead because no daemon proxy sits in the data path.

## Network routing

UCE binds each host port from your manifest and relays traffic directly to your sandbox application with `asyncio`—no centralized network daemon.

```bash
# Standalone bridge (host 8080 -> sandbox 80)
py utah_network.py 8080 80
```

## Utah Container Studio (visual control)

Launch the zero-terminal graphical studio:

```bash
py utah_studio.py
```

### Utah Container Studio Prime (workspace + templates)

Multi-panel workspace vault, template library, and live vibe routing:

```bash
py utah_studio_prime.py
```

- **Workspace vault** — `projects.json` persists all projects across sessions
- **Template Library** — one-click instantiation from built-in and `projects/templates/*.json` stencils
- **Live vibe router** — profile preview updates as you type; **Morph Active Context** saves to vault

### Utah Container Studio Complete (telemetry edition)

Full zero-CLI enterprise dashboard with holographic telemetry:

```bash
py utah_studio_complete.py
```

- **Log streaming terminal** — live sandbox stdout/stderr in the console panel
- **Resource metrics matrix** — CPU/RAM gauges, sparkline, alert flash on pressure
- **Monitor target dropdown** — hooks any workspace project to the telemetry deck
- **Deployment timeline** — parse → resource → bridge → run events

Use the **Vibe Coding Canvas** to describe deployments in plain language, or import existing JSON manifests from the Project Manager.

## Verify installation

```bash
py -m unittest discover -v
py utah_cli.py start examples/web_app.json
```
