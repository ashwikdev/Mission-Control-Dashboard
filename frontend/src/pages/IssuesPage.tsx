import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { Filter, FolderKanban, Inbox, Plus, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { fetchIssueDetail, fetchIssues, fetchMeta } from "../api/crd";
import { fetchIssueAIAnalysis, requestIssueAIAnalysis } from "../api/ai";
import type { AIAnalysisResult } from "../types/ai";
import { ErrorState } from "../components/ErrorState";
import { IssueCard } from "../components/IssueCard";
import { IssueDetailDrawer } from "../components/IssueDetailDrawer";
import { IssueFiltersPanel } from "../components/IssueFiltersPanel";
import { IssueListSkeleton } from "../components/LoadingStates";
import { Pagination } from "../components/Pagination";
import { useProjectsContext } from "../context/ProjectsContext";
import { useIssueFilters } from "../hooks/useIssueFilters";
import { formatPeriodLabel } from "../utils/date";
import { pluralize } from "../utils/format";

export function IssuesPage() {
  const { filters, setFilter, setPeriod, clearFilters, activeFilterCount } = useIssueFilters();
  const { selectedProjectId, selectedProject, projects, projectsLoading, openAddProject } = useProjectsContext();
  const { taskId } = useParams<{ taskId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const cardRefs = useRef(new Map<string, HTMLButtonElement>());
  const [returnFocusElement, setReturnFocusElement] = useState<HTMLElement | null>(null);

  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: ({ signal }) => fetchMeta(signal),
    staleTime: 30_000,
  });
  const issuesQuery = useQuery({
    queryKey: ["issues", selectedProjectId, filters],
    queryFn: ({ signal }) => fetchIssues(selectedProjectId!, filters, signal),
    enabled: Boolean(selectedProjectId),
    placeholderData: keepPreviousData,
  });
  const detailQuery = useQuery({
    queryKey: ["issue", selectedProjectId, taskId],
    queryFn: ({ signal }) => fetchIssueDetail(selectedProjectId!, taskId!, signal),
    enabled: Boolean(selectedProjectId && taskId),
  });
  const aiQuery = useQuery({
    queryKey: ["issue-ai", selectedProjectId, taskId],
    queryFn: ({ signal }) => fetchIssueAIAnalysis(selectedProjectId!, taskId!, signal),
    enabled: Boolean(selectedProjectId && taskId),
    refetchInterval: (query) => {
      const status = (query.state.data as AIAnalysisResult | undefined)?.status;
      return status && ["queued", "collecting_context", "scoring", "generating", "validating"].includes(status)
        ? 3_000
        : false;
    },
  });
  const aiRequest = useMutation({
    mutationFn: () => requestIssueAIAnalysis(selectedProjectId!, taskId!),
    onSuccess: async () => {
      await Promise.all([aiQuery.refetch(), issuesQuery.refetch()]);
    },
  });

  useEffect(() => {
    const pagination = issuesQuery.data?.pagination;
    if (!pagination || pagination.total_pages === 0) return;
    if (filters.page > pagination.total_pages) setFilter("page", pagination.total_pages);
  }, [filters.page, issuesQuery.data?.pagination, setFilter]);

  const openIssue = useCallback(
    (id: string) => {
      setReturnFocusElement(cardRefs.current.get(id) ?? null);
      void navigate({ pathname: `/issues/${id}`, search: location.search });
    },
    [location.search, navigate],
  );

  const closeDrawer = useCallback(() => {
    void navigate({ pathname: "/issues", search: location.search });
  }, [location.search, navigate]);

  const selectRelated = useCallback(
    (id: string) => {
      void navigate({ pathname: `/issues/${id}`, search: location.search }, { replace: true });
    },
    [location.search, navigate],
  );

  if (!projectsLoading && projects.length === 0) {
    return (
      <main className="page-shell issues-page">
        <section className="first-project-empty">
          <span className="empty-state-icon"><FolderKanban aria-hidden="true" /></span>
          <h1>Add a project before browsing issues</h1>
          <p>Issue browsing is project-scoped in Version 4.</p>
          <button className="button button-primary" type="button" onClick={openAddProject}>
            <Plus size={16} aria-hidden="true" /> Add project
          </button>
        </section>
      </main>
    );
  }

  if (!selectedProjectId) {
    return (
      <main className="page-shell issues-page">
        <section className="project-required-state">
          <FolderKanban aria-hidden="true" />
          <h1>Select a project to browse issues</h1>
          <p>Use the Projects sidebar. Your current date range will remain active.</p>
        </section>
      </main>
    );
  }

  if (metaQuery.isLoading) {
    return <main className="page-shell issues-page"><IssueListSkeleton /></main>;
  }

  if (metaQuery.isError || !metaQuery.data) {
    return (
      <main className="page-shell issues-page">
        <ErrorState
          title="Filter metadata is unavailable"
          message={metaQuery.error?.message ?? "The API did not return metadata."}
          onRetry={() => void metaQuery.refetch()}
        />
      </main>
    );
  }

  const pagination = issuesQuery.data?.pagination;

  return (
    <main className="page-shell issues-page">
      <section className="page-heading issues-heading compact-page-heading">
        <div>
          <span className="eyebrow">Issue explorer</span>
          <h1>{selectedProject?.name ?? "Selected project"} issues</h1>
          <p>
            {formatPeriodLabel(filters.from, filters.to)} · end date exclusive · subtasks {filters.include_subtasks ? "included" : "excluded"}
          </p>
        </div>
        <button
          className="button button-secondary mobile-filter-button"
          type="button"
          aria-expanded={mobileFiltersOpen}
          onClick={() => setMobileFiltersOpen(true)}
        >
          <Filter size={16} aria-hidden="true" /> Filters
          {activeFilterCount > 0 && <span>{activeFilterCount}</span>}
        </button>
      </section>

      <div className="issues-layout">
        {mobileFiltersOpen && (
          <button className="mobile-filter-backdrop" type="button" aria-label="Close filters" onClick={() => setMobileFiltersOpen(false)} />
        )}
        <div className={`filters-column ${mobileFiltersOpen ? "is-open" : ""}`}>
          <button className="mobile-filter-close icon-button" type="button" aria-label="Close filters" onClick={() => setMobileFiltersOpen(false)}>
            <X aria-hidden="true" />
          </button>
          <IssueFiltersPanel
            meta={metaQuery.data}
            filters={filters}
            activeFilterCount={activeFilterCount}
            setFilter={setFilter}
            setPeriod={setPeriod}
            clearFilters={clearFilters}
          />
        </div>

        <section className="issues-results" aria-labelledby="issue-results-title">
          <div className="results-toolbar">
            <div>
              <h2 id="issue-results-title">{pagination?.total_items ?? 0} {pluralize(pagination?.total_items ?? 0, "issue")}</h2>
              <span>Page {pagination?.page ?? filters.page}{pagination?.total_pages ? ` of ${pagination.total_pages}` : ""}</span>
            </div>
            {issuesQuery.isFetching && !issuesQuery.isLoading && <span className="inline-loading" role="status">Updating results…</span>}
          </div>

          {issuesQuery.isLoading && <IssueListSkeleton />}
          {issuesQuery.isError && (
            <ErrorState title="Issues could not be loaded" message={issuesQuery.error.message} onRetry={() => void issuesQuery.refetch()} />
          )}
          {issuesQuery.data && issuesQuery.data.items.length === 0 && (
            <div className="empty-results">
              <Inbox size={38} aria-hidden="true" />
              <h2>No issues match these filters</h2>
              <p>No records were returned for {formatPeriodLabel(filters.from, filters.to)} and the current filter combination.</p>
              <button className="button button-secondary" type="button" onClick={clearFilters}>Clear filters</button>
            </div>
          )}
          {issuesQuery.data && issuesQuery.data.items.length > 0 && (
            <div className={`issue-list ${issuesQuery.isFetching ? "is-updating" : ""}`}>
              {issuesQuery.data.items.map((issue) => (
                <IssueCard
                  issue={issue}
                  key={issue.task_id}
                  onOpen={() => openIssue(issue.task_id)}
                  ref={(node) => {
                    if (node) cardRefs.current.set(issue.task_id, node);
                    else cardRefs.current.delete(issue.task_id);
                  }}
                />
              ))}
            </div>
          )}

          {pagination && <Pagination pagination={pagination} onPageChange={(page) => setFilter("page", page)} />}
        </section>
      </div>

      {taskId && (
        <IssueDetailDrawer
          taskId={taskId}
          issue={detailQuery.data}
          isLoading={detailQuery.isLoading}
          error={detailQuery.error?.message}
          aiAnalysis={aiQuery.data}
          aiLoading={aiQuery.isLoading}
          aiError={aiQuery.error?.message}
          onRequestAIAnalysis={() => aiRequest.mutate()}
          aiRequestLoading={aiRequest.isPending}
          returnFocusElement={returnFocusElement}
          onClose={closeDrawer}
          onSelectRelated={selectRelated}
        />
      )}
    </main>
  );
}
