import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, LayoutDashboard, ListFilter, Sigma } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation, useSearchParams } from "react-router-dom";
import { fetchMeta, fetchProjects } from "../api/crd";
import { ProjectsContext } from "../context/ProjectsContext";
import { formatDateTime, isStale, relativeSyncLabel } from "../utils/date";
import { DataReadinessBanner } from "./DataReadinessBanner";
import { ProjectSidebar } from "./ProjectSidebar";
import { RefreshButton } from "./RefreshButton";

export function AppShell() {
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [addDialogOpen, setAddDialogOpen] = useState(false);

  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: ({ signal }) => fetchMeta(signal),
    staleTime: 30_000,
  });
  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: ({ signal }) => fetchProjects(signal),
    staleTime: 15_000,
  });

  const projects = useMemo(() => projectsQuery.data?.items ?? [], [projectsQuery.data?.items]);
  const projectsLoading = projectsQuery.isLoading;
  const projectsError = projectsQuery.error?.message ?? null;
  const refetchProjects = projectsQuery.refetch;
  const selectedProjectId = searchParams.get("project_id");
  const selectedProject = useMemo(
    () => projects.find((project) => project.project_id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  );

  useEffect(() => {
    if (!selectedProjectId || projectsQuery.isLoading) return;
    if (projects.some((project) => project.project_id === selectedProjectId)) return;
    const next = new URLSearchParams(searchParams);
    next.delete("project_id");
    setSearchParams(next, { replace: true });
  }, [projects, projectsQuery.isLoading, searchParams, selectedProjectId, setSearchParams]);

  const selectProject = useCallback(
    (projectId: string | null) => {
      const next = new URLSearchParams(searchParams);
      if (projectId) next.set("project_id", projectId);
      else next.delete("project_id");
      next.delete("page");
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  const meta = metaQuery.data;
  const syncTime = selectedProject?.last_successful_sync ?? meta?.last_successful_sync ?? null;
  const stale = isStale(syncTime);
  const currentSearch = location.search;

  const contextValue = useMemo(
    () => ({
      projects,
      projectsLoading,
      projectsError,
      selectedProjectId,
      selectedProject,
      selectProject,
      openAddProject: () => setAddDialogOpen(true),
      retryProjects: () => void refetchProjects(),
    }),
    [projects, projectsError, projectsLoading, refetchProjects, selectProject, selectedProject, selectedProjectId],
  );

  return (
    <ProjectsContext.Provider value={contextValue}>
      <div className="app-shell">
        <header className="app-header">
          <div className="header-inner">
            <NavLink className="brand" to={{ pathname: "/", search: currentSearch }} aria-label="CRD Control Center overview">
              <span className="brand-mark" aria-hidden="true">
                <Sigma />
              </span>
              <span>
                <strong>CRD Control Center</strong>
                <small>Multi-project defect reporting</small>
              </span>
            </NavLink>

            <nav className="primary-nav" aria-label="Primary navigation">
              <NavLink to={{ pathname: "/", search: currentSearch }} end>
                <LayoutDashboard size={17} aria-hidden="true" />
                Overview
              </NavLink>
              <NavLink to={{ pathname: "/issues", search: currentSearch }}>
                <ListFilter size={17} aria-hidden="true" />
                Issues
              </NavLink>
            </nav>

            <div className="header-actions">
              <div
                className={`sync-status ${stale ? "is-stale" : ""}`}
                title={formatDateTime(syncTime, "Sync time unavailable")}
              >
                {stale && <AlertTriangle size={15} aria-hidden="true" />}
                <span>{relativeSyncLabel(syncTime)}</span>
                <small>{selectedProject?.name ?? "Portfolio mode"}</small>
              </div>
              <RefreshButton
                projectId={selectedProjectId}
                enabled={meta?.refresh?.enabled ?? true}
              />
            </div>
          </div>
        </header>

        <div className="workspace-shell">
          <ProjectSidebar
            projects={projects}
            selectedProjectId={selectedProjectId}
            loading={projectsLoading}
            error={projectsError}
            addDialogOpen={addDialogOpen}
            onAddDialogOpenChange={setAddDialogOpen}
            onSelect={selectProject}
            onRetry={() => void refetchProjects()}
          />

          <div className="workspace-content">
            {meta && (meta.warnings ?? []).length > 0 && (
              <div className="global-banner-wrap">
                <DataReadinessBanner meta={meta} />
              </div>
            )}

            <Outlet />

            <footer className="app-footer">
              <span>CRD Dashboard · Asia/Kolkata reporting</span>
              <span>Frontend reads only the FastAPI V4 contract</span>
            </footer>
          </div>
        </div>
      </div>
    </ProjectsContext.Provider>
  );
}
