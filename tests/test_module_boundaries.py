from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_etl_entrypoint_remains_a_thin_runner_wrapper():
    from etl import CRD, runner

    assert CRD.run is runner.run
    assert len((ROOT / "etl" / "CRD.py").read_text(encoding="utf-8").splitlines()) < 80


def test_stylesheet_manifest_preserves_module_order():
    manifest = (ROOT / "frontend" / "src" / "styles.css").read_text(encoding="utf-8")
    assert manifest.splitlines() == [
        '@import "./styles/00-tokens-base.css";',
        '@import "./styles/10-shell-controls.css";',
        '@import "./styles/20-period-metrics.css";',
        '@import "./styles/30-issues.css";',
        '@import "./styles/35-ai-analysis.css";',
        '@import "./styles/40-drawer-feedback.css";',
        '@import "./styles/50-responsive.css";',
        '@import "./styles/60-projects-v4.css";',
        '@import "./styles/70-responsive-v4.css";',
    ]
