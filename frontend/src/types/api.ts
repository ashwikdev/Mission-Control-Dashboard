import type { AIAnalysisSummary } from "./ai";

export type Environment = "production" | "uat" | "unknown";
export type PresenceFilter = "any" | "present" | "missing";
export type CompletionFilter = "" | "incomplete" | "complete";
export type IssueSort = "-created_at" | "created_at" | "status" | "completeness" | "title";
export type ProjectScopeType = "space" | "folder" | "list";

export interface PresenceField {
  present: boolean;
  value?: string | null;
}

export interface IssueLocation {
  folder_id: string | null;
  folder_name: string | null;
  list_id: string | null;
  list_name: string | null;
}

export interface IssueCardData {
  task_id: string;
  custom_id: string | null;
  title: string;
  environment: Environment;
  status: string | null;
  location: IssueLocation;
  date_created_utc: string | null;
  is_subtask: boolean;
  parent_task_id: string | null;
  rca: Pick<PresenceField, "present">;
  ca: Pick<PresenceField, "present">;
  pa: Pick<PresenceField, "present">;
  ai?: AIAnalysisSummary;
}

export interface IssueDetailData extends IssueCardData {
  url: string | null;
  date_updated_utc: string | null;
  date_closed_utc: string | null;
  locations: IssueLocation[];
  rca: PresenceField;
  ca: PresenceField;
  pa: PresenceField;
  parent: IssueCardData | null;
  subtasks?: IssueCardData[] | null;
}

export interface Pagination {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface IssueListResponse {
  items: IssueCardData[];
  pagination: Pagination;
  applied_filters: Record<string, unknown>;
}

export interface FractionMetric {
  present: number;
  missing: number;
  total: number;
  completion_percent?: number;
}

export interface EnvironmentMetric {
  count: number;
  rca: FractionMetric;
  ca: FractionMetric;
  pa: FractionMetric;
  all_three_present: number;
}

export interface MetricsResponse {
  project_id?: string;
  period: {
    from: string;
    to: string;
    timezone: string;
    basis: string;
    label: string;
  };
  metrics: Record<Environment, EnvironmentMetric>;
  last_refreshed_at: string | null;
}

export interface ProjectSummary {
  project_id: string;
  clickup_id: string;
  name: string;
  scope_type: ProjectScopeType;
  status: string;
  warnings: string[];
  last_successful_sync?: string | null;
  created_at?: string | null;
}

export interface ProjectListResponse {
  items: ProjectSummary[];
}

export interface ProjectCreateResponse {
  project: ProjectSummary;
  sync: {
    project_id: string;
    state: string;
    started_at: string | null;
  };
}

export interface PortfolioProjectMetrics {
  project_id: string;
  clickup_id?: string;
  name: string;
  scope_type?: ProjectScopeType;
  status?: string;
  warnings?: string[];
  production: EnvironmentMetric;
  uat: EnvironmentMetric;
  last_refreshed_at?: string | null;
}

export interface PortfolioMetricsResponse {
  period: MetricsResponse["period"];
  projects: PortfolioProjectMetrics[];
}

export interface MetaResponse {
  last_successful_sync: string | null;
  timezone: string;
  week_starts_on: string;
  statuses: string[];
  environments: Environment[];
  locations: IssueLocation[];
  available_date_range: {
    from: string | null;
    to: string | null;
  };
  data_capabilities: Record<string, boolean>;
  warnings: string[];
  source: {
    source?: string;
    path?: string;
    schema_version?: string | null;
    space?: Record<string, unknown> | null;
    lists_scanned?: number | null;
    tasks_scanned?: number | null;
    reported_issue_count?: number | null;
    loaded_issue_count?: number | null;
    duplicate_records_removed?: number | null;
  };
  refresh: {
    enabled: boolean;
    running?: boolean;
    status_endpoint?: string;
  };
}

export interface RefreshStatus {
  project_id?: string;
  state: "idle" | "running" | "success" | "partial" | "succeeded" | "failed" | "disabled";
  started_at: string | null;
  completed_at: string | null;
  message?: string | null;
  error?: string | null;
}

export interface IssueFilters {
  from: string;
  to: string;
  environment: "all" | Environment;
  status: string;
  rca: PresenceFilter;
  ca: PresenceFilter;
  pa: PresenceFilter;
  completion: CompletionFilter;
  search: string;
  folder_id: string;
  list_id: string;
  include_subtasks: boolean;
  sort: IssueSort;
  page: number;
  page_size: number;
}
