# TERAG workflow

TERAG retrieves a small, task-specific context pack using three signals:

1. Source-symbol and documentation relevance.
2. Capability ownership from `modules.yaml`.
3. Import/dependency neighbors from the generated code graph.

It runs locally with Python's standard library and sends no source code to an
external service.

## Use

Rebuild after structural changes:

```bash
./terag build
```

Retrieve context before an AI task:

```bash
./terag query "add severity filtering to issues" --budget 2500
```

Save a context pack for a tool that accepts file input:

```bash
./terag query "restyle the project sidebar" --output /tmp/mission-control-context.md
```

The query command automatically builds the index when it is missing. Generated
graphs and indexes remain ignored by Git.

## AI integration

Compatible repository agents read `AGENTS.md` and should run TERAG before code
changes. For other tools, add this instruction to the tool's project prompt:

```text
Before editing, run `./terag query "<task>" --budget 2500`; inspect the returned
files and their direct tests, then rebuild with `./terag build` after structural
changes.
```

This implementation is deterministic hybrid retrieval. It avoids embedding
costs and works offline; a vector-embedding scorer can be added later without
changing the chunk or context-pack format.
