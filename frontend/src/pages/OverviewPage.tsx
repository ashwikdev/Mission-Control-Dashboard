import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowRight, CalendarX2, Database, Layers3 } from "lucide-react";
import { Link } from "react-router-dom";
import { fetchMeta, fetchMetrics } from "../api/crd";
import { EnvironmentMetricCard } from "../components/EnvironmentMetricCard";
import { ErrorState } from "../components/ErrorState";
import { MetricCardsSkeleton } from "../components/LoadingStates";
import { WeekSelector } from "../components/WeekSelector";
import { usePeriodParams } from "../hooks/usePeriodParams";
import type { EnvironmentMetric } from "../types/api";
import { getWeekRange } from "../utils/date";
import { percent, pluralize } from "../utils/format";

interface OverallRowProps {
  label: string;
  present: number;
  total: number;
}

function OverallRow({ label, present, total }: OverallRowProps) {
  const value = percent(present, total);
  return (
    <div className="overall-row">
      <div>
        <strong>{label}</strong>
        <span>
          {present} of {total} complete
        </span>
      </div>
      <div className="overall-bar" aria-hidden="true">
        <span style={{ width: `${value}%` }} />
      </div>
      <strong>{value}%</strong>
    </div>
  );
}

function aggregateMetrics(metrics: EnvironmentMetric[]) {
  return metrics.reduce(
    (total, metric) => ({
      count: total.count + metric.count,
      rca: total.rca + metric.rca.present,
      ca: total.ca + metric.ca.present,
      pa: total.pa + metric.pa.present,
      all: total.all + metric.all_three_present,
    }),
    { count: 0, rca: 0, ca: 0, pa: 0, all: 0 },
  );
}

export function OverviewPage() {
  const { range, includeSubtasks, setRange, setIncludeSubtasks } = usePeriodParams();
  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: ({ signal }) => fetchMeta(signal),
    staleTime: 30_000,
  });
  const metricsQuery = useQuery({
    queryKey: ["metrics", range.from, range.to, includeSubtasks],
    queryFn: ({ signal }) => fetchMetrics({ ...range, include_subtasks: includeSubtasks }, signal),
    placeholderData: keepPreviousData,
  });

  const metrics = metricsQuery.data?.metrics;
  const aggregate = metrics ? aggregateMetrics(Object.values(metrics)) : null;
  const total = aggregate?.count ?? 0;

  return (
    <main className="page-shell overview-page">
      <section className="page-heading overview-heading">
        <div>
          <span className="eyebrow">Weekly operations</span>
          <h1>Customer-reported defect overview</h1>
          <p>
            Monitor issue volume and action completeness using ClickUp creation dates and
            Asia/Kolkata week boundaries.
          </p>
        </div>
        <Link className="button button-primary" to={`/issues?from=${range.from}&to=${range.to}&include_subtasks=${includeSubtasks}`}>
          Explore issues <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </section>

      <WeekSelector
        range={range}
        onRangeChange={setRange}
        includeSubtasks={includeSubtasks}
        onIncludeSubtasksChange={setIncludeSubtasks}
      />

      {metricsQuery.isLoading && <MetricCardsSkeleton />}
      {metricsQuery.isError && (
        <ErrorState
          title="Weekly metrics are unavailable"
          message={metricsQuery.error.message}
          onRetry={() => void metricsQuery.refetch()}
        />
      )}

      {metrics && (
        <>
          <section className="metric-grid" aria-label="Environment metrics">
            <EnvironmentMetricCard
              environment="production"
              metric={metrics.production}
              from={range.from}
              to={range.to}
              includeSubtasks={includeSubtasks}
            />
            <EnvironmentMetricCard
              environment="uat"
              metric={metrics.uat}
              from={range.from}
              to={range.to}
              includeSubtasks={includeSubtasks}
            />
            {metrics.unknown.count > 0 && (
              <EnvironmentMetricCard
                environment="unknown"
                metric={metrics.unknown}
                from={range.from}
                to={range.to}
                includeSubtasks={includeSubtasks}
              />
            )}
          </section>

          {total === 0 && (
            <section className="empty-period">
              <CalendarX2 size={34} aria-hidden="true" />
              <div>
                <h2>No issues were created in this period</h2>
                <p>
                  The current snapshot’s latest issue date is{" "}
                  <strong>{metaQuery.data?.available_date_range.to ?? "not available"}</strong>.
                  Change the week or open the latest available period.
                </p>
              </div>
              <button className="button button-secondary" type="button" onClick={() => setRange(getWeekRange(-1))}>
                View last week
              </button>
            </section>
          )}

          <section className="overview-lower-grid">
            <article className="panel-card overall-completion-card">
              <div className="panel-card-heading">
                <div>
                  <span className="eyebrow">Action completeness</span>
                  <h2>Across all environments</h2>
                </div>
                <span className="panel-stat">
                  <strong>{aggregate?.all ?? 0}</strong>
                  <small>all three complete</small>
                </span>
              </div>
              <OverallRow label="Root Cause Analysis" present={aggregate?.rca ?? 0} total={total} />
              <OverallRow label="Corrective Action" present={aggregate?.ca ?? 0} total={total} />
              <OverallRow label="Preventive Action" present={aggregate?.pa ?? 0} total={total} />
            </article>

            <article className="panel-card snapshot-card">
              <div className="panel-card-heading">
                <div>
                  <span className="eyebrow">Source snapshot</span>
                  <h2>What is loaded now</h2>
                </div>
                <Database aria-hidden="true" />
              </div>
              {metaQuery.isError ? (
                <p>Metadata is unavailable: {metaQuery.error.message}</p>
              ) : (
                <dl className="snapshot-stats">
                  <div>
                    <dt>Issues</dt>
                    <dd>
                      {metaQuery.data?.source.loaded_issue_count ?? 0}{" "}
                      {pluralize(metaQuery.data?.source.loaded_issue_count ?? 0, "record")}
                    </dd>
                  </div>
                  <div>
                    <dt>Lists scanned</dt>
                    <dd>{metaQuery.data?.source.lists_scanned ?? "Not reported"}</dd>
                  </div>
                  <div>
                    <dt>Tasks scanned</dt>
                    <dd>{metaQuery.data?.source.tasks_scanned ?? "Not reported"}</dd>
                  </div>
                  <div>
                    <dt>Date coverage</dt>
                    <dd>
                      {metaQuery.data?.available_date_range.from ?? "Unknown"} to{" "}
                      {metaQuery.data?.available_date_range.to ?? "Unknown"}
                    </dd>
                  </div>
                </dl>
              )}
              <div className="snapshot-note">
                <Layers3 size={16} aria-hidden="true" />
                <span>Task IDs are deduplicated before metrics and pagination.</span>
              </div>
            </article>
          </section>
        </>
      )}
    </main>
  );
}
