# Project Intelligence Map

This directory contains Mission Control's deterministic architecture inventory.
It records what the repository does today; it does not change runtime behavior.

The `.yaml` metadata files intentionally use JSON syntax. JSON is valid YAML, and
this keeps the Phase 1 tooling dependency-free.

## Regenerate

From the repository root:

```bash
python3 project-intelligence/scripts/build_graph.py .
python3 project-intelligence/scripts/validate_architecture.py .
./terag build
```

The TypeScript scanner uses the TypeScript Compiler API installed under
`frontend/node_modules`. Run `npm install` in `frontend/` first when dependencies
are not present.

Generated graph and TERAG index files are ignored and reproducible. Use
`./terag query "<task>" --budget 2500` to retrieve a compact AI context pack.
