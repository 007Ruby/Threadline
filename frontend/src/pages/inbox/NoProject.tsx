import { useEffect, type RefObject } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { Item } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { sendJson } from "../../lib/api";
import type { PlacementCommands } from "./ItemPlacement";

/** For an email waiting for a project that belongs to none of them: set it aside, with Undo. */
export function NoProject({ item, onDone, commands }: { item: Item; onDone: () => void; commands: RefObject<PlacementCommands> }) {
  const project = useProject();
  const toast = useToast();
  const mark = useProjectMutation(project.id, (action: "not-relevant" | "relevant") =>
    sendJson(projectPath(item.project_id ?? project.id, `items/${item.id}/${action}/`), "POST"),
  );
  const setAside = () => {
    mark.mutateAsync("not-relevant").then(() => {
      toast({ message: `Marked “${item.title}” not relevant.`, onAction: () => mark.mutate("relevant") });
      onDone();
    }, () => undefined);
  };
  // The N shortcut works here too.
  useEffect(() => {
    commands.current = { notRelevant: setAside };
    return () => {
      commands.current = {};
    };
  });
  return (
    <div className="placement">
      {mark.isError && <Failed error={mark.error} />}
      <div className="row">
        <button type="button" className="btn" disabled={mark.isPending} onClick={setAside}>Not relevant</button>
        <span className="quiet small">It isn't about any of your projects.</span>
      </div>
    </div>
  );
}
