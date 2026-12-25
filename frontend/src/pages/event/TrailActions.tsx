import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { TimelineEntry } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";

export const DOCUMENT_KINDS: Record<string, string> = {
  notice: "Notice", claim: "Detailed claim", interim_claim: "Interim claim", final_claim: "Final claim", rfi: "RFI",
  response: "Response",
};
/** What a payment's emails and documents can be marked as. */
export const PAYMENT_DOCUMENTS: Record<string, string> = {
  statement: "Statement", invoice: "Tax invoice", notice: "Notice", response: "Follow-up", suspension: "Notice of suspension", termination: "Notice of termination",
};
const METHODS: Record<string, string> = { email: "Email", letter: "Letter", hand: "By hand", portal: "Project portal", other: "Other" };
export const EVENT_MILESTONES: Record<string, string> = {
  became_aware: "Became aware", effects_ended: "Effects ended", rfi_answered: "RFI answered", claim_agreed: "Claim agreed",
  claim_rejected: "Claim rejected", no_claim_needed: "No claim needed", settled: "Settled", reopened: "Reopened",
};

/**
 * Mark as sent: Threadline never sends anything, so the person says when it went and how. From a published document,
 * the kind and title are known; from a sent email or letter, they say what it was.
 */
export function MarkSentForm({ eventId, publicationId, itemId, defaultDate, onDone }: {
  eventId: string; publicationId?: string; itemId?: string; defaultDate?: string; onDone?: () => void;
}) {
  const project = useProject();
  const [kind, setKind] = useState("notice");
  const [title, setTitle] = useState("");
  const [sentOn, setSentOn] = useState(defaultDate ?? toIso(new Date()));
  const [recipient, setRecipient] = useState("");
  const [method, setMethod] = useState("email");
  const [receivedOn, setReceivedOn] = useState("");
  const known = Boolean(publicationId);
  const mark = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, `events/${eventId}/sent/`), "POST", {
      sent_on: sentOn, recipient: recipient.trim(), method, received_on: receivedOn || null,
      ...(publicationId ? { publication_id: publicationId } : { kind, ...(itemId ? { item_id: itemId } : { title: title.trim() }) }),
    }),
  );
  const ready = sentOn && (known || itemId || title.trim());
  return (
    <form className="stack mark-sent" aria-label="Mark as sent" onSubmit={(event) => { event.preventDefault(); mark.mutate(undefined, { onSuccess: () => onDone?.() }); }}>
      <div className="row">
        {!known && (
          <label className="field">
            What it was
            <select value={kind} onChange={(event) => setKind(event.target.value)}>
              {Object.entries(DOCUMENT_KINDS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
        )}
        {!known && !itemId && <label className="field">Title<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>}
        <label className="field">Date sent<input type="date" value={sentOn} onChange={(event) => setSentOn(event.target.value)} /></label>
        <label className="field">Sent to<input value={recipient} onChange={(event) => setRecipient(event.target.value)} /></label>
        <label className="field">
          How
          <select value={method} onChange={(event) => setMethod(event.target.value)}>
            {Object.entries(METHODS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label className="field">Received by them (optional)<input type="date" value={receivedOn} onChange={(event) => setReceivedOn(event.target.value)} /></label>
      </div>
      {mark.isError && <Failed error={mark.error} />}
      <div><LoadingButton type="submit" className="btn btn-primary" pending={mark.isPending} disabled={!ready}>Mark as sent</LoadingButton></div>
    </form>
  );
}

/** A published document nobody has marked as sent: download it, send it yourself, then mark it. */
export function PublishedRowActions({ entry, eventId }: { entry: TimelineEntry; eventId: string }) {
  const [marking, setMarking] = useState(false);
  return (
    <div className="stack">
      <div className="row">
        <Link className="btn" to={`/published/${entry.publication_id}`}>Download</Link>
        {!marking && <button type="button" className="btn btn-primary" onClick={() => setMarking(true)}>Mark as sent</button>}
      </div>
      {marking && <MarkSentForm eventId={eventId} publicationId={entry.publication_id!} />}
    </div>
  );
}

/** On a sent email or uploaded letter: say it was a notice, claim or RFI. */
export function MarkAsDocument({ entry, eventId }: { entry: TimelineEntry; eventId: string }) {
  const [open, setOpen] = useState(false);
  if (entry.sent_as) return null;
  return open ? (
    <MarkSentForm eventId={eventId} itemId={entry.id} defaultDate={entry.date} />
  ) : (
    <button type="button" className="linklike small" onClick={() => setOpen(true)}>Mark as a notice, claim or RFI</button>
  );
}

/** The sent details, with Undo. */
export function SentDetails({ entry }: { entry: TimelineEntry }) {
  const project = useProject();
  const sent = entry.sent_as!;
  const undo = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `sent/${sent.sent_id}/`), "DELETE"));
  return (
    <div className="row small">
      <span>
        {sent.document_label}, sent by {sent.method.toLowerCase()}{sent.recipient && ` to ${sent.recipient}`}
        {sent.received_on && `, received by them ${formatDate(sent.received_on)}`}.
      </span>
      <button type="button" className="linklike" onClick={() => undo.mutate(undefined)}>Undo marking as sent</button>
      {undo.isError && <Failed error={undo.error} />}
    </div>
  );
}

/** Correct a milestone's date, or undo it. Due dates counted from it move with it. */
export function MilestoneActions({ entry }: { entry: TimelineEntry }) {
  const project = useProject();
  const [onDate, setOnDate] = useState(entry.date);
  const path = projectPath(project.id, `milestones/${entry.id}/`);
  const correct = useProjectMutation(project.id, () => sendJson(path, "PATCH", { on_date: onDate }));
  const undo = useProjectMutation(project.id, () => sendJson(path, "DELETE"));
  return (
    <div className="row">
      <label className="field">Date<input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} /></label>
      <button type="button" className="btn" disabled={onDate === entry.date || !onDate} onClick={() => correct.mutate(undefined)}>Correct date</button>
      <button type="button" className="btn btn-quiet" onClick={() => undo.mutate(undefined)}>Undo milestone</button>
      {(correct.isError || undo.isError) && <Failed error={correct.error ?? undo.error} />}
      <p className="quiet small">Due dates counted from this milestone move with it.</p>
    </div>
  );
}

export function AddMilestoneForm({ eventId }: { eventId: string }) {
  const project = useProject();
  const [kind, setKind] = useState("became_aware");
  const [onDate, setOnDate] = useState(toIso(new Date()));
  const add = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/milestones/`), "POST", { kind, on_date: onDate }));
  return (
    <form className="row" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined); }}>
      <label className="field">
        Milestone
        <select value={kind} onChange={(event) => setKind(event.target.value)}>
          {Object.entries(EVENT_MILESTONES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label className="field">Date<input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} /></label>
      <LoadingButton type="submit" className="btn" pending={add.isPending} disabled={!onDate}>Add milestone</LoadingButton>
      {add.isError && <Failed error={add.error} />}
    </form>
  );
}
