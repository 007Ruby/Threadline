import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { TimelineEntry } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate, toIso } from "../../data/dates";
import { api, sendJson } from "../../lib/api";

export const DOCUMENT_KINDS: Record<string, string> = {
  notice: "Notice", claim: "Detailed claim", interim_claim: "Interim claim", final_claim: "Final claim", rfi: "RFI",
  response: "Response",
};
/** What a payment's emails and documents can be marked as. */
export const PAYMENT_DOCUMENTS: Record<string, string> = {
  statement: "Statement", invoice: "Tax invoice", response: "Follow-up", suspension: "Notice of suspension", termination: "Notice of termination",
};
/** The same for a variation. Its notice and claim are on the event that claims for it. */
export const VARIATION_DOCUMENTS: Record<string, string> = { price: "Your price and time", confirmation: "Your confirmation of what you were told", rfi: "RFI", response: "Follow-up" };
const METHODS: Record<string, string> = { email: "Email", letter: "Letter", hand: "By hand", portal: "Project portal", other: "Other" };
export const EVENT_MILESTONES: Record<string, string> = {
  became_aware: "Became aware", effects_ended: "Effects ended", rfi_answered: "RFI answered", claim_agreed: "Claim agreed",
  claim_rejected: "Claim rejected", no_claim_needed: "No claim needed", settled: "Settled", reopened: "Reopened",
};

/** Once a notice about payment has run its course. */
export const PAYMENT_MILESTONES: Record<string, string> = {
  work_suspended: "Work suspended", work_resumed: "Work resumed", contract_terminated: "Contract terminated",
};

/**
 * Mark as sent: Threadline never sends anything, so the person says when it went and how. From a published document,
 * the kind and title are known; from a sent email or letter, they say what it was.
 */
export function MarkSentForm({ home, kinds = DOCUMENT_KINDS, publicationId, itemId, defaultDate, onDone }: {
  // Where it belongs, such as "events/<id>".
  home: string; kinds?: Record<string, string>; publicationId?: string | undefined; itemId?: string; defaultDate?: string; onDone?: () => void;
}) {
  const project = useProject();
  const [kind, setKind] = useState(Object.keys(kinds)[0]!);
  const [title, setTitle] = useState("");
  const [sentOn, setSentOn] = useState(defaultDate ?? toIso(new Date()));
  const [recipient, setRecipient] = useState("");
  const [method, setMethod] = useState("email");
  const [receivedOn, setReceivedOn] = useState("");
  const known = Boolean(publicationId);
  const mark = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, `${home}/sent/`), "POST", {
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
              {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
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
export function PublishedRowActions({ entry, home }: { entry: TimelineEntry; home: string }) {
  const [marking, setMarking] = useState(false);
  return (
    <div className="stack">
      <div className="row">
        <Link className="btn" to={`/published/${entry.publication_id}`}>Download</Link>
        {!marking && <button type="button" className="btn btn-primary" onClick={() => setMarking(true)}>Mark as sent</button>}
      </div>
      {marking && <MarkSentForm home={home} publicationId={entry.publication_id!} />}
    </div>
  );
}

/** On a sent email or uploaded letter: say what it was, such as the notice or the monthly statement. */
export function MarkAsDocument({ entry, home, kinds, label }: { entry: TimelineEntry; home: string; kinds: Record<string, string>; label: string }) {
  const [open, setOpen] = useState(false);
  if (entry.sent_as) return null;
  return open ? (
    <MarkSentForm home={home} kinds={kinds} itemId={entry.id} defaultDate={entry.date} />
  ) : (
    <button type="button" className="linklike small" onClick={() => setOpen(true)}>{label}</button>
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
      {sent.publication_id && <Link to={`/published/${sent.publication_id}`}>Open the document</Link>}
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
      <p className="quiet small">Due dates counted from this day move with it.</p>
    </div>
  );
}

export function AddMilestoneForm({ home, kinds = EVENT_MILESTONES, onDone }: { home: string; kinds?: Record<string, string>; onDone?: () => void }) {
  const project = useProject();
  const [kind, setKind] = useState(Object.keys(kinds)[0]!);
  const [onDate, setOnDate] = useState(toIso(new Date()));
  const add = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `${home}/milestones/`), "POST", { kind, on_date: onDate }));
  return (
    <form className="row" aria-label="Add a milestone" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined, { onSuccess: () => onDone?.() }); }}>
      <label className="field">
        Milestone
        <select value={kind} onChange={(event) => setKind(event.target.value)}>
          {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label className="field">Date<input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} /></label>
      <LoadingButton type="submit" className="btn btn-primary" pending={add.isPending} disabled={!onDate}>Add milestone</LoadingButton>
      {add.isError && <Failed error={add.error} />}
    </form>
  );
}

