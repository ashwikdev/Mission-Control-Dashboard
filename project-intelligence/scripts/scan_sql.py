#!/usr/bin/env python3
"""Create a lightweight SQL schema and relationship inventory."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

CREATE_TABLE = re.compile(r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+(?:public\.)?([\w]+)", re.I)
ALTER_TABLE = re.compile(r"ALTER\s+TABLE(?:\s+ONLY)?\s+(?:public\.)?([\w]+)", re.I)
CREATE_INDEX = re.compile(r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+([\w]+).*?\s+ON\s+(?:public\.)?([\w]+)", re.I | re.S)
REFERENCES = re.compile(r"REFERENCES\s+(?:public\.)?([\w]+)\s*\(([^)]+)\)", re.I)


def scan(root: Path) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    inventory: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*.sql")):
        if any(part in {"node_modules", ".git", "dist", "customer-defect-agent (Copy)"} for part in path.parts):
            continue
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        file_id = f"file:{rel}"
        nodes.append({"id": file_id, "type": "file", "language": "sql", "file": rel})
        tables = sorted(set(CREATE_TABLE.findall(text)) | set(ALTER_TABLE.findall(text)))
        for table in tables:
            table_id = f"database_table:{table.lower()}"
            nodes.append({"id": table_id, "type": "database_table", "name": table.lower(), "file": rel})
            edges.append({"from": file_id, "to": table_id, "type": "DEFINES"})
            inventory.setdefault(table.lower(), {"defined_in": [], "referenced_tables": [], "indexes": []})["defined_in"].append(rel)
        for index, table in CREATE_INDEX.findall(text):
            inventory.setdefault(table.lower(), {"defined_in": [], "referenced_tables": [], "indexes": []})["indexes"].append(index)
        current_table: str | None = None
        for statement in text.split(";"):
            altered = ALTER_TABLE.search(statement)
            created = CREATE_TABLE.search(statement)
            current_table = (altered or created).group(1).lower() if (altered or created) else None
            if not current_table:
                continue
            for target, columns in REFERENCES.findall(statement):
                target = target.lower()
                inventory.setdefault(current_table, {"defined_in": [], "referenced_tables": [], "indexes": []})["referenced_tables"].append(target)
                edges.append({"from": f"database_table:{current_table}", "to": f"database_table:{target}", "type": "REFERENCES", "columns": columns.strip()})
    for details in inventory.values():
        for key in details:
            details[key] = sorted(set(details[key]))
    return {"nodes": nodes, "edges": edges, "inventory": inventory, "errors": []}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    print(json.dumps(scan(Path(args.root).resolve()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
