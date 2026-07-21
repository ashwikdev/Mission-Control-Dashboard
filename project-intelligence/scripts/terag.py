#!/usr/bin/env python3
"""Build and query Mission Control's tree-enhanced retrieval index."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
INTELLIGENCE = ROOT / "project-intelligence"
GENERATED = INTELLIGENCE / "generated"
INDEX_PATH = GENERATED / "terag-index.json"
CONFIG_PATH = INTELLIGENCE / "terag-config.json"
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "into", "is", "it", "of", "on", "or", "that", "the",
    "this", "to", "use", "with", "will",
}


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def tokenize(value: str) -> list[str]:
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return [
        token
        for token in re.findall(r"[a-z0-9]+", expanded.casefold())
        if len(token) > 1 and token not in STOP_WORDS
    ]


def configured_files(root: Path, config: dict[str, Any]) -> Iterable[Path]:
    extensions = set(config["extensions"])
    excluded_dirs = set(config["excluded_directories"])
    excluded_files = set(config["excluded_files"])
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.casefold() not in extensions:
            continue
        relative = path.relative_to(root)
        if any(part in excluded_dirs for part in relative.parts):
            continue
        if path.name in excluded_files or path.stat().st_size > config["max_file_bytes"]:
            continue
        yield path


def path_matches(candidate: str, configured: str) -> bool:
    return candidate == configured or candidate.startswith(configured.rstrip("/") + "/")


def capability_map() -> dict[str, list[str]]:
    modules = load_json(INTELLIGENCE / "modules.yaml")["modules"]
    result: dict[str, list[str]] = defaultdict(list)
    for capability, details in modules.items():
        for configured in details["paths"]:
            result[configured].append(capability)
    return dict(result)


def capabilities_for(path: str, mappings: dict[str, list[str]]) -> list[str]:
    capabilities: set[str] = set()
    for configured, names in mappings.items():
        if path_matches(path, configured):
            capabilities.update(names)
    return sorted(capabilities)


def fixed_ranges(line_count: int, size: int, overlap: int) -> list[tuple[int, int, str, str]]:
    result: list[tuple[int, int, str, str]] = []
    start = 1
    while start <= line_count:
        end = min(line_count, start + size - 1)
        result.append((start, end, "block", f"lines {start}-{end}"))
        if end == line_count:
            break
        start = max(start + 1, end - overlap + 1)
    return result


def python_ranges(text: str, max_lines: int, overlap: int) -> list[tuple[int, int, str, str]]:
    lines = text.splitlines()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return fixed_ranges(len(lines), max_lines, overlap)
    nodes = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    result: list[tuple[int, int, str, str]] = []
    if nodes and nodes[0].lineno > 1:
        result.append((1, nodes[0].lineno - 1, "module", "module setup"))
    for node in nodes:
        decorators = getattr(node, "decorator_list", [])
        start = min([node.lineno, *[item.lineno for item in decorators]])
        end = int(getattr(node, "end_lineno", node.lineno))
        if end - start + 1 <= max_lines:
            result.append((start, end, type(node).__name__.casefold(), node.name))
        else:
            for sub_start, sub_end, _, title in fixed_ranges(end - start + 1, max_lines, overlap):
                result.append((start + sub_start - 1, start + sub_end - 1, "symbol_part", f"{node.name} {title}"))
    return result or fixed_ranges(len(lines), max_lines, overlap)


def markdown_ranges(text: str, max_lines: int, overlap: int) -> list[tuple[int, int, str, str]]:
    lines = text.splitlines()
    headings = [
        (index, match.group(1).strip())
        for index, line in enumerate(lines, start=1)
        if (match := re.match(r"^#{1,3}\s+(.+)", line))
    ]
    if not headings:
        return fixed_ranges(len(lines), max_lines, overlap)
    result: list[tuple[int, int, str, str]] = []
    for position, (start, title) in enumerate(headings):
        end = headings[position + 1][0] - 1 if position + 1 < len(headings) else len(lines)
        if end - start + 1 <= max_lines:
            result.append((start, end, "section", title))
        else:
            for sub_start, sub_end, _, part in fixed_ranges(end - start + 1, max_lines, overlap):
                result.append((start + sub_start - 1, start + sub_end - 1, "section_part", f"{title} {part}"))
    return result


def source_ranges(path: Path, text: str, config: dict[str, Any]) -> list[tuple[int, int, str, str]]:
    size = int(config["max_chunk_lines"])
    overlap = int(config["overlap_lines"])
    if path.suffix == ".py":
        return python_ranges(text, size, overlap)
    if path.suffix == ".md":
        return markdown_ranges(text, size, overlap)
    return fixed_ranges(len(text.splitlines()), size, overlap)


def graph_neighbors(graph: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    files = {node["id"]: node["file"] for node in graph["nodes"] if node.get("type") == "file"}
    result: dict[str, list[dict[str, str]]] = defaultdict(list)
    for edge in graph["edges"]:
        source = files.get(edge["from"])
        target = files.get(edge["to"])
        if source and target and source != target:
            result[source].append({"file": target, "relationship": edge["type"], "direction": "out"})
            result[target].append({"file": source, "relationship": edge["type"], "direction": "in"})
    return {key: sorted(value, key=lambda item: (item["file"], item["relationship"])) for key, value in result.items()}


def build_index(root: Path = ROOT) -> dict[str, Any]:
    config = load_json(CONFIG_PATH)
    subprocess.run([sys.executable, str(INTELLIGENCE / "scripts" / "build_graph.py"), str(root)], cwd=root, check=True)
    graph = load_json(GENERATED / "code-graph.json")
    mappings = capability_map()
    chunks: list[dict[str, Any]] = []
    for path in configured_files(root, config):
        relative = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        capabilities = capabilities_for(relative, mappings)
        for start, end, kind, title in source_ranges(path, text, config):
            snippet = "\n".join(lines[start - 1:end])
            identity = f"{relative}:{start}:{end}:{title}"
            searchable = f"{relative} {title} {' '.join(capabilities)} {snippet}"
            terms = Counter(tokenize(searchable))
            chunks.append({
                "id": hashlib.sha1(identity.encode()).hexdigest()[:16],
                "file": relative,
                "start_line": start,
                "end_line": end,
                "kind": kind,
                "title": title,
                "capabilities": capabilities,
                "terms": dict(sorted(terms.items())),
                "length": sum(terms.values()),
            })
    index = {
        "schema_version": 1,
        "generator": "project-intelligence/scripts/terag.py",
        "root": ".",
        "chunks": chunks,
        "neighbors": graph_neighbors(graph),
    }
    GENERATED.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return index


def expanded_query(query: str, config: dict[str, Any]) -> list[str]:
    terms = tokenize(query)
    aliases = config.get("aliases", {})
    # Exact user terms are stronger than inferred synonyms.
    expanded = terms * 3
    for term in terms:
        expanded.extend(tokenize(" ".join(aliases.get(term, []))))
    return expanded


def bm25_scores(index: dict[str, Any], query_terms: list[str]) -> dict[str, float]:
    chunks = index["chunks"]
    average = sum(item["length"] for item in chunks) / max(len(chunks), 1)
    document_frequency = Counter()
    for item in chunks:
        document_frequency.update(set(item["terms"]))
    scores: dict[str, float] = {}
    for item in chunks:
        score = 0.0
        for term in query_terms:
            frequency = int(item["terms"].get(term, 0))
            if not frequency:
                continue
            frequency_docs = document_frequency[term]
            inverse = math.log(1 + (len(chunks) - frequency_docs + 0.5) / (frequency_docs + 0.5))
            denominator = frequency + 1.5 * (1 - 0.75 + 0.75 * item["length"] / max(average, 1))
            score += inverse * (frequency * 2.5 / denominator)
            if term in tokenize(item["title"]):
                score += inverse * 1.5
            if term in tokenize(item["file"]):
                score += inverse
            if term in tokenize(" ".join(item["capabilities"])):
                score += inverse * 2
        scores[item["id"]] = score
    return scores


def implementation_weight(path: str) -> float:
    """Prefer executable source while retaining documentation as supporting context."""
    weight = 0.55 if Path(path).suffix.casefold() == ".md" else 1.0
    if path.startswith("project-intelligence/"):
        weight *= 0.25
    if path.startswith("tests/") or ".test." in path:
        weight *= 0.45
    return weight


def retrieve(index: dict[str, Any], query: str, limit: int, budget: int) -> list[dict[str, Any]]:
    config = load_json(CONFIG_PATH)
    query_terms = expanded_query(query, config)
    lexical = bm25_scores(index, query_terms)
    lexical = {
        item["id"]: lexical[item["id"]] * implementation_weight(item["file"])
        for item in index["chunks"]
    }
    by_id = {item["id"]: item for item in index["chunks"]}
    seeds = sorted(index["chunks"], key=lambda item: lexical[item["id"]], reverse=True)[:5]
    graph_bonus: dict[str, float] = defaultdict(float)
    graph_reason: dict[str, str] = {}
    for seed in seeds:
        seed_score = lexical[seed["id"]]
        if seed_score <= 0:
            continue
        for neighbor in index["neighbors"].get(seed["file"], []):
            bonus = seed_score * 0.22
            if bonus > graph_bonus[neighbor["file"]]:
                graph_bonus[neighbor["file"]] = bonus
                graph_reason[neighbor["file"]] = f"{neighbor['relationship'].lower()} {seed['file']}"
        for item in index["chunks"]:
            if set(item["capabilities"]) & set(seed["capabilities"]):
                graph_bonus[item["file"]] = max(graph_bonus[item["file"]], seed_score * 0.08)
    ranked: list[dict[str, Any]] = []
    for chunk_id, item in by_id.items():
        score = lexical[chunk_id] + graph_bonus[item["file"]]
        if score > 0:
            ranked.append({**item, "score": score, "reason": graph_reason.get(item["file"], "query match")})
    ranked.sort(key=lambda item: (-item["score"], item["file"], item["start_line"]))

    selected: list[dict[str, Any]] = []
    per_file: Counter[str] = Counter()
    used_characters = 0
    for item in ranked:
        if len(selected) >= limit or per_file[item["file"]] >= 2:
            continue
        path = ROOT / item["file"]
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        snippet = "\n".join(lines[item["start_line"] - 1:item["end_line"]])
        if selected and used_characters + len(snippet) > budget * 4:
            continue
        selected.append({**item, "snippet": snippet})
        per_file[item["file"]] += 1
        used_characters += len(snippet)
    return selected


def render_context(query: str, results: list[dict[str, Any]]) -> str:
    lines = [f"# TERAG context: {query}", "", "Load these excerpts first; inspect full files only if needed.", ""]
    fence_by_suffix = {".py": "python", ".ts": "typescript", ".tsx": "tsx", ".css": "css", ".sql": "sql", ".json": "json", ".sh": "bash"}
    for item in results:
        suffix = Path(item["file"]).suffix
        capabilities = ", ".join(item["capabilities"]) or "unassigned"
        lines.extend([
            f"## `{item['file']}:{item['start_line']}` — {item['title']}",
            "",
            f"Reason: {item['reason']}; capabilities: {capabilities}; score: {item['score']:.2f}",
            "",
            f"```{fence_by_suffix.get(suffix, '')}",
            item["snippet"],
            "```",
            "",
        ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("build", help="Rebuild the graph and TERAG index")
    query_parser = subparsers.add_parser("query", help="Produce an AI-ready context pack")
    query_parser.add_argument("query")
    query_parser.add_argument("--limit", type=int, default=8)
    query_parser.add_argument("--budget", type=int, default=3000, help="Approximate token budget")
    query_parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.command == "build":
        index = build_index()
        print(f"Built TERAG index with {len(index['chunks'])} chunks at {INDEX_PATH.relative_to(ROOT)}")
        return

    if not INDEX_PATH.exists():
        build_index()
    results = retrieve(load_json(INDEX_PATH), args.query, args.limit, args.budget)
    rendered = render_context(args.query, results)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote {len(results)} excerpts to {args.output}")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
