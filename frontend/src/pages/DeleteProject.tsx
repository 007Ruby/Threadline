import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { projectPath, useDeletedProjects } from "../api/queries";
import type { DeletedProject, Project } from "../api/types";
import { HoldButton } from "../app/HoldButton";
import { LoadingButton } from "../app/LoadingButton";
import { Failed } from "../app/Status";
import { useToast } from "../app/Toast";
import { formatDate } from "../data/dates";
import { sendJson } from "../lib/api";

/** For managers. The project closes for everyone, and its records are kept so it can be restored. */
export function DeleteProject({ project }: { project: Project }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const remove = useMutation({
    mutationFn: () => sendJson(projectPath(project.id), "DELETE"),
    onSuccess: async () => {
      // The list first, so nothing is looked up in the project that's gone.
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      navigate("/");
      toast({ message: `Deleted “${project.name}”. You can restore it from Settings.` });
    },
  });
  return (
    <section className="panel" aria-label="Delete project">
      <h2>Delete this project</h2>
      <p className="quiet small">
        {project.name} closes for everyone on it, not only you. Its records are kept, and a manager can restore it from Settings.
      </p>
      {remove.isError && <Failed error={remove.error} />}
      <div><HoldButton label={`delete ${project.name}`} disabled={remove.isPending} onConfirm={() => remove.mutate()}>Delete project</HoldButton></div>
    </section>
  );
}

/** Deleted projects this person can bring back. Shows nothing when there are none. */
export function DeletedProjects() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const deleted = useDeletedProjects();
  const restore = useMutation({
    mutationFn: (project: DeletedProject) => sendJson(projectPath(project.id, "restore/"), "POST"),
    onSuccess: async (_, project) => {
      toast({ message: `Restored “${project.name}”. It's back in your project list.` });
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
  if (deleted.isError) return <Failed error={deleted.error} />;
  if (!deleted.data?.length) return null;
  return (
    <section className="panel" aria-label="Deleted projects">
      <h2>Deleted projects</h2>
      <p className="quiet small">Restoring one opens it again for everyone who was on it, with all its records.</p>
      {restore.isError && <Failed error={restore.error} />}
      <ul className="bin-list">
        {deleted.data.map((project) => (
          <li key={project.id} className="bin-row">
            <div className="bin-text">
              <span className="bin-title">{project.name}</span>
              <p className="quiet small">Deleted {formatDate(project.deleted_at.slice(0, 10))}{project.deleted_by && ` by ${project.deleted_by}`}</p>
            </div>
            <LoadingButton type="button" aria-label={`Restore ${project.name}`} pending={restore.isPending && restore.variables.id === project.id} onClick={() => restore.mutate(project)}>Restore</LoadingButton>
          </li>
        ))}
      </ul>
    </section>
  );
}
