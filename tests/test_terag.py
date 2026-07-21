import importlib.util
from pathlib import Path


def load_terag_module():
    root = Path(__file__).resolve().parents[1]
    path = root / "project-intelligence" / "scripts" / "terag.py"
    spec = importlib.util.spec_from_file_location("mission_control_terag", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_tokenize_splits_code_names_and_removes_noise():
    terag = load_terag_module()
    assert terag.tokenize("Add projectMetrics to the API") == ["add", "project", "metrics", "api"]


def test_python_ranges_retrieve_named_symbols():
    terag = load_terag_module()
    ranges = terag.python_ranges(
        "import json\n\n\ndef first():\n    return 1\n\n\nclass Second:\n    pass\n",
        max_lines=120,
        overlap=12,
    )
    assert any(item[3] == "first" for item in ranges)
    assert any(item[3] == "Second" for item in ranges)


def test_implementation_files_rank_above_equivalent_markdown():
    terag = load_terag_module()
    assert terag.implementation_weight("frontend/src/App.tsx") > terag.implementation_weight("docs/APP.md")
    assert terag.implementation_weight("docs/APP.md") > terag.implementation_weight("project-intelligence/README.md")
    assert terag.implementation_weight("frontend/src/App.tsx") > terag.implementation_weight("tests/test_app.py")


def test_query_expansion_keeps_exact_terms_stronger_than_aliases():
    terag = load_terag_module()
    terms = terag.expanded_query("restyle sidebar", {"aliases": {"restyle": ["css"]}})
    assert terms.count("restyle") == 3
    assert terms.count("css") == 1


def test_retrieval_uses_lexical_and_graph_signals(tmp_path):
    terag = load_terag_module()
    index = {
        "chunks": [
            {"id": "a", "file": "backend/routes/issues.py", "start_line": 1, "end_line": 1, "kind": "function", "title": "filter issues", "capabilities": ["issues"], "terms": {"filter": 3, "issue": 2}, "length": 5},
            {"id": "b", "file": "frontend/src/pages/IssuesPage.tsx", "start_line": 1, "end_line": 1, "kind": "function", "title": "IssuesPage", "capabilities": ["issues"], "terms": {"page": 2}, "length": 2},
        ],
        "neighbors": {"backend/routes/issues.py": [{"file": "frontend/src/pages/IssuesPage.tsx", "relationship": "HANDLED_BY", "direction": "in"}]},
    }
    results = terag.retrieve(index, "filter issues", limit=2, budget=100)
    assert [item["file"] for item in results] == [
        "backend/routes/issues.py",
        "frontend/src/pages/IssuesPage.tsx",
    ]
