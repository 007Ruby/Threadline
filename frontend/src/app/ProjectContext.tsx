import { createContext, useContext, type ReactNode } from "react";
import type { Project } from "../api/types";

const ProjectContext = createContext<Project | null>(null);

export function ProjectProvider({ project, children }: { project: Project; children: ReactNode }) {
  return <ProjectContext.Provider value={project}>{children}</ProjectContext.Provider>;
}

/** The open project, or null when the person isn't in one. Only for pages that work without a project. */
export const useAnyProject = () => useContext(ProjectContext);

export function useProject(): Project {
  const project = useContext(ProjectContext);
  if (!project) throw new Error("useProject must be used inside ProjectProvider");
  return project;
}
