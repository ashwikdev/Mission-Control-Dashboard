import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CalendarX2,
  FolderKanban,
  Layers3,
  Plus,
  TriangleAlert,
} from "lucide-react";
import { Link } from "react-router-dom";
import { fetchMeta, fetchMetrics, fetchPortfolioMetrics } from "../api/crd";
import { EnvironmentMetricCard } from "../components/EnvironmentMetricCard";
import { ErrorState } from "../components/ErrorState";
import { MetricCardsSkeleton } from "../components/LoadingStates";
import { WeekSelector } from "../components/WeekSelector";
import { useProjectsContext } from "../context/ProjectsContext";
import { usePeriodParams } from "../hooks/usePeriodParams";
import type { EnvironmentMetric, PortfolioProjectMetrics } from "../types/api";
import { getWeekRange } from "../utils/date";
import { percent } from "../utils/format";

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
        <span>{present} of {total} complete</span>
      </div>
      <div className="overall-bar" aria-hidden="true"><span style={{ width: `${value}%` }} /></div>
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

function PortfolioRatio({ label, project }: { label: "RCA" | "CA" | "PA"; project: PortfolioProjectMetrics }) {
  const field = label.toLowerCase() as "rca" | "ca" | "pa";
  return (
    <div className="portfolio-ratio-row">
      <span>{label}</span>
      <strong>{project.production[field].present}/{project.production[field].total}</strong>
      <strong>{project.uat[field].present}/{project.uat[field].total}</strong>
    </div>
  );
}

function PortfolioCard({ project, onSelect }: { project: PortfolioProjectMetrics; onSelect: () => void }) {
  const warning = project.status === "warning" || project.status === "error" || (project.warnings?.length ?? 0) > 0;
  return (
    <button className="portfolio-project-card" type="button" onClick={onSelect}>
      <div className="portfolio-card-heading">
        <div>
          <span className="portfolio-card-icon">{project.name.slice(0, 1).toUpperCase()}</span>
          <div>
            <h2>{project.name}</h2>
            <small>{project.scope_type ?? "project"}</small>
          </div>
        </div>
        {warning && <TriangleAlert size={17} aria-label="Project has warnings" />}
      </div>
      <div className="portfolio-environment-headings">
        <span />
        <strong>PROD</strong>
        <strong>UAT</strong>
      </div>
      <div className="portfolio-count-row">
        <span>Issues</span>
        <strong>{project.production.count}</strong>
        <strong>{project.uat.count}</strong>
      </div>
      <PortfolioRatio label="RCA" project={project} />
      <PortfolioRatio label="CA" project={project} />
      <PortfolioRatio label="PA" project={project} />
      <div className="portfolio-card-footer">Open project overview <ArrowRight size={15} aria-hidden="true" /></div>
    </button>
  );
}

