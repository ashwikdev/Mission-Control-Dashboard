import { apiRequest, toQueryString } from "./client";
import type {
  EnvironmentMetric,
  IssueDetailData,
  IssueFilters,
  IssueListResponse,
  MetaResponse,
  MetricsResponse,
  PortfolioMetricsResponse,
  PortfolioProjectMetrics,
  ProjectCreateResponse,
  ProjectListResponse,
  ProjectSummary,
  RefreshStatus,
} from "../types/api";
import { formatPeriodLabel } from "../utils/date";

interface MetricsApiBucket {
  count?: number;
  rca?: { present?: number; missing?: number; total?: number; completion_percent?: number };
  ca?: { present?: number; missing?: number; total?: number; completion_percent?: number };
  pa?: { present?: number; missing?: number; total?: number; completion_percent?: number };
  all_three_present?: number;
}

interface RawMetricsResponse {
  project_id?: string;
  period?: {
    from?: string | null;
    to?: string | null;
    timezone?: string;
    basis?: string;
    label?: string;
  };
  metrics?: {
    production?: MetricsApiBucket;
    uat?: MetricsApiBucket;
    unknown?: MetricsApiBucket;
  };
  last_refreshed_at?: string | null;
}

const EMPTY_METRIC: EnvironmentMetric = {
  count: 0,
  rca: { present: 0, missing: 0, total: 0 },
  ca: { present: 0, missing: 0, total: 0 },
  pa: { present: 0, missing: 0, total: 0 },
  all_three_present: 0,
};

function normalizeMetric(metric?: MetricsApiBucket): EnvironmentMetric {
  if (!metric) return { ...EMPTY_METRIC, rca: { ...EMPTY_METRIC.rca }, ca: { ...EMPTY_METRIC.ca }, pa: { ...EMPTY_METRIC.pa } };
  const count = Number(metric.count ?? 0);
  const normalizeField = (field?: MetricsApiBucket["rca"]) => {
    const present = Number(field?.present ?? 0);
    const total = Number(field?.total ?? count);
    return {
      present,
      missing: Number(field?.missing ?? Math.max(total - present, 0)),
      total,
      completion_percent: field?.completion_percent,
    };
  };
  return {
    count,
    rca: normalizeField(metric.rca),
    ca: normalizeField(metric.ca),
    pa: normalizeField(metric.pa),
    all_three_present: Number(metric.all_three_present ?? 0),
  };
}

function normalizeMetricsResponse(
  response: RawMetricsResponse,
  requestedFrom: string,
  requestedTo: string,
): MetricsResponse {
  const from = response.period?.from ?? requestedFrom;
  const to = response.period?.to ?? requestedTo;

  return {
    project_id: response.project_id,
    period: {
      from,
      to,
      timezone: response.period?.timezone ?? "Asia/Kolkata",
      basis: response.period?.basis ?? "created_at",
      label: response.period?.label ?? formatPeriodLabel(from, to),
    },
    metrics: {
      production: normalizeMetric(response.metrics?.production),
      uat: normalizeMetric(response.metrics?.uat),
      unknown: normalizeMetric(response.metrics?.unknown),
    },
    last_refreshed_at: response.last_refreshed_at ?? null,
  };
}

function normalizeProject(project: Partial<ProjectSummary>): ProjectSummary {
  return {
    project_id: String(project.project_id ?? ""),
    clickup_id: String(project.clickup_id ?? ""),
    name: String(project.name ?? "Unnamed project"),
    scope_type: project.scope_type === "folder" || project.scope_type === "list" ? project.scope_type : "space",
    status: String(project.status ?? "active"),
    warnings: Array.isArray(project.warnings) ? project.warnings : [],
    last_successful_sync: project.last_successful_sync ?? null,
    created_at: project.created_at ?? null,
  };
}

export function fetchMeta(signal?: AbortSignal) {
  return apiRequest<MetaResponse>("/meta", { signal });
}

export async function fetchProjects(signal?: AbortSignal): Promise<ProjectListResponse> {
  const response = await apiRequest<ProjectListResponse | ProjectSummary[]>("/projects", { signal });
  const items = Array.isArray(response) ? response : response.items ?? [];
  return { items: items.map(normalizeProject) };
}

