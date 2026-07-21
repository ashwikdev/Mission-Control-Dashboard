import { BrainCircuit, LoaderCircle } from "lucide-react";
import type { AIAnalysisSummary } from "../../types/ai";

const ACTIVE = new Set(["queued", "collecting_context", "scoring", "generating", "validating"]);

export function AIScoreBadge({ summary }: { summary?: AIAnalysisSummary }) {
  const status = summary?.status ?? "not_analyzed";
  let label = "Not analyzed";
  if (ACTIVE.has(status)) label = "Analyzing";
  else if (status === "completed" && summary?.overall_score !== null) label = `AI ${summary?.overall_score}`;
  else if (status === "failed") label = "AI failed";
  else if (status === "unavailable" || status === "disabled") label = "AI unavailable";
  if (summary?.stale) label = "AI stale";

  return (
    <span className={`ai-score-badge is-${summary?.stale ? "stale" : status}`} aria-label={`AI documentation score: ${label}`}>
      {ACTIVE.has(status) ? <LoaderCircle className="spin" size={13} aria-hidden="true" /> : <BrainCircuit size={13} aria-hidden="true" />}
      {label}
    </span>
  );
}