export function OverviewPage() {
  const { range, includeSubtasks, setRange, setIncludeSubtasks } = usePeriodParams();
  const {
    projects,
    projectsLoading,
    selectedProjectId,
    selectedProject,
    selectProject,
    openAddProject,
  } = useProjectsContext();

  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: ({ signal }) => fetchMeta(signal),
    staleTime: 30_000,
  });

  const portfolioQuery = useQuery({
    queryKey: ["portfolio-metrics", range.from, range.to],
    queryFn: ({ signal }) => fetchPortfolioMetrics(range, signal),
    enabled: !selectedProjectId && projects.length > 0,
    placeholderData: keepPreviousData,
  });

  const metricsQuery = useQuery({
    queryKey: ["metrics", selectedProjectId, range.from, range.to, includeSubtasks],
    queryFn: ({ signal }) => fetchMetrics(selectedProjectId!, { ...range, include_subtasks: includeSubtasks }, signal),
    enabled: Boolean(selectedProjectId),
    placeholderData: keepPreviousData,
  });

  const metrics = metricsQuery.data?.metrics;
  const aggregate = metrics ? aggregateMetrics(Object.values(metrics)) : null;
  const total = aggregate?.count ?? 0;
  const issuesSearch = new URLSearchParams({
    project_id: selectedProjectId ?? "",
    from: range.from,
    to: range.to,
    include_subtasks: String(includeSubtasks),
  });

  return (
    <main className="page-shell overview-page">
      <section className="page-heading overview-heading compact-page-heading">
        <div>
          <span className="eyebrow">{selectedProject ? "Project overview" : "Portfolio overview"}</span>
          <h1>{selectedProject?.name ?? "All projects"}</h1>
          <p>
            {selectedProject
              ? `Production and UAT completeness for the selected ${selectedProject.scope_type}.`
              : "Compare onboarded ClickUp projects for the same reporting period."}
          </p>
        </div>
        {selectedProjectId ? (
          <Link className="button button-primary" to={`/issues?${issuesSearch.toString()}`}>
            Explore issues <ArrowRight size={16} aria-hidden="true" />
          </Link>
        ) : (
          <button className="button button-secondary" type="button" onClick={openAddProject}>
            <Plus size={16} aria-hidden="true" /> Add project
          </button>
        )}
      </section>

      <WeekSelector
        range={range}
        onRangeChange={setRange}
        includeSubtasks={selectedProjectId ? includeSubtasks : undefined}
        onIncludeSubtasksChange={selectedProjectId ? setIncludeSubtasks : undefined}
      />

      {!projectsLoading && projects.length === 0 && (
        <section className="first-project-empty">
          <span className="empty-state-icon"><FolderKanban aria-hidden="true" /></span>
          <h2>Add your first ClickUp project</h2>
          <p>Enter a Space, Folder, or List ID. Field discovery and the initial sync happen automatically.</p>
          <button className="button button-primary" type="button" onClick={openAddProject}>
            <Plus size={16} aria-hidden="true" /> Add project
          </button>
        </section>
      )}

      {!selectedProjectId && projects.length > 0 && (
        <>
          {portfolioQuery.isLoading && <MetricCardsSkeleton />}
          {portfolioQuery.isError && (
            <ErrorState
              title="Portfolio metrics are unavailable"
              message={portfolioQuery.error.message}
              onRetry={() => void portfolioQuery.refetch()}
            />
          )}
          {portfolioQuery.data && (
            <section className="portfolio-grid" aria-label="Project portfolio metrics">
              {portfolioQuery.data.projects.map((project) => (
                <PortfolioCard
                  project={project}
                  key={project.project_id}
                  onSelect={() => selectProject(project.project_id)}
                />
              ))}
            </section>
          )}
          {portfolioQuery.data?.projects.length === 0 && (
            <section className="empty-period">
              <CalendarX2 size={34} aria-hidden="true" />
              <div>
                <h2>No portfolio metrics were returned</h2>
                <p>The projects are onboarded, but no summary data is available for this period.</p>
              </div>
            </section>
          )}
        </>
      )}

      {selectedProjectId && (
        <>
          {metricsQuery.isLoading && <MetricCardsSkeleton />}
          {metricsQuery.isError && (
            <ErrorState
              title="Project metrics are unavailable"
              message={metricsQuery.error.message}
              onRetry={() => void metricsQuery.refetch()}
            />
          )}

          {metrics && (
            <>
              <section className="metric-grid project-metric-grid" aria-label="Environment metrics">
                <EnvironmentMetricCard
                  projectId={selectedProjectId}
                  environment="production"
                  metric={metrics.production}
                  from={range.from}
                  to={range.to}
                  includeSubtasks={includeSubtasks}
                />
                <EnvironmentMetricCard
                  projectId={selectedProjectId}
                  environment="uat"
                  metric={metrics.uat}
                  from={range.from}
                  to={range.to}
                  includeSubtasks={includeSubtasks}
                />
                {metrics.unknown.count > 0 && (
                  <EnvironmentMetricCard
                    projectId={selectedProjectId}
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
                    <h2>No Production or UAT issues were created in this period</h2>
                    <p>
                      Latest available date: <strong>{metaQuery.data?.available_date_range?.to ?? "not available"}</strong>.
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
                    <div><span className="eyebrow">Action completeness</span><h2>Across all environments</h2></div>
                    <span className="panel-stat"><strong>{aggregate?.all ?? 0}</strong><small>all three complete</small></span>
                  </div>
                  <OverallRow label="Root Cause Analysis" present={aggregate?.rca ?? 0} total={total} />
                  <OverallRow label="Corrective Action" present={aggregate?.ca ?? 0} total={total} />
                  <OverallRow label="Preventive Action" present={aggregate?.pa ?? 0} total={total} />
                </article>

                <article className="panel-card snapshot-card">
                  <div className="panel-card-heading">
                    <div><span className="eyebrow">Project state</span><h2>{selectedProject?.name ?? "Selected project"}</h2></div>
                    <Layers3 aria-hidden="true" />
                  </div>
                  <dl className="snapshot-stats">
                    <div><dt>Scope</dt><dd>{selectedProject?.scope_type ?? "Unknown"}</dd></div>
                    <div><dt>ClickUp ID</dt><dd>{selectedProject?.clickup_id ?? "Unknown"}</dd></div>
                    <div><dt>Status</dt><dd>{selectedProject?.status ?? "Unknown"}</dd></div>
                    <div><dt>Issues in period</dt><dd>{total}</dd></div>
                  </dl>
                  {(selectedProject?.warnings.length ?? 0) > 0 && (
                    <div className="snapshot-note warning-note">
                      <TriangleAlert size={16} aria-hidden="true" />
                      <span>{selectedProject?.warnings[0]}</span>
                    </div>
                  )}
                </article>
              </section>
            </>
          )}
        </>
      )}
    </main>
  );
}
