import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useProjects } from "../../api/queries";
import type { Item } from "../../api/types";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { sendJson } from "../../lib/api";

interface Preview {
  leaves: { id: string; title: string }[];
  blocked: string[];
}
interface Moved {
  undo: { project_id: string; event_ids: string[] };
  project_id: string;
  project_name: string;
}

const movePath = (itemId: string) => `/api/items/${itemId}/move/`;

/**
 * The Project dropdown on one of your own emails. It lists only your projects, warns which events the email leaves,
 * and offers Undo. People with one project never see it.
 */
export function ProjectMove({ item, onMoved, ask = false }: { item: Item; onMoved: () => void; ask?: boolean }) {
  const projects = (useProjects().data ?? []).filter((project) => project.my_role !== null);
  const toast = useToast();
  const queryClient = useQueryClient();
  const [target, setTarget] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<Error | null>(null);
  if (projects.length < 2 && !ask) return null;

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["project"] });
  const move = async (projectId: string, relink: string[] = []) =>
    sendJson<Moved>(movePath(item.id), "POST", { project_id: projectId, relink_event_ids: relink });

  const confirm = async (projectId: string) => {
    try {
      const moved = await move(projectId);
      await refresh();
      onMoved();
      toast({
        message: `Moved to ${moved.project_name}.`,
        actionLabel: "Undo",
        onAction: () => void move(moved.undo.project_id, moved.undo.event_ids).then(refresh),
      });
    } catch (failure) {
      setError(failure as Error);
    }
  };

  const choose = async (projectId: string) => {
    setTarget(projectId);
    setError(null);
    if (!projectId) return setPreview(null);
    try {
      const found = await sendJson<Preview>(movePath(item.id), "POST", { project_id: projectId, preview: true });
      // Nothing to warn about: move straight away, with Undo in the toast.
      if (!found.leaves.length && !found.blocked.length) return void confirm(projectId);
      setPreview(found);
    } catch (failure) {
      setError(failure as Error);
    }
  };

  const others = projects.filter((project) => ask || project.id !== item.project_id || item.not_relevant);
  return (
    <div className="project-move">
      <label className="field">
        {ask ? "Which project is this for?" : "Project"}
        <select value={target} onChange={(event) => void choose(event.target.value)}>
          <option value="">{ask ? "Choose a project" : item.project_name ?? "This project"}</option>
          {others.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
      </label>
      {preview && preview.blocked.length > 0 && (
        <p className="notice" role="alert">This email can't be moved: {preview.blocked.join("; ")}.</p>
      )}
      {preview && !preview.blocked.length && (
        <div className="notice" role="status">
          <p>Moving it takes it out of: {preview.leaves.map((event) => event.title).join(", ")}.</p>
          <div className="row">
            <button type="button" className="btn btn-primary" onClick={() => void confirm(target)}>Move it</button>
            <button type="button" className="btn btn-quiet" onClick={() => { setTarget(""); setPreview(null); }}>Cancel</button>
          </div>
        </div>
      )}
      {error && <Failed error={error} />}
    </div>
  );
}
