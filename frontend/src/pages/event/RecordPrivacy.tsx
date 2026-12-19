import { projectPath, useProjectMutation } from "../../api/queries";
import type { TimelineEntry } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { sendJson } from "../../lib/api";

/** A lock on records only you can see. Colleagues never see this tag, or any sign of the record. */
export function PrivateTag({ entry }: { entry: TimelineEntry }) {
  if (!entry.private) return null;
  return <span className="tag tag-private" title="Only you can see this. Colleagues see no sign of it.">🔒 Only you</span>;
}

/** Who a record belongs to, and for your own records, whether colleagues can see it. */
export function RecordPrivacy({ entry, readOnly }: { entry: TimelineEntry; readOnly: boolean }) {
  const project = useProject();
  const toast = useToast();
  const change = useProjectMutation(project.id, (keepPrivate: boolean) =>
    sendJson(projectPath(project.id, `items/${entry.id}/privacy/`), "POST", { private: keepPrivate }),
  );
  if (entry.kind === "deadline") return null;
  if (!entry.mine) return <p className="small quiet">Filed by {entry.owner}</p>;
  const flip = (keepPrivate: boolean) =>
    change.mutate(keepPrivate, {
      onSuccess: () => toast({ message: keepPrivate ? "Now only you can see it." : "Shared with the project.", onAction: () => change.mutate(!keepPrivate) }),
    });
  return (
    <div className="record-privacy">
      <p className="small quiet">
        {entry.private ? "Only you can see this record. Colleagues see no sign of it." : "Yours, shared with the project."}
      </p>
      {!readOnly && (
        <button type="button" className="btn btn-quiet" disabled={change.isPending} onClick={() => flip(!entry.private)}>
          {entry.private ? "Share with the project" : "Make private"}
        </button>
      )}
      {change.isError && <Failed error={change.error} />}
    </div>
  );
}
