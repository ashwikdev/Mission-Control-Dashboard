#!/usr/bin/env python3
"""Validate deterministic layer boundaries and inventory metadata."""

from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path
from typing import Any


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def layer_for(file: str, architecture: dict[str, Any]) -> str | None:
    layers = architecture["layers"]
    for name, details in layers.items():
        patterns = details.get("file_patterns", [])
        if patterns and any(fnmatch.fnmatch(Path(file).name, pattern) for pattern in patterns):
            return name
    for name, details in layers.items():
        if any(file == root or file.startswith(root.rstrip("/") + "/") for root in details["roots"]):
            return name
    return None


def validate(root: Path) -> tuple[dict[str, Any], bool]:
    intelligence = root / "project-intelligence"
    generated = intelligence / "generated"
    architecture = load(intelligence / "architecture.yaml")
    api_inventory = load(intelligence / "api-contracts.yaml")
    database_map = load(intelligence / "database-map.yaml")
    graph = load(generated / "code-graph.json")
    routes = load(generated / "routes.json")
    database_inventory = load(generated / "database-inventory.json")
    node_by_id = {node["id"]: node for node in graph["nodes"]}
    violations: list[dict[str, Any]] = []
    warnings: list[str] = []

    for edge in graph["edges"]:
        if edge["type"] != "IMPORTS":
            continue
        source = node_by_id.get(edge["from"], {})
        target = node_by_id.get(edge["to"], {})
        source_file = source.get("file")
        target_file = target.get("file")
        source_layer = layer_for(source_file, architecture) if source_file else None
        if not source_layer:
            continue
        if target_file:
            target_layer = layer_for(target_file, architecture)
            allowed = architecture["layers"][source_layer]["may_depend_on"]
            if target_layer and target_layer not in allowed:
                violations.append({"rule": "layer_dependency", "source": source_file, "source_layer": source_layer, "target": target_file, "target_layer": target_layer})
        else:
            external_name = target.get("name", "")
            forbidden = architecture["layers"][source_layer].get("forbidden_imports", [])
            if any(external_name == item or external_name.startswith(item + ".") for item in forbidden):
                violations.append({"rule": "forbidden_import", "source": source_file, "source_layer": source_layer, "target": external_name})

    scanned_routes = {(item["method"], item["path"]) for item in routes["backend"]}
    documented_routes = {(item["method"], item["path"]) for item in api_inventory["routes"]}
    for route in sorted(scanned_routes - documented_routes):
        warnings.append(f"Undocumented backend route: {route[0]} {route[1]}")
    for route in sorted(documented_routes - scanned_routes):
        warnings.append(f"Documented route not found by scanner: {route[0]} {route[1]}")

    scanned_tables = set(database_inventory)
    documented_tables = set(database_map["tables"])
    for table in sorted(scanned_tables - documented_tables):
        warnings.append(f"SQL table missing from database-map.yaml: {table}")
    for table in sorted(documented_tables - scanned_tables):
        warnings.append(f"Documented table not found by SQL scanner: {table}")

    result = {
        "status": "failed" if violations else "passed",
        "violations": violations,
        "warnings": warnings,
        "scan_errors": graph.get("scan_errors", []),
    }
    (generated / "architecture-validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result, not violations and not graph.get("scan_errors")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    result, valid = validate(Path(args.root).resolve())
    print(f"Architecture validation {result['status']}: {len(result['violations'])} violations, {len(result['warnings'])} warnings.")
    raise SystemExit(0 if valid else 1)


if __name__ == "__main__":
    main()
