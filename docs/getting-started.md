# Getting Started with Utah Container Engine

## 1. Clone and install

```bash
git clone https://github.com/utahisnotastate/utahcontainerengine.git
cd utahcontainerengine
python -m pip install -e .
```

On Windows, use `py` instead of `python` if needed.

## 2. First deployment (CLI)

```bash
python utah_cli.py start examples/web_app.json
```

Expected flow in logs:

1. `[NNS]` placement rationale  
2. Resource verification for port `8080`  
3. Sandbox launch  
4. `[IMM]` checkpoint ticks (every 5s)  
5. Network bridge if ports are mapped  

## 3. First deployment (GUI)

```bash
python utah_studio_complete.py
```

1. Select **Default_Web_Node** or import `examples/web_app.json`  
2. Press **Start Sandbox**  
3. Watch **Holographic Telemetry** (CPU/RAM) and console logs  

## 4. Templates

Under `projects/templates/`:

- `web_server.json` — nginx-style web  
- `postgres_db.json` — database  
- `redis_cache.json` — cache  

In Studio Prime/Complete, click **Instantiation** on a template card.

## 5. Run tests

```bash
python -m unittest discover -v
```

## 6. Optional: CRIU (Linux production)

```bash
sudo apt install criu
```

IMM will use `criu dump` / `criu restore` when available.

## Next steps

- [Technical migration](migration/technical.md)  
- [Architecture](architecture/overview.md)  
- [Main README](../README.md)
