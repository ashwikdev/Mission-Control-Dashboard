import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  FolderKanban,
  LoaderCircle,
  MoreHorizontal,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { createProject, deleteProject } from "../api/crd";
import type { ProjectListResponse, ProjectSummary } from "../types/api";

interface ProjectSidebarProps {
  projects: ProjectSummary[];
  selectedProjectId: string | null;
  loading: boolean;
  error: string | null;
  addDialogOpen: boolean;
  onAddDialogOpenChange: (open: boolean) => void;
  onSelect: (projectId: string | null) => void;
  onRetry: () => void;
}

function projectStatusLabel(status: string) {
  const normalized = status.replaceAll("_", " ");
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function ProjectStatus({ project }: { project: ProjectSummary }) {
  const status = project.status.toLowerCase();
  const running = status.includes("sync");
  const warning = status.includes("warning") || status.includes("error") || project.warnings.length > 0;

  return (
    <span
      className={`project-status ${running ? "is-running" : ""} ${warning ? "is-warning" : ""}`}
      title={project.warnings[0] ?? projectStatusLabel(project.status)}
    >
      {running ? <LoaderCircle className="spin" aria-hidden="true" /> : warning ? <AlertTriangle aria-hidden="true" /> : null}
      <span>{projectStatusLabel(project.status)}</span>
    </span>
  );
}

function AddProjectDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (project: ProjectSummary) => void;
}) {
  const queryClient = useQueryClient();
  const titleId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [clickupId, setClickupId] = useState("");

  const mutation = useMutation({
    mutationFn: createProject,
    onSuccess: (response) => {
      queryClient.setQueryData<ProjectListResponse>(["projects"], (current) => ({
        items: [
          ...(current?.items ?? []).filter(
            (project) => project.project_id !== response.project.project_id,
          ),
          response.project,
        ],
      }));
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["portfolio-metrics"] });
      onCreated(response.project);
      setClickupId("");
      onOpenChange(false);
    },
  });

  useEffect(() => {
    if (!open) return;
    const frame = window.requestAnimationFrame(() => inputRef.current?.focus());
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !mutation.isPending) onOpenChange(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(frame);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [mutation.isPending, onOpenChange, open]);

  if (!open) return null;

  const valid = /^\d+$/.test(clickupId.trim());

  return (
    <div className="modal-backdrop" role="presentation">
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <header className="modal-header">
          <div>
            <span className="eyebrow">Project onboarding</span>
            <h2 id={titleId}>Add ClickUp project</h2>
          </div>
          <button
            className="icon-button"
            type="button"
            aria-label="Close add project dialog"
            disabled={mutation.isPending}
            onClick={() => onOpenChange(false)}
          >
            <X aria-hidden="true" />
          </button>
        </header>

        <form
          className="project-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (valid && !mutation.isPending) mutation.mutate(clickupId);
          }}
        >
          <label htmlFor="clickup-project-id">
            ClickUp ID
            <input
              id="clickup-project-id"
              ref={inputRef}
              inputMode="numeric"
              autoComplete="off"
              placeholder="Space, Folder, or List ID"
              value={clickupId}
              disabled={mutation.isPending}
              onChange={(event) => setClickupId(event.target.value)}
            />
            <small>Enter one Space, Folder, or List ID. The backend discovers everything else.</small>
          </label>

          {mutation.isError && (
            <p className="form-error" role="alert">
              {mutation.error.message}
            </p>
          )}

          <div className="modal-actions">
            <button
              className="button button-ghost"
              type="button"
              disabled={mutation.isPending}
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </button>
            <button className="button button-primary" type="submit" disabled={!valid || mutation.isPending}>
              {mutation.isPending && <LoaderCircle className="spin" size={16} aria-hidden="true" />}
              {mutation.isPending ? "Validating ClickUp project…" : "Add project"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function DeleteProjectDialog({
  project,
  onClose,
  onDeleted,
}: {
  project: ProjectSummary;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const queryClient = useQueryClient();
  const titleId = useId();
  const mutation = useMutation({
    mutationFn: () => deleteProject(project.project_id),
    onSuccess: () => {
      queryClient.setQueryData<ProjectListResponse>(["projects"], (current) => ({
        items: (current?.items ?? []).filter((item) => item.project_id !== project.project_id),
      }));
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["portfolio-metrics"] });
      void queryClient.removeQueries({ queryKey: ["project", project.project_id] });
      void queryClient.removeQueries({ queryKey: ["metrics", project.project_id] });
      void queryClient.removeQueries({ queryKey: ["issues", project.project_id] });
      onDeleted();
    },
  });

  return (
    <div className="modal-backdrop" role="presentation">
      <section className="modal-card modal-card-danger" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <header className="modal-header">
          <div>
            <span className="eyebrow">Remove local project</span>
            <h2 id={titleId}>Delete {project.name}?</h2>
          </div>
          <button className="icon-button" type="button" aria-label="Close delete dialog" onClick={onClose}>
            <X aria-hidden="true" />
          </button>
        </header>
        <p>
          This removes the project and its stored dashboard data from CRD Control Center. It does
          not delete anything from ClickUp. The project can be added again later using its ClickUp
          ID.
        </p>
        {mutation.isError && <p className="form-error">{mutation.error.message}</p>}
        <div className="modal-actions">
          <button className="button button-ghost" type="button" disabled={mutation.isPending} onClick={onClose}>
            Cancel
          </button>
          <button className="button button-danger" type="button" disabled={mutation.isPending} onClick={() => mutation.mutate()}>
            {mutation.isPending ? <LoaderCircle className="spin" size={16} aria-hidden="true" /> : <Trash2 size={16} aria-hidden="true" />}
            {mutation.isPending ? "Deleting…" : "Delete project"}
          </button>
        </div>
      </section>
    </div>
  );
}

