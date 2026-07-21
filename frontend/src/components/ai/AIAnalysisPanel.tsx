import { AlertTriangle, BrainCircuit, LoaderCircle } from "lucide-react";
import type { IssueDetailData } from "../../types/api";
import type { AIAnalysisResult } from "../../types/ai";
import { AIScoreBadge } from "./AIScoreBadge";
import { AIFieldAssessment } from "./AIFieldAssessment";

const ACTIVE = new Set(["queued", "collecting_context", "scoring", "generating", "validating"]);

export function AIAnalysisPanel({
  issue,
  analysis,
  isLoading,
  error,
  onRequestAnalysis,
  requestLoading = false,
}: {
  issue: IssueDetailData;
  analysis?: AIAnalysisResult;
  isLoading: boolean;
  error?: string;
  onRequestAnalysis?: () => void;
  requestLoading?: boolean;
}) {
  if (isLoading || (analysis && ACTIVE.has(analysis.status))) {
    return <section className="drawer-section ai-analysis-state"><LoaderCircle className="spin" aria-hidden="true" /><div><h3>Analyzing documentation</h3><p>RCA, CA and PA results will appear here.</p></div></section>;
  }
  if (error || analysis?.status === "unavailable") {
    return <section className="drawer-section ai-analysis-state is-error"><AlertTriangle aria-hidden="true" /><div><h3>AI analysis unavailable</h3><p>{error ?? "The AI database could not be reached."}</p></div></section>;
  }
  if (!analysis || analysis.status === "not_analyzed" || analysis.status === "disabled") {
    return <section className="drawer-section ai-analysis-state"><BrainCircuit aria-hidden="true" /><div><h3>Not analyzed</h3><p>No AI documentation assessment is available for this issue yet.</p>{onRequestAnalysis && analysis?.status !== "disabled" && <button className="button button-secondary" type="button" disabled={requestLoading} onClick={onRequestAnalysis}>{requestLoading ? "Queuing…" : "Analyze RCA · CA · PA"}</button>}</div></section>;
  }
  if (analysis.status === "failed") {
    return <section className="drawer-section ai-analysis-state is-error"><AlertTriangle aria-hidden="true" /><div><h3>Analysis failed</h3><p>The worker could not produce a validated result.</p>{onRequestAnalysis && <button className="button button-secondary" type="button" disabled={requestLoading} onClick={onRequestAnalysis}>Try again</button>}</div></section>;
  }
  if (analysis.status !== "completed" || !analysis.fields) return null;

  return (
    <section className="drawer-section ai-analysis-panel" aria-labelledby="ai-analysis-title">
      <header className="ai-analysis-header">
        <div><span className="eyebrow">Documentation quality</span><h3 id="ai-analysis-title">AI RCA · CA · PA analysis</h3></div>
        <div className="ai-analysis-actions"><AIScoreBadge summary={analysis} />{onRequestAnalysis && <button className="button button-secondary" type="button" disabled={requestLoading} onClick={onRequestAnalysis}>Reanalyze</button>}</div>
      </header>
      {analysis.stale && <p className="ai-stale-note">This assessment predates the latest source-field changes.</p>}
      {analysis.task_summary && <p className="ai-task-summary">{analysis.task_summary}</p>}
      <div className="ai-field-list">
        <AIFieldAssessment label="Root Cause Analysis" source={issue.rca} assessment={analysis.fields.rca} />
        <AIFieldAssessment label="Corrective Action" source={issue.ca} assessment={analysis.fields.ca} />
        <AIFieldAssessment label="Preventive Action" source={issue.pa} assessment={analysis.fields.pa} />
      </div>
      <FindingSection title="Cross-field findings" items={analysis.cross_field_findings ?? []} />
      <FindingSection title="Recommended tests" items={analysis.recommended_tests ?? []} />
      {analysis.important_limitation && <p className="ai-limitation"><AlertTriangle size={15} aria-hidden="true" />{analysis.important_limitation}</p>}
    </section>
  );
}

function FindingSection({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return <div className="ai-wide-findings"><h4>{title}</h4><ul>{items.map((item) => <li key={item}>{item}</li>)}</ul></div>;
}
