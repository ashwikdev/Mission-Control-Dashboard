import { ArrowUpRight, CircleCheckBig } from "lucide-react";
import { Link } from "react-router-dom";
import type { Environment, EnvironmentMetric } from "../types/api";
import { environmentLabel, percent, pluralize } from "../utils/format";

interface EnvironmentMetricCardProps {
  projectId: string;
  environment: Environment;
  metric: EnvironmentMetric;
  from: string;
  to: string;
  includeSubtasks: boolean;
}

interface CompletionRowProps {
  label: string;
  present: number;
  total: number;
}

function CompletionRow({ label, present, total }: CompletionRowProps) {
  const completion = percent(present, total);
  return (
    <div className="completion-row">
      <div className="completion-row-label">
        <span>{label}</span>
        <strong>{present} / {total}</strong>
      </div>
      <div
        className="progress-track"
        role="progressbar"
        aria-label={`${label} completion`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={completion}
      >
        <span style={{ width: `${completion}%` }} />
      </div>
      <small>{completion}% complete</small>
    </div>
  );
}

export function EnvironmentMetricCard({
  projectId,
  environment,
  metric,
  from,
  to,
  includeSubtasks,
}: EnvironmentMetricCardProps) {
  const query = new URLSearchParams({
    project_id: projectId,
    environment,
    from,
    to,
    include_subtasks: String(includeSubtasks),
    sort: "-created_at",
    page: "1",
    page_size: "25",
  });

  return (
    <Link
      className={`metric-card metric-${environment}`}
      to={`/issues?${query.toString()}`}
      aria-label={`View ${metric.count} ${environmentLabel(environment)} issues`}
    >
      <div className="metric-card-topline">
        <div>
          <span className={`environment-dot environment-dot-${environment}`} aria-hidden="true" />
          <span>{environmentLabel(environment)} issues</span>
        </div>
        <ArrowUpRight aria-hidden="true" />
      </div>
      <div className="metric-count">
        <strong>{metric.count}</strong>
        <span>{pluralize(metric.count, "issue")}</span>
      </div>
      <div className="completion-stack">
        <CompletionRow label="RCA" present={metric.rca.present} total={metric.rca.total} />
        <CompletionRow label="CA" present={metric.ca.present} total={metric.ca.total} />
        <CompletionRow label="PA" present={metric.pa.present} total={metric.pa.total} />
      </div>
      <div className="metric-card-footer">
        <CircleCheckBig size={16} aria-hidden="true" />
        <span><strong>{metric.all_three_present}</strong> with all three actions complete</span>
      </div>
    </Link>
  );
}