/** Something that happened, in your own words, with a photo, delivery note or any other file that shows it. */
export function AddNoteForm({ home, onDone }: { home: string; onDone?: () => void }) {
  const project = useProject();
  const [title, setTitle] = useState("");
  const [occurredOn, setOccurredOn] = useState(toIso(new Date()));
  const [files, setFiles] = useState<File[]>([]);
  const add = useProjectMutation(project.id, () => {
    const form = new FormData();
    form.set("title", title.trim());
    form.set("occurred_on", occurredOn);
    files.forEach((file) => form.append("file", file));
    return api(projectPath(project.id, `${home}/actions/`), { method: "POST", body: form });
  });
  return (
    <form className="row" aria-label="Add a note or file" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined, { onSuccess: () => onDone?.() }); }}>
      <label className="field field-wide">What happened<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <label className="field">Date<input type="date" value={occurredOn} onChange={(event) => setOccurredOn(event.target.value)} /></label>
      <label className="field">Files (optional)<input type="file" multiple onChange={(event) => setFiles([...(event.target.files ?? [])])} /></label>
      <LoadingButton type="submit" className="btn btn-primary" pending={add.isPending} disabled={!title.trim() || !occurredOn}>Add note</LoadingButton>
      {add.isError && <Failed error={add.error} />}
    </form>
  );
}

/** A due date of your own. It shows in What's next and in the calendar, not in what's happened. */
export function AddDueDateForm({ home, records, onDone }: { home: string; records: TimelineEntry[]; onDone?: () => void }) {
  const project = useProject();
  const [action, setAction] = useState("");
  const [startDate, setStartDate] = useState(toIso(new Date()));
  const [period, setPeriod] = useState("");
  const [recordId, setRecordId] = useState("");
  const add = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, `${home}/deadlines/`), "POST", {
      action: action.trim(), start_date: startDate, period_days: Number(period),
      ...(recordId ? { source_item_id: recordId } : {}),
    }),
  );
  const pick = (id: string) => {
    setRecordId(id);
    const record = records.find((entry) => entry.id === id);
    if (record) setStartDate(record.date); // The clock usually runs from that record's date.
  };
  return (
    <form className="row" aria-label="Add a due date" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined, { onSuccess: () => onDone?.() }); }}>
      <label className="field field-wide">What's due<input value={action} onChange={(event) => setAction(event.target.value)} /></label>
      <label className="field">Days<input type="number" min="0" value={period} onChange={(event) => setPeriod(event.target.value)} /></label>
      <label className="field">Counted from<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
      {records.length > 0 && (
        <label className="field">
          Started by (optional)
          <select value={recordId} onChange={(event) => pick(event.target.value)}>
            <option value="">No record</option>
            {records.map((entry) => <option key={entry.id} value={entry.id}>{entry.title}</option>)}
          </select>
        </label>
      )}
      <LoadingButton type="submit" className="btn btn-primary" pending={add.isPending} disabled={!action.trim() || !startDate || period === ""}>Add due date</LoadingButton>
      {add.isError && <Failed error={add.error} />}
    </form>
  );
}
