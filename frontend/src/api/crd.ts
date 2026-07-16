import { apiRequest, toQueryString } from "./client";
import type {
  EnvironmentMetric,
  IssueDetailData,
  IssueFilters,
  IssueListResponse,
  MetaResponse,
  MetricsResponse,
  RefreshStatus,
} from "../types/api";
import { formatPeriodLabel } from "../utils/date";

interface MetricsApiBucket {
  count: number;
  rca: { present: number; missing: number; total?: number };
  ca: { present: number; missing: number; total?: number };
  pa: { present: number; missing: number; total?: number };
  all_three_present: number;
}

interface RawMetricsResponse {
  period: {
    from: string | null;
    to: string | null;
    timezone?: string;
    basis?: string;
    label?: string;
  };
  metrics: {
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
  if (!metric) return EMPTY_METRIC;
  return {
    count: metric.count,
    rca: { ...metric.rca, total: metric.rca.total ?? metric.count },
    ca: { ...metric.ca, total: metric.ca.total ?? metric.count },
    pa: { ...metric.pa, total: metric.pa.total ?? metric.count },
    all_three_present: metric.all_three_present,
  };
}

function normalizeMetricsResponse(
  response: RawMetricsResponse,
  requestedFrom: string,
  requestedTo: string,
): MetricsResponse {
  const from = response.period.from ?? requestedFrom;
  const to = response.period.to ?? requestedTo;

  return {
    period: {
      from,
      to,
      timezone: response.period.timezone ?? "Asia/Kolkata",
      basis: response.period.basis ?? "created_at",
      label: response.period.label ?? formatPeriodLabel(from, to),
    },
    metrics: {
      production: normalizeMetric(response.metrics.production),
      uat: normalizeMetric(response.metrics.uat),
      unknown: normalizeMetric(response.metrics.unknown),
    },
    last_refreshed_at: response.last_refreshed_at ?? null,
  };
}

export function fetchMeta(signal?: AbortSignal) {
  return apiRequest<MetaResponse>("/meta", { signal });
}

export async function fetchMetrics(
  period: Pick<IssueFilters, "from" | "to" | "include_subtasks">,
  signal?: AbortSignal,
) {
  // The current FastAPI metrics contract accepts an exclusive local-date range.
  // It always excludes subtasks server-side, so only supported parameters are sent.
  const query = toQueryString({
    from: period.from,
    to: period.to,
  });
  const response = await apiRequest<RawMetricsResponse>(`/metrics${query}`, { signal });
  return normalizeMetricsResponse(response, period.from, period.to);
}

export function fetchIssues(filters: IssueFilters, signal?: AbortSignal) {
  const query = toQueryString({
    from: filters.from,
    to: filters.to,
    environment: filters.environment === "all" ? null : filters.environment,
    status: filters.status || null,
    rca: filters.rca === "any" ? null : filters.rca,
    ca: filters.ca === "any" ? null : filters.ca,
    pa: filters.pa === "any" ? null : filters.pa,
    completion: filters.completion || null,
    search: filters.search || null,
    include_subtasks: filters.include_subtasks,
    sort: filters.sort,
    page: filters.page,
    page_size: filters.page_size,
  });
  return apiRequest<IssueListResponse>(`/issues${query}`, { signal });
}

export function fetchIssueDetail(taskId: string, signal?: AbortSignal) {
  return apiRequest<IssueDetailData>(`/issues/${encodeURIComponent(taskId)}`, { signal });
}

export function startRefresh() {
  return apiRequest<RefreshStatus>("/refresh", { method: "POST" });
}

export function fetchRefreshStatus(signal?: AbortSignal) {
  return apiRequest<RefreshStatus>("/refresh/status", { signal });
}
