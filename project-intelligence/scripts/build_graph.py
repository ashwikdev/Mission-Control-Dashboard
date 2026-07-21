#!/usr/bin/env python3
"""Build Mission Control's deterministic Project Intelligence Map."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_json(command: list[str], cwd: Path) -> dict[str, Any]:
    result = subprocess.run(command, cwd=cwd, check=True, text=True, capture_output=True)
    return json.loads(result.stdout)


def path_matches(candidate: str, configured: str) -> bool:
    return candidate == configured or candidate.startswith(configured.rstrip("/") + "/")


def canonical_path(value: str) -> str:
    value = value.split("?")[0]
    if value.startswith("/api/"):
        value = value[4:]
    return re.sub(r"\{[^}]+\}", "{}", value)


def deduplicate_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for node in nodes:
        if node["id"] not in merged:
            merged[node["id"]] = dict(node)
        else:
            for key, value in node.items():
                if key not in merged[node["id"]] or merged[node["id"]][key] in (None, ""):
                    merged[node["id"]][key] = value
    return sorted(merged.values(), key=lambda item: item["id"])


def deduplicate_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for edge in edges:
        key = json.dumps(edge, sort_keys=True)
        if key not in seen:
            seen.add(key)
            result.append(edge)
    return sorted(result, key=lambda item: (item["from"], item["type"], item["to"]))


def mermaid_id(value: str) -> str:
    return "n_" + re.sub(r"[^A-Za-z0-9_]", "_", value)


def mermaid_label(node: dict[str, Any]) -> str:
    if node["type"] in {"api_route", "api_request"}:
        return f'{node.get("method", "")} {node.get("path", "")}'
    return str(node.get("name") or node.get("path") or node.get("file") or node["id"])


def build(root: Path) -> dict[str, Any]:
    intelligence = root / "project-intelligence"
    scripts = intelligence / "scripts"
    generated = intelligence / "generated"
    generated.mkdir(parents=True, exist_ok=True)

    python_scan = run_json([sys.executable, str(scripts / "scan_python.py"), str(root)], root)
    typescript_scan = run_json(["node", str(scripts / "scan_typescript.ts"), str(root)], root)
    sql_scan = run_json([sys.executable, str(scripts / "scan_sql.py"), str(root)], root)
    modules = load_json(intelligence / "modules.yaml")["modules"]

    nodes = [*python_scan["nodes"], *typescript_scan["nodes"], *sql_scan["nodes"]]
    edges = [*python_scan["edges"], *typescript_scan["edges"], *sql_scan["edges"]]
    defined_tables = set(sql_scan["inventory"])
    for node in nodes:
        if node.get("type") == "database_table" and node.get("name") not in defined_tables:
            node["type"] = "sql_relation_reference"

    for module_name, details in modules.items():
        module_id = f"module:{module_name}"
        nodes.append({"id": module_id, "type": "module", "name": module_name, "capabilities": details["capabilities"]})
        for node in list(nodes):
            file = node.get("file")
            if node.get("type") == "file" and file and any(path_matches(file, item) for item in details["paths"]):
                edges.append({"from": node["id"], "to": module_id, "type": "BELONGS_TO"})

    backend_routes = [node for node in nodes if node.get("type") == "api_route"]
    client_requests = [node for node in nodes if node.get("type") == "api_request"]
    for request in client_requests:
        request_shape = canonical_path(request["path"])
        for route in backend_routes:
            if request.get("method") == route.get("method") and request_shape == canonical_path(route["path"]):
                edges.append({"from": request["id"], "to": route["id"], "type": "HANDLED_BY"})

    nodes = deduplicate_nodes(nodes)
    edges = deduplicate_edges(edges)
    node_ids = {node["id"] for node in nodes}
    dangling = sorted({edge["to"] for edge in edges if edge["to"] not in node_ids})
    for target in dangling:
        kind, _, name = target.partition(":")
        nodes.append({"id": target, "type": "symbol_reference", "reference_kind": kind, "name": name})
    nodes = deduplicate_nodes(nodes)

    graph = {
        "schema_version": 1,
        "generator": "project-intelligence/scripts/build_graph.py",
        "root": ".",
        "nodes": nodes,
        "edges": edges,
        "scan_errors": [*python_scan["errors"], *typescript_scan["errors"], *sql_scan["errors"]],
    }
    (generated / "code-graph.json").write_text(json.dumps(graph, indent=2) + "\n", encoding="utf-8")

    symbols = sorted([*python_scan["symbols"], *typescript_scan["symbols"]], key=lambda item: (item["file"], item.get("line") or 0))
    (generated / "symbols.json").write_text(json.dumps({"symbols": symbols}, indent=2) + "\n", encoding="utf-8")

    backend_route_records = sorted(
        [{key: node.get(key) for key in ("method", "path", "file", "line", "id")} for node in backend_routes],
        key=lambda item: (item["path"] or "", item["method"] or ""),
    )
    matched_requests = {edge["from"] for edge in edges if edge["type"] == "HANDLED_BY" and edge["from"].startswith("client_api:")}
    routes = {
        "backend": backend_route_records,
        "frontend": typescript_scan["frontend_routes"],
        "client_requests": typescript_scan["api_requests"],
        "unmatched_client_requests": [node for node in client_requests if node["id"] not in matched_requests],
    }
    (generated / "routes.json").write_text(json.dumps(routes, indent=2) + "\n", encoding="utf-8")

    renders = [edge for edge in edges if edge["type"] == "RENDERS"]
    component_tree = {"routes": typescript_scan["frontend_routes"], "renders": renders}
    (generated / "component-tree.json").write_text(json.dumps(component_tree, indent=2) + "\n", encoding="utf-8")
    (generated / "database-inventory.json").write_text(json.dumps(sql_scan["inventory"], indent=2) + "\n", encoding="utf-8")

    reverse: dict[str, list[dict[str, str]]] = defaultdict(list)
    for edge in edges:
        reverse[edge["to"]].append({"id": edge["from"], "relationship": edge["type"]})
    impact: dict[str, Any] = {}
    indexed_types = {"file", "function", "method", "class", "react_component", "hook", "api_route", "database_table", "module"}
    for node in nodes:
        if node["type"] not in indexed_types:
            continue
        visited = {node["id"]}
        queue = deque([(node["id"], 0)])
        transitive: list[dict[str, Any]] = []
        while queue:
            current, depth = queue.popleft()
            if depth >= 4:
                continue
            for dependent in reverse.get(current, []):
                if dependent["id"] not in visited:
                    visited.add(dependent["id"])
                    transitive.append({**dependent, "depth": depth + 1})
                    queue.append((dependent["id"], depth + 1))
        impact[node["id"]] = {"direct_dependents": reverse.get(node["id"], []), "reverse_dependencies": transitive}
    (generated / "impact-index.json").write_text(json.dumps(impact, indent=2) + "\n", encoding="utf-8")

    visual_types = {"module", "api_route", "api_request", "database_table", "frontend_route"}
    visual_ids = {node["id"] for node in nodes if node["type"] in visual_types}
    visual_edges = [edge for edge in edges if edge["from"] in visual_ids and edge["to"] in visual_ids]
    lines = ["flowchart LR"]
    for node in nodes:
        if node["id"] in visual_ids:
            label = mermaid_label(node).replace('"', "'")
            lines.append(f'  {mermaid_id(node["id"])}["{label}"]')
    for edge in visual_edges:
        lines.append(f'  {mermaid_id(edge["from"])} -->|{edge["type"]}| {mermaid_id(edge["to"])}')
    (generated / "code-graph.mmd").write_text("\n".join(lines) + "\n", encoding="utf-8")

    file_metrics: list[dict[str, Any]] = []
    import_counts = Counter(edge["from"] for edge in edges if edge["type"] == "IMPORTS")
    symbol_counts = Counter(item["file"] for item in symbols)
    for node in nodes:
        if node["type"] != "file" or not node.get("file"):
            continue
        path = root / node["file"]
        if not path.exists():
            continue
        lines_of_code = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        risk_score = lines_of_code + (symbol_counts[node["file"]] * 10) + (import_counts[node["id"]] * 5)
        file_metrics.append({"file": node["file"], "lines": lines_of_code, "symbols": symbol_counts[node["file"]], "imports": import_counts[node["id"]], "risk_score": risk_score})
    high_risk = sorted(file_metrics, key=lambda item: item["risk_score"], reverse=True)[:10]

    type_counts = Counter(node["type"] for node in nodes)
    report = [
        "# Project Intelligence Report",
        "",
        "Generated deterministically from the current working tree.",
        "",
        "## Inventory",
        "",
        f"- Files: {type_counts['file']}",
        f"- Symbols: {len(symbols)}",
        f"- Backend API routes: {len(backend_routes)}",
        f"- Frontend routes: {len(typescript_scan['frontend_routes'])}",
        f"- Client API requests: {len(client_requests)}",
        f"- Database tables: {len(sql_scan['inventory'])}",
        f"- Dependency edges: {len(edges)}",
        "",
        "## Capability modules",
        "",
        *[f"- `{name}`: {', '.join(details['capabilities'])}" for name, details in modules.items()],
        "",
        "## High-risk files",
        "",
        "| File | Lines | Symbols | Imports | Risk score |",
        "| --- | ---: | ---: | ---: | ---: |",
        *[f"| `{item['file']}` | {item['lines']} | {item['symbols']} | {item['imports']} | {item['risk_score']} |" for item in high_risk],
        "",
        "## Data paths",
        "",
        "- ClickUp → `backend/clickup_service.py` → `etl/CRD.py` → PostgreSQL",
        "- PostgreSQL → `backend/main.py` → `/api/*` → `frontend/src/api/crd.ts` → pages/components",
        "- Refresh UI → refresh API → `backend/sync_service.py` → `etl/CRD.py`",
        "",
        "## Known structural risks",
        "",
        "- Backend routes, SQL queries, validation, and response mapping are concentrated in `backend/main.py`.",
        "- Extraction, normalization, persistence, locking, snapshots, and reporting are concentrated in `etl/CRD.py`.",
        "- Backend responses are not yet enforced by canonical response models.",
        "- Frontend normalization currently compensates for contract variation.",
        "- `backend/current_schema.sql` is older than the V4 multi-project migration.",
        "",
        "## Generated artifacts",
        "",
        "- `code-graph.json`: machine-readable dependency graph",
        "- `code-graph.mmd`: Mermaid overview",
        "- `symbols.json`: symbol inventory",
        "- `routes.json`: backend, frontend, and client route inventory",
        "- `component-tree.json`: React render relationships",
        "- `database-inventory.json`: tables, indexes, and references",
        "- `impact-index.json`: reverse dependency lookup",
    ]
    (generated / "PROJECT_INTELLIGENCE_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    return graph


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    graph = build(Path(args.root).resolve())
    print(f"Generated graph with {len(graph['nodes'])} nodes and {len(graph['edges'])} edges.")


if __name__ == "__main__":
    main()