export async function fetchProject(projectId: string, signal?: AbortSignal): Promise<ProjectSummary> {
  const response = await apiRequest<ProjectSummary | { project: ProjectSummary }>(
    `/projects/${encodeURIComponent(projectId)}`,
    { signal },
  );
  return normalizeProject("project" in response ? response.project : response);
}

export async function createProject(clickupId: string): Promise<ProjectCreateResponse> {
  const response = await apiRequest<ProjectCreateResponse>("/projects", {
    method: "POST",
    body: JSON.stringify({ clickup_id: clickupId.trim() }),
  });
  return { ...response, project: normalizeProject(response.project) };
}

export function deleteProject(projectId: string) {
  return apiRequest<void>(`/projects/${encodeURIComponent(projectId)}`, { method: "DELETE" });
}

export async function fetchPortfolioMetrics(
  period: { from: string; to: string },
  signal?: AbortSignal,
): Promise<PortfolioMetricsResponse> {
  const query = toQueryString({ from: period.from, to: period.to });
  const response = await apiRequest<PortfolioMetricsResponse>(`/projects/metrics${query}`, { signal });
  const projects = (response.projects ?? []).map((project): PortfolioProjectMetrics => {
    const raw = project as PortfolioProjectMetrics & {
      metrics?: { production?: MetricsApiBucket; uat?: MetricsApiBucket };
    };
    return {
      ...project,
      production: normalizeMetric(raw.production ?? raw.metrics?.production),
      uat: normalizeMetric(raw.uat ?? raw.metrics?.uat),
      warnings: Array.isArray(project.warnings) ? project.warnings : [],
    };
  });
  return {
    period: response.period ?? {
      from: period.from,
      to: period.to,
      timezone: "Asia/Kolkata",
      basis: "created_at",
      label: formatPeriodLabel(period.from, period.to),
    },
    projects,
  };
}

export async function fetchMetrics(
  projectId: string,
  period: Pick<IssueFilters, "from" | "to" | "include_subtasks">,
  signal?: AbortSignal,
) {
  const query = toQueryString({
    project_id: projectId,
    from: period.from,
    to: period.to,
    include_subtasks: period.include_subtasks || null,
  });
  const response = await apiRequest<RawMetricsResponse>(`/metrics${query}`, { signal });
  return normalizeMetricsResponse(response, period.from, period.to);
}

export function fetchIssues(projectId: string, filters: IssueFilters, signal?: AbortSignal) {
  const query = toQueryString({
    project_id: projectId,
    from: filters.from,
    to: filters.to,
    environment: filters.environment === "all" ? null : filters.environment,
    status: filters.status || null,
    rca: filters.rca === "any" ? null : filters.rca,
    ca: filters.ca === "any" ? null : filters.ca,
    pa: filters.pa === "any" ? null : filters.pa,
    completion: filters.completion || null,
    search: filters.search || null,
    folder_id: filters.folder_id || null,
    list_id: filters.list_id || null,
    include_subtasks: filters.include_subtasks,
    sort: filters.sort,
    page: filters.page,
    page_size: filters.page_size,
  });
  return apiRequest<IssueListResponse>(`/issues${query}`, { signal });
}

function normalizeIssueDetail(issue: IssueDetailData): IssueDetailData {
  return {
    ...issue,
    locations: Array.isArray(issue.locations) ? issue.locations : [],
    subtasks: Array.isArray(issue.subtasks) ? issue.subtasks : [],
    parent: issue.parent ?? null,
  };
}

export function fetchIssueDetail(projectId: string, taskId: string, signal?: AbortSignal) {
  const query = toQueryString({ project_id: projectId });
  return apiRequest<IssueDetailData>(`/issues/${encodeURIComponent(taskId)}${query}`, { signal }).then(normalizeIssueDetail);
}

export function startProjectRefresh(projectId: string) {
  return apiRequest<RefreshStatus>(`/projects/${encodeURIComponent(projectId)}/refresh`, {
    method: "POST",
  });
}

export function fetchProjectRefreshStatus(projectId: string, signal?: AbortSignal) {
  return apiRequest<RefreshStatus>(`/projects/${encodeURIComponent(projectId)}/refresh/status`, {
    signal,
  });
}
