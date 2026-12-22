import { Link, useNavigate } from "react-router-dom";
import { projectPath, useItemResponses, useProjectMutation } from "../../api/queries";
import type { Draft, Item } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";

/** Whether this person can draft a response: their own email, not flagged as phishing. */
export const canRespond = (item: Item) => Boolean(item.mine) && item.type === "email" && !item.suspicious_reason;

/** Draft response, for received and sent emails alike, with the responses already started. */
export function ResponseActions({ item }: { item: Item }) {
  const project = useProject();
  const navigate = useNavigate();
  const allowed = canRespond(item);
  const responses = useItemResponses(project.id, item.id, allowed);
  const start = useProjectMutation(project.id, () => sendJson<Draft>(projectPath(project.id, `items/${item.id}/responses/`), "POST"));
  if (!allowed) return null;
  return (
    <div className="stack response-actions">
      <div>
        <LoadingButton type="button" className="btn" pending={start.isPending} onClick={() => start.mutate(undefined, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) })}>
          Draft response
        </LoadingButton>
      </div>
      {start.isError && <Failed error={start.error} />}
      {(responses.data ?? []).length > 0 && (
        <ul className="member-list" aria-label="Your responses">
          {responses.data!.map((draft) => (
            <li key={draft.id} className="row small">
              <Link to={`/drafts/${draft.id}`}>{draft.title || "Untitled response"}</Link>
              <span className="quiet">started {formatDate(draft.created_at.slice(0, 10))}{draft.follow_up ? ", follow-up" : ""}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