export function ProjectSidebar({
  projects,
  selectedProjectId,
  loading,
  error,
  addDialogOpen,
  onAddDialogOpenChange,
  onSelect,
  onRetry,
}: ProjectSidebarProps) {
  const [menuProjectId, setMenuProjectId] = useState<string | null>(null);
  const [deleteProjectTarget, setDeleteProjectTarget] = useState<ProjectSummary | null>(null);

  return (
    <>
      <aside className="project-sidebar" aria-label="Projects">
        <div className="project-sidebar-header">
          <div>
            <span className="eyebrow">Workspace</span>
            <h2>Projects</h2>
          </div>
          <button className="icon-button" type="button" aria-label="Add project" onClick={() => onAddDialogOpenChange(true)}>
            <Plus aria-hidden="true" />
          </button>
        </div>

        <button
          className={`project-row project-row-all ${selectedProjectId === null ? "is-active" : ""}`}
          type="button"
          onClick={() => onSelect(null)}
        >
          <span className="project-icon"><FolderKanban aria-hidden="true" /></span>
          <span className="project-row-copy">
            <strong>All projects</strong>
            <small>Portfolio overview</small>
          </span>
        </button>

        <div className="project-list" aria-live="polite">
          {loading && [0, 1, 2].map((item) => <div className="project-row-skeleton" key={item} />)}
          {error && (
            <div className="project-sidebar-error" role="alert">
              <p>{error}</p>
              <button className="button button-ghost" type="button" onClick={onRetry}>Retry</button>
            </div>
          )}
          {!loading && !error && projects.length === 0 && (
            <div className="project-sidebar-empty">
              <FolderKanban aria-hidden="true" />
              <strong>No projects added</strong>
              <button className="button button-primary" type="button" onClick={() => onAddDialogOpenChange(true)}>
                <Plus size={16} aria-hidden="true" /> Add project
              </button>
            </div>
          )}
          {projects.map((project) => (
            <div className="project-row-wrap" key={project.project_id}>
              <button
                className={`project-row ${selectedProjectId === project.project_id ? "is-active" : ""}`}
                type="button"
                aria-current={selectedProjectId === project.project_id ? "page" : undefined}
                onClick={() => onSelect(project.project_id)}
              >
                <span className="project-icon">{project.name.slice(0, 1).toUpperCase()}</span>
                <span className="project-row-copy">
                  <strong>{project.name}</strong>
                  <small>{project.scope_type} · {project.clickup_id}</small>
                  <ProjectStatus project={project} />
                </span>
              </button>
              <button
                className="project-menu-button"
                type="button"
                aria-label={`Project actions for ${project.name}`}
                aria-expanded={menuProjectId === project.project_id}
                onClick={() => setMenuProjectId((current) => current === project.project_id ? null : project.project_id)}
              >
                <MoreHorizontal aria-hidden="true" />
              </button>
              {menuProjectId === project.project_id && (
                <div className="project-row-menu">
                  <button
                    type="button"
                    onClick={() => {
                      setMenuProjectId(null);
                      setDeleteProjectTarget(project);
                    }}
                  >
                    <Trash2 size={15} aria-hidden="true" /> Delete project
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </aside>

      <AddProjectDialog
        open={addDialogOpen}
        onOpenChange={onAddDialogOpenChange}
        onCreated={(project) => onSelect(project.project_id)}
      />
      {deleteProjectTarget && (
        <DeleteProjectDialog
          project={deleteProjectTarget}
          onClose={() => setDeleteProjectTarget(null)}
          onDeleted={() => {
            if (selectedProjectId === deleteProjectTarget.project_id) onSelect(null);
            setDeleteProjectTarget(null);
          }}
        />
      )}
    </>
  );
}
