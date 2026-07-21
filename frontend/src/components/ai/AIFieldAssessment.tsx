import type { PresenceField } from "../../types/api";
import type { AIFieldAssessment as Assessment } from "../../types/ai";

function FindingList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="ai-finding-group">
      <h5>{title}</h5>
      <ul>{items.map((item) => <li key={item}>{item}</li>)}</ul>
    </div>
  );
}

export function AIFieldAssessment({
  label,
  source,
  assessment,
}: {
  label: string;
  source: PresenceField;
  assessment: Assessment;
}) {
  return (
    <article className="ai-field-assessment">
      <header>
        <div><h4>{label}</h4><span>{assessment.rating.replaceAll("_", " ")}</span></div>
        <strong aria-label={`${label} documentation score ${assessment.score} out of 100`}>{assessment.score}<small>/100</small></strong>
      </header>
      <p className="ai-field-summary">{assessment.summary}</p>
      <details>
        <summary>Source documentation</summary>
        <p>{source.present ? source.value || "Provided without displayable text." : "Not provided in ClickUp."}</p>
      </details>
      <div className="ai-findings-grid">
        <FindingList title="Strengths" items={assessment.strengths} />
        <FindingList title="Weaknesses" items={assessment.weaknesses} />
        <FindingList title="Missing information" items={assessment.missing_information} />
      </div>
      {assessment.suggested_text && (
        <div className="ai-suggestion"><h5>Suggested improvement</h5><p>{assessment.suggested_text}</p></div>
      )}
    </article>
  );
}
