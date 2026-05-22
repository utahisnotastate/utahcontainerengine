# Contributing

Thank you for improving [Utah Container Engine](https://github.com/utahisnotastate/utahcontainerengine).

## Development setup

```bash
git clone https://github.com/utahisnotastate/utahcontainerengine.git
cd utahcontainerengine
python -m pip install -e .
python -m unittest discover -v
```

## Guidelines

- Keep changes focused; match existing module style.  
- Add or update tests for behavior changes.  
- Update docs in `docs/` when user-facing behavior changes.  
- Do not commit `.uce/`, `projects.json`, or secrets (see `.gitignore`).

## Pull requests

1. Fork the repository  
2. Create a branch  
3. Ensure tests pass  
4. Open a PR against `main` with a clear description  

Issues: https://github.com/utahisnotastate/utahcontainerengine/issues
