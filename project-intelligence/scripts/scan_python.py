#!/usr/bin/env python3
"""Extract Python symbols, imports, FastAPI routes, calls, and SQL table usage."""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path
from typing import Any

ROUTE_METHODS = {"get", "post", "put", "patch", "delete"}
SQL_PATTERN = re.compile(
    r"\b(FROM|JOIN|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
IGNORED_NAMES = {
    "__pycache__",
    ".venv",
    "node_modules",
    "dist",
    ".git",
    "project-intelligence",
    "customer-defect-agent (Copy)",
}
IGNORED_FILE_PARTS = (".before_", "_backup_", "mainv1.py")


def node_id(kind: str, path: str, name: str | None = None) -> str:
    suffix = f":{name}" if name else ""
    return f"{kind}:{path}{suffix}"


def call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = call_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return None


def decorator_route(node: ast.AST) -> tuple[str, str] | None:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    method = node.func.attr.lower()
    if method not in ROUTE_METHODS or not node.args:
        return None
    path_arg = node.args[0]
    if isinstance(path_arg, ast.Constant) and isinstance(path_arg.value, str):
        return method.upper(), path_arg.value
    return None


def internal_import_target(module: str, source: Path, root: Path, level: int) -> str | None:
    if level:
        base = source.parent
        for _ in range(max(level - 1, 0)):
            base = base.parent
        candidate = base.joinpath(*module.split(".")) if module else base
    else:
        candidate = root.joinpath(*module.split("."))
    options = [candidate.with_suffix(".py"), candidate / "__init__.py"]
    for option in options:
        if option.exists():
            return option.relative_to(root).as_posix()
    return None


class PythonScanner(ast.NodeVisitor):
    def __init__(self, path: Path, root: Path) -> None:
        self.path = path
        self.root = root
        self.rel = path.relative_to(root).as_posix()
        self.file_id = node_id("file", self.rel)
        self.nodes: list[dict[str, Any]] = [
            {"id": self.file_id, "type": "file", "language": "python", "file": self.rel}
        ]
        self.edges: list[dict[str, str]] = []
        self.symbols: list[dict[str, Any]] = []
        self.scope: list[str] = []
        self.current_symbol: list[str] = []
        self.route_prefix = ""

    def add_symbol(self, node: ast.AST, name: str, symbol_type: str) -> str:
        qualified = ".".join([*self.scope, name])
        symbol_id = node_id("python", self.rel, qualified)
        record = {
            "id": symbol_id,
            "type": symbol_type,
            "name": name,
            "qualified_name": qualified,
            "file": self.rel,
            "line": getattr(node, "lineno", None),
        }
        self.nodes.append(record)
        self.symbols.append(record)
        self.edges.append({"from": self.file_id, "to": symbol_id, "type": "DECLARES"})
        return symbol_id

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            target = internal_import_target(alias.name, self.path, self.root, 0)
            target_id = node_id("file", target) if target else node_id("external", alias.name)
            self.nodes.append({"id": target_id, "type": "external_module", "name": alias.name}) if not target else None
            self.edges.append({"from": self.file_id, "to": target_id, "type": "IMPORTS"})

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        target = internal_import_target(module, self.path, self.root, node.level)
        label = ("." * node.level) + module
        target_id = node_id("file", target) if target else node_id("external", label)
        self.nodes.append({"id": target_id, "type": "external_module", "name": label}) if not target else None
        self.edges.append({"from": self.file_id, "to": target_id, "type": "IMPORTS"})

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        symbol_id = self.add_symbol(node, node.name, "class")
        previous = self.current_symbol
        self.current_symbol = [symbol_id]
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()
        self.current_symbol = previous

    def visit_Assign(self, node: ast.Assign) -> None:
        if (
            any(isinstance(target, ast.Name) and target.id == "router" for target in node.targets)
            and isinstance(node.value, ast.Call)
            and call_name(node.value.func) in {"APIRouter", "fastapi.APIRouter"}
        ):
            for keyword in node.value.keywords:
                if (
                    keyword.arg == "prefix"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ):
                    self.route_prefix = keyword.value.value.rstrip("/")
        self.generic_visit(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        symbol_type = "method" if self.scope else "function"
        symbol_id = self.add_symbol(node, node.name, symbol_type)
        for decorator in node.decorator_list:
            route = decorator_route(decorator)
            if route:
                method, route_path = route
                if self.route_prefix:
                    route_path = f"{self.route_prefix}/{route_path.lstrip('/')}"
                route_id = f"api:{method}:{route_path}"
                self.nodes.append(
                    {"id": route_id, "type": "api_route", "method": method, "path": route_path, "file": self.rel, "line": node.lineno}
                )
                self.edges.append({"from": route_id, "to": symbol_id, "type": "HANDLED_BY"})
        previous = self.current_symbol
        self.current_symbol = [symbol_id]
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()
        self.current_symbol = previous

    visit_FunctionDef = _visit_function
    visit_AsyncFunctionDef = _visit_function

    def visit_Call(self, node: ast.Call) -> None:
        name = call_name(node.func)
        if name and self.current_symbol:
            self.edges.append(
                {"from": self.current_symbol[-1], "to": node_id("call", self.rel, name), "type": "CALLS", "name": name}
            )
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            for operation, table in SQL_PATTERN.findall(node.value):
                table_id = node_id("database_table", table.lower())
                self.nodes.append({"id": table_id, "type": "database_table", "name": table.lower()})
                source = self.current_symbol[-1] if self.current_symbol else self.file_id
                edge_type = "READS_FROM" if operation.upper() in {"FROM", "JOIN"} else "WRITES_TO"
                self.edges.append({"from": source, "to": table_id, "type": edge_type})


def scan(root: Path) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    symbols: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        if any(part in IGNORED_NAMES for part in path.parts) or any(part in rel for part in IGNORED_FILE_PARTS):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
            scanner = PythonScanner(path, root)
            scanner.visit(tree)
            nodes.extend(scanner.nodes)
            edges.extend(scanner.edges)
            symbols.extend(scanner.symbols)
        except (OSError, SyntaxError, UnicodeError) as exc:
            errors.append({"file": rel, "error": str(exc)})
    return {"nodes": nodes, "edges": edges, "symbols": symbols, "errors": errors}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    print(json.dumps(scan(Path(args.root).resolve()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
