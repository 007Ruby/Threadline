import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useEventDrafts, useProjectMutation } from "../../api/queries";
import type { Draft, TimelineEntry } from "../../api/types";
import { ContractDateCheck } from "../contractDates/ContractDateCheck";
import { WarningNotices } from "./WarningNotices";
import { HoldButton } from "../../app/HoldButton";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { KIND_LABEL, KIND_NOUN } from "../drafting/DraftPage";

const STATUS = { writing: "Being written", ready: "Draft", failed: "Couldn't be written" } as const;

type Kind = "notice" | "claim" | "rfi";

/**
 * Write notice, Write claim and Write RFI: start the draft and open it straight away. The AI writes while the page
 * loads. Optionally, the author first ticks records the document must use.
 */
export function WriteButtons({ eventId, records = [] }: { eventId: string; records?: TimelineEntry[] }) {
  const project = useProject();
  const navigate = useNavigate();
  const [choosing, setChoosing] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const start = useProjectMutation(project.id, (kind: Kind) =>
    sendJson<Draft>(projectPath(project.id, `events/${eventId}/drafts/`), "POST", { kind, required_item_ids: chosen }),
  );
  const write = (kind: Kind) => start.mutate(kind, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) });
  // Only shared records: a document may be published to the whole project.
  const shared = records.filter((entry) => !entry.private);
  const toggle = (id: string) => setChosen((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));
  return (
    <div className="write-buttons stack">
      <div className="row">
        <LoadingButton type="button" className="btn btn-primary" pending={start.isPending && start.variables === "notice"} onClick={() => write("notice")}>Write notice</LoadingButton>
        <LoadingButton type="button" className="btn" pending={start.isPending && start.variables === "claim"} onClick={() => write("claim")}>Write claim</LoadingButton>
        <LoadingButton type="button" className="btn" pending={start.isPending && start.variables === "rfi"} onClick={() => write("rfi")}>Write RFI</LoadingButton>
      </div>
      <p className="quiet small">A notice protects your right to more time or money. You don't have to claim later.</p>
      <details className="more-notices">
        <summary className="btn btn-quiet">More</summary>
        <WarningNotices eventFor={async () => eventId} />
      </details>
      <ContractDateCheck rule="notice" />
      {shared.length > 0 && (
        <button type="button" className="linklike small" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
          {chosen.length ? `${chosen.length} record${chosen.length === 1 ? "" : "s"} must be included` : "Choose records that must be included (optional)"}
        </button>
      )}
      {choosing && (
        <fieldset className="stack" aria-label="Records that must be included">
          {shared.map((entry) => (
            <label key={entry.id} className="row small">
              <input type="checkbox" checked={chosen.includes(entry.id)} onChange={() => toggle(entry.id)} />
              {formatDate(entry.date)} {entry.title}
            </label>
          ))}
        </fieldset>
      )}
      {start.isError && <Failed error={start.error} />}
    </div>
  );
}

/** Your saved notices, claims and RFIs on this event, and your responses to emails filed here. They're private to you. */
export function EventDrafts({ eventId }: { eventId: string }) {
  const project = useProject();
  const drafts = useEventDrafts(project.id, eventId);
  const remove = useProjectMutation(project.id, (draftId: string) => sendJson(projectPath(project.id, `drafts/${draftId}/`), "DELETE"));
  if (!drafts.data?.length && !drafts.isError) return null;
  return (
    <section className="stack" aria-label="Notices, claims, RFIs and responses">
      <h2>Notices, claims, RFIs and responses</h2>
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
      <p className="quiet small">Only you can see these. Notices, claims and RFIs are written from the event's shared records and the contract.</p>
    </section>
  );
}
