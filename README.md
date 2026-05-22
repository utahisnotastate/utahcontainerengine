# Utah Container Engine (UCE) / LumenRuntime

**Bare-metal speed. Zero daemon. Maximum isolation.**

The [Utah Container Engine](https://github.com/utahisnotastate/utahcontainerengine) is a drop-in replacement for Docker-style workflows—without `dockerd`, without overlay-fs tax, and without forcing everyone on your team to live in a terminal.

---

## Why migrate immediately?

Every day you stay on a traditional container daemon, you pay three hidden bills:

| Cost | Docker-style stack | Utah Container Engine |
|------|-------------------|------------------------|
| Background RAM/CPU | `dockerd` always running | **Zero daemon** — runtime exists only while your app runs |
| Disk I/O | Overlay filesystem layers | **Direct-map** — your app folder *is* the container folder |
| Operational risk | Daemon crash = nothing deploys | **Peer mesh + IMM** — state replicates; checkpoints resume after failure |
| Developer time | YAML, CLI, rebuild cycles | **Utah Container Studio** — vibe descriptions + one-click templates |

**You do not rewrite your apps.** Export or copy your existing Compose/JSON service definitions, run one command (or use the GUI), and UCE handles parsing, ports, storage, bridges, and isolation.

If your team is still paying for "reserved capacity" cloud instances sized for daemon overhead, migrating to UCE is an immediate margin and latency win—not a science project.

---

## Quick start (60 seconds)

```bash
git clone https://github.com/utahisnotastate/utahcontainerengine.git
cd utahcontainerengine
py -m pip install -e .

# CLI deploy
py utah_cli.py start examples/web_app.json

# Or visual studio (no terminal required)
py utah_studio_complete.py
```

Verify:

```bash
py -m unittest discover -v
```

---

## What you get

- **Utah Engine Core** — namespace isolation, direct-map volumes, optional QEMU cross-arch (`utah_engine_core.py`)
- **LumenRuntime** — scoped-folder execution API (`lumen_core.py`)
- **Inertial Memory (IMM)** — CRIU checkpoints on Linux, metadata fallback everywhere (`inertial_memory.py`)
- **Neural Scheduler (NNS)** — predictive placement by CPU/RAM/thermal headroom (`neural_scheduler.py`)
- **Async network bridge** — no proxy daemon (`utah_network.py`)
- **Global peer mesh** — gossip state between edge nodes (`peer_mesh.py`)
- **Chrono-Debugger** — error-driven patch suggestions (`chrono_debugger.py`)
- **Utah Container Studio** — Project Manager, Template Library, telemetry dashboard

---

## Documentation (pick your level)

| Audience | Guide |
|----------|--------|
| **Kids / first-time explorers** | [Migration for kids](docs/migration/for-kids.md) |
| **Managers / non-technical leads** | [Migration without jargon](docs/migration/non-technical.md) |
| **Engineers / DevOps** | [Technical migration guide](docs/migration/technical.md) |
| **Architecture deep dive** | [System overview](docs/architecture/overview.md) |
| **Day-one setup** | [Getting started](docs/getting-started.md) |

Legacy single-file reference: [README_MIGRATION.md](README_MIGRATION.md) (API cheat sheet).

---

## Repository layout

```
utahcontainerengine/
├── utah_cli.py              # Command-line launcher
├── utah_studio_complete.py  # Full GUI + telemetry
├── utah_engine_core.py      # Zero-daemon isolation core
├── lumen_orchestrator.py    # IMM + NNS + mesh orchestration
├── examples/                # Sample manifests
├── projects/templates/      # One-click template stencils
└── docs/                    # Migration & architecture guides
```

---

## Requirements

- Python 3.10+
- Windows, Linux, or macOS
- **Linux (recommended for production):** `unshare`, optional [CRIU](https://criu.org/) for live checkpoints, optional QEMU for cross-arch images

---

## License

MIT — see [LICENSE](LICENSE).

---

## Links

- **GitHub:** https://github.com/utahisnotastate/utahcontainerengine
- **Issues & contributions:** use GitHub Issues on the repo above

*Migrate now. Your apps stay the same; the middleman does not.*
