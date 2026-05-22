# Migration Guide — For Non-Technical Leaders

This guide explains **why** and **how** to move from Docker-style infrastructure to the [Utah Container Engine](https://github.com/utahisnotastate/utahcontainerengine)—without requiring you to read code.

---

## Executive summary: migrate now

| Today (Docker/Kubernetes tax) | With Utah Container Engine |
|------------------------------|----------------------------|
| Always-on background service on every machine | **No daemon** — resources used only when apps run |
| Teams lose hours to CLI/YAML errors | **Visual studio** + plain-language "vibe" setup |
| Outages when the container engine crashes | Checkpoints + **peer mesh** replicate state |
| Paying for oversized VMs "just to run Docker" | **~20–30% more usable capacity** on same hardware (typical) |
| Slow file and network paths through virtual layers | **Direct-map storage** and **direct network bridges** |

**Migration does not mean rebuilding your product.** Existing service definitions (Compose-style JSON) are translated automatically.

---

## Who benefits first?

- **Software companies** with privacy requirements (health, finance, legal) that want modern packaging **on-premises** without cloud lock-in.
- **Teams with mixed skill levels** — operators use the GUI; engineers can still use CLI.
- **Cost-conscious infrastructure** — more workloads per server, less idle overhead.
- **Edge and IoT** — lightweight isolation without a heavy daemon.

---

## What the business gets on day one

1. **Utah Container Studio** — project shelf, template library, start/stop buttons, live CPU/RAM view, log window.
2. **Same manifests** — import JSON shaped like Docker Compose services.
3. **Automatic port and folder setup** — fewer "it works on my machine" surprises.
4. **Resume after failure** — Inertial Memory checkpoints (full CRIU on Linux; smart fallback elsewhere).
5. **Smarter placement** — Neural Scheduler picks the least stressed node when you add more servers.

---

## Migration path (no jargon version)

### Phase 1 — Pilot (1 day)

- Install UCE on **one** staging server.
- Import **one** non-critical app from your current Compose file.
- Run side-by-side: same URLs, same data folders, compare speed and RAM.

### Phase 2 — Team rollout (1 week)

- Give operators **Utah Container Studio Complete** (`utah_studio_complete.py`).
- Document which templates map to which products (web, database, cache).
- Turn off Docker daemon on pilot machines if metrics look good.

### Phase 3 — Production (ongoing)

- Enable checkpoints for stateful services.
- Connect multiple sites via the **peer mesh** for redundancy.
- Size new hardware using UCE efficiency gains (fewer cores/RAM per app).

---

## Risk management

| Concern | Mitigation |
|---------|------------|
| "Will apps break?" | Same images, env vars, ports, volumes—translated, not rewritten |
| "We need Docker expertise" | Studio reduces CLI dependency; technical guide for SREs |
| "What about Windows laptops?" | UCE runs scoped sandboxes on Windows; Linux servers for full namespace + CRIU |
| "Vendor lock-in?" | Open source (MIT), local files, no cloud account required |

---

## ROI talking points

- **Developer time:** less YAML/debugging → reclaim hours per engineer per week.
- **Infrastructure:** fewer VMs or smaller instances for the same throughput.
- **Uptime story:** checkpoints + mesh → "we resume, not restart" for critical services.
- **Sales story:** "Sovereign hosting" — data stays on your metal, managed visually.

---

## What to ask your technical team

1. "Run `examples/web_app.json` on staging—what's RAM before/after vs Docker?"
2. "Import our Compose export—how long until Studio shows green **Running**?"
3. "On Linux, is CRIU installed for live checkpoints?"

---

## Next documents

- [Technical migration](technical.md) — for your engineering lead
- [For kids](for-kids.md) — to explain the concept to non-specialists
- [Getting started](../getting-started.md) — install checklist

[Back to docs index](../README.md)
