import { createContext, useContext } from "react";
import type { ProjectSummary } from "../types/api";

export interface ProjectsContextValue {
  projects: ProjectSummary[];
  projectsLoading: boolean;
  projectsError: string | null;
  selectedProjectId: string | null;
  selectedProject: ProjectSummary | null;
  selectProject: (projectId: string | null) => void;
  openAddProject: () => void;
  retryProjects: () => void;
}

export const ProjectsContext = createContext<ProjectsContextValue | null>(null);

export function useProjectsContext() {
  const value = useContext(ProjectsContext);
  if (!value) throw new Error("useProjectsContext must be used inside ProjectsContext.Provider");
  return value;
}
