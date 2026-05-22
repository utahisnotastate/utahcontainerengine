# Architecture Overview

## Design principles

1. **Zero daemon** — no always-on supervisor; lifecycle tied to workload PIDs.  
2. **Direct-map I/O** — host directories mapped into per-scope roots under `.uce/scopes/`.  
3. **Composable modules** — parser, resources, runtime, network, telemetry, IMM, NNS, BTL, mesh, debugger.  
4. **GUI optional** — full parity via CLI and Python APIs.

## Layer diagram

```
┌─────────────────────────────────────────────────────────────┐
│  Utah Container Studio (tkinter)                            │
│  studio.py · studio_prime.py · studio_complete.py           │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│  LumenOrchestrator / UtahDeploymentController               │
│  NNS → Resources → Runtime → IMM → Mesh → Network bridges   │
└───────────────────────────┬─────────────────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
  UtahParser        UtahEngineCore      UtahNetworkBridge
  UtahResources     UtahIsolation       (asyncio relay)
  ChronoDebugger    BinaryTranslation
                    InertialMemory
                    PeerMesh
```

## Deploy sequence

1. **Parse** — legacy JSON → `runtime_profiles`  
2. **Schedule** — `NeuralScheduler.predict_optimal_node`  
3. **Allocate** — ports + storage directories  
4. **Spawn** — `UtahEngineCore.spawn_isolated_process`  
5. **Checkpoint** — IMM thread (CRIU or metadata)  
6. **Replicate** — GP2PM gossip on snapshot events  
7. **Bridge** — host ports → sandbox ports (background asyncio thread)  
8. **Observe** — telemetry poll + Chrono on stderr  

## State on disk (gitignored)

| Path | Purpose |
|------|---------|
| `.uce/scopes/` | Per-image scope roots |
| `.uce_imm/` | CRIU / checkpoint metadata |
| `.uce_snapshots/` | Resume JSON |
| `projects.json` | Studio workspace vault |
| `.uce/mesh_registry.json` | Peer registry |

## Extension points

- HTTP mesh peers for multi-region IMM sync  
- Remote NNS nodes via gRPC (stubbed as simulated telemetry today)  
- TensorFlow Lite hook in NNS (heuristic scoring today)  
- CRIU freeze-frame on Linux for true process resume  

[Back to docs index](../README.md)
