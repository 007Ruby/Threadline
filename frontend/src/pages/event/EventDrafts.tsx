import { Link, useNavigate } from "react-router-dom";
import { projectPath, useEventDrafts, useProjectMutation } from "../../api/queries";
import type { Draft } from "../../api/types";
import { HoldButton } from "../../app/HoldButton";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { KIND_LABEL, KIND_NOUN } from "../drafting/DraftPage";

const STATUS = { writing: "Being written", ready: "Draft", failed: "Couldn't be written" } as const;

/** Write claim and Write RFI: start the draft and open it straight away. The AI writes while the page loads. */
export function WriteButtons({ eventId }: { eventId: string }) {
  const project = useProject();
  const navigate = useNavigate();
  const start = useProjectMutation(project.id, (kind: "claim" | "rfi") =>
    sendJson<Draft>(projectPath(project.id, `events/${eventId}/drafts/`), "POST", { kind }),
  );
  const write = (kind: "claim" | "rfi") => start.mutate(kind, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) });
  return (
    <>
      <LoadingButton type="button" className="btn btn-primary" pending={start.isPending && start.variables === "claim"} onClick={() => write("claim")}>Write claim</LoadingButton>
      <LoadingButton type="button" className="btn" pending={start.isPending && start.variables === "rfi"} onClick={() => write("rfi")}>Write RFI</LoadingButton>
      {start.isError && <Failed error={start.error} />}
    </>
  );
}

/** Your saved claims and RFIs on this event, and your responses to emails filed here. They're private to you. */
export function EventDrafts({ eventId }: { eventId: string }) {
  const project = useProject();
  const drafts = useEventDrafts(project.id, eventId);
  const remove = useProjectMutation(project.id, (draftId: string) => sendJson(projectPath(project.id, `drafts/${draftId}/`), "DELETE"));
  if (!drafts.data?.length && !drafts.isError) return null;
  return (
    <section className="stack" aria-label="Claims, RFIs and responses">
      <h2>Claims, RFIs and responses</h2>
      {drafts.isError && <Failed error={drafts.error} />}
      <ul className="member-list">
        {drafts.data?.map((draft) => (
          <li key={draft.id} className="row">
            <span className="tag">{KIND_LABEL[draft.kind]}</span>
            <Link className="doc-name" to={`/drafts/${draft.id}`}>{draft.title || `Untitled ${KIND_NOUN[draft.kind]}`}</Link>
            <span className="quiet small">{draft.follow_up ? "Follow-up, " : ""}{STATUS[draft.status]}, started {formatDate(draft.created_at.slice(0, 10))}</span>
            <HoldButton label={`delete ${draft.title || "this draft"}`} onConfirm={() => remove.mutate(draft.id)}>Delete</HoldButton>
          </li>
        ))}
      </ul>
      {remove.isError && <Failed error={remove.error} />}
      <p className="quiet small">Only you can see these. Claims and RFIs are written from the event's shared records and the contract.</p>
    </section>
  );
}
