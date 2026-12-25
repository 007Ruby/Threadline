import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { projectPath, useEvent, useProjectMutation } from "../api/queries";
import type { DueDateSource, TimelineEntry } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { Failed, Loading } from "../app/Status";
import { formatDate, monthLabel, timeLeft, toIso } from "../data/dates";
import { Breadcrumbs } from "../app/Breadcrumbs";
import { LoadingButton } from "../app/LoadingButton";
import { HoldButton } from "../app/HoldButton";
import { References } from "../app/References";
import { EventDrafts, WriteButtons } from "./event/EventDrafts";
import { Issues } from "./event/Issues";
import { AddMilestoneForm, MarkAsDocument, MarkSentForm, MilestoneActions, PublishedRowActions, SentDetails } from "./event/TrailActions";
import { EventPublished } from "./event/EventPublished";
import { PrivateTag, RecordPrivacy } from "./event/RecordPrivacy";
import { useToast } from "../app/Toast";
import { sendJson } from "../lib/api";
import { EscalateTick, sendReport } from "./reports/ReportForm";
import { SourceDetails } from "./sources/SourceDetails";
import { WhyButton } from "./sources/WhyButton";

const HIGHLIGHT_MS = 2000;

// A word for what each record is, so the timeline reads at a glance.
function kindLabel(entry: TimelineEntry) {
  if (entry.kind === "deadline") return "Due date";
  if (entry.kind === "milestone") return "Milestone";
  if (entry.kind === "sent") return "Sent";
  if (entry.kind === "published") return "Published, not marked as sent";
  if (entry.kind === "email") return entry.direction === "sent" ? "Sent" : "Received";
  return { action: "Action", manual: "Note", document: "Draft" }[entry.kind] ?? "Record";
}

/** The timeline in months, newest first. Entries arrive already sorted. */
function byMonth(entries: TimelineEntry[]) {
  const months: { label: string; entries: TimelineEntry[] }[] = [];
  for (const entry of entries) {
    const label = monthLabel(entry.date);
    if (months.at(-1)?.label !== label) months.push({ label, entries: [] });
    months.at(-1)!.entries.push(entry);
  }
  return months;
}

function AddActionForm({ eventId }: { eventId: string }) {
  const project = useProject();
  const [title, setTitle] = useState("");
  const [occurredOn, setOccurredOn] = useState(toIso(new Date()));
  const add = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, `events/${eventId}/actions/`), "POST", { title: title.trim(), occurred_on: occurredOn }),
  );
  return (
    <form
      className="row"
      onSubmit={(event) => {
        event.preventDefault();
        add.mutate(undefined, { onSuccess: () => setTitle("") });
      }}
    >
      <label className="field">What happened<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <label className="field">Date<input type="date" value={occurredOn} onChange={(event) => setOccurredOn(event.target.value)} /></label>
      <LoadingButton type="submit" className="btn" pending={add.isPending} disabled={!title.trim() || !occurredOn}>Record action</LoadingButton>
      {add.isError && <Failed error={add.error} />}
    </form>
  );
}

function AddDeadlineForm({ eventId, records }: { eventId: string; records: TimelineEntry[] }) {
  const project = useProject();
  const [action, setAction] = useState("");
  const [startDate, setStartDate] = useState(toIso(new Date()));
  const [period, setPeriod] = useState("");
  const [recordId, setRecordId] = useState("");
  const add = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, `events/${eventId}/deadlines/`), "POST", {
      action: action.trim(), start_date: startDate, period_days: Number(period),
      ...(recordId ? { source_item_id: recordId } : {}),
    }),
  );
  return (
    <form
      className="row"
      onSubmit={(event) => {
        event.preventDefault();
        add.mutate(undefined, {
          onSuccess: () => {
            setAction("");
            setPeriod("");
            setRecordId("");
          },
        });
      }}
    >
      <label className="field">Due action<input value={action} onChange={(event) => setAction(event.target.value)} /></label>
      <label className="field">
        Started by record (optional)
        <select
          value={recordId}
          onChange={(event) => {
            setRecordId(event.target.value);
            const record = records.find((entry) => entry.id === event.target.value);
            if (record) setStartDate(record.date);  // The clock usually runs from that record's date.
          }}
        >
          <option value="">None</option>
          {records.map((entry) => <option key={entry.id} value={entry.id}>{entry.title}</option>)}
        </select>
      </label>
      <label className="field">Counted from<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
      <label className="field">Calendar days<input type="number" min="0" value={period} onChange={(event) => setPeriod(event.target.value)} /></label>
      <LoadingButton type="submit" className="btn" pending={add.isPending} disabled={!action.trim() || !startDate || period === ""}>Add due date</LoadingButton>
      {add.isError && <Failed error={add.error} />}
    </form>
  );
}

function SuggestedDueDate({ suggestion }: { suggestion: DueDateSource }) {
  const project = useProject();
  const [dismissing, setDismissing] = useState(false);
  const [reason, setReason] = useState("");
  const [escalate, setEscalate] = useState(false);
  const path = (action: string) => projectPath(project.id, `due-date-suggestions/${suggestion.id}/${action}/`);
  const confirm = useProjectMutation(project.id, () => sendJson(path("confirm"), "POST", {}));
  // Dismissing is also a report on the AI: kept for the person, and escalated only when ticked.
  const dismiss = useProjectMutation(project.id, async () => {
    await sendJson(path("dismiss"), "POST", { reason: reason.trim() });
    await sendReport(project.id, "due_date_dismissed", suggestion.id, { comment: reason.trim(), escalate });
  });
  return (
    <article className="suggested-due" aria-label={`Suggested: ${suggestion.action}`}>
      <h3>Suggested: {suggestion.action}{suggestion.due_date && `, due ${formatDate(suggestion.due_date)}`}</h3>
      <SourceDetails source={suggestion} />
      <div className="row">
        <LoadingButton type="button" className="btn btn-primary" pending={confirm.isPending} onClick={() => confirm.mutate(undefined)}>
          Confirm due date
        </LoadingButton>
        {!dismissing && <button type="button" className="btn" onClick={() => setDismissing(true)}>Dismiss</button>}
      </div>
      {dismissing && (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            dismiss.mutate(undefined);
          }}
        >
          <label className="field">Why doesn't it apply? (optional)<input value={reason} onChange={(event) => setReason(event.target.value)} /></label>
          <EscalateTick checked={escalate} onChange={setEscalate} />
          <div className="row">
            <button type="submit" className="btn">Dismiss suggestion</button>
            <button type="button" className="btn" onClick={() => setDismissing(false)}>Cancel</button>
          </div>
        </form>
      )}
      {(confirm.isError || dismiss.isError) && <Failed error={(confirm.error ?? dismiss.error) as Error} />}
    </article>
  );
}

function DueDateCheck({ eventId }: { eventId: string }) {
  const project = useProject();
  const check = useProjectMutation(project.id, () =>
    sendJson<{ found: number }>(projectPath(project.id, `events/${eventId}/suggest-due-dates/`), "POST"),
  );
  return (
    <span className="row">
      <LoadingButton type="button" className="btn" pending={check.isPending} onClick={() => check.mutate(undefined)}>
        Check for due dates
      </LoadingButton>
      {check.data && (
        <span role="status" className="small">
          {check.data.found === 0 ? "No new due dates found." : `Found ${check.data.found} new suggested due date${check.data.found === 1 ? "" : "s"}.`}
        </span>
      )}
      {check.isError && <Failed error={check.error} />}
    </span>
  );
}

type DeadlineChange = { status?: string; status_reason?: string; due_date_override?: string | null; override_reason?: string };

/** Change the date by hand, or put the calculated date back. The calculated date is never lost. */
function DueDateOverride({ entry, update }: { entry: TimelineEntry; update: (changes: DeadlineChange) => void }) {
  const [date, setDate] = useState(entry.date);
  const [reason, setReason] = useState("");
  const calculatedBy = entry.origin === "ai" ? "the AI's date" : "the calculated date";
  return (
    <div className="stack">
      {entry.calculated_date && (
        <p className="small">
          Changed by hand. {entry.origin === "ai" ? "The AI's date" : "The calculated date"} was {formatDate(entry.calculated_date)}.{" "}
          <button type="button" className="linklike" onClick={() => update({ due_date_override: null })}>Reset to {calculatedBy}</button>
        </p>
      )}
      <div className="row">
        <label className="field">Change the date<input type="date" value={date} onChange={(event) => setDate(event.target.value)} /></label>
        <label className="field">Why? (optional)<input value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        <button
          type="button"
          className="btn"
          disabled={!date || date === entry.date}
          onClick={() => update({ due_date_override: date, override_reason: reason.trim() })}
        >
          Save date
        </button>
      </div>
    </div>
  );
}

function DeadlineActions({ entry }: { entry: TimelineEntry }) {
  const project = useProject();
  const [reason, setReason] = useState("");
  const [comment, setComment] = useState("");
  const [escalate, setEscalate] = useState(false);
  const update = useProjectMutation(project.id, async (changes: DeadlineChange) => {
    await sendJson(projectPath(project.id, `deadlines/${entry.id}/`), "PATCH", changes);
    // A due date that doesn't apply is saved as a report for the person, and escalated if they tick it.
    if (changes.status === "not_applicable") {
      await sendReport(project.id, "due_date_not_applicable", entry.id, { comment: comment.trim(), escalate });
    }
  });
  const failed = update.isError && <Failed error={update.error} />;

  if (entry.status !== "open") {
    return (
      <div className="stack">
        <p className="small quiet">
          {entry.status === "done" ? "Done." : `Not applicable${entry.status_reason ? `: ${entry.status_reason}` : "."}`}
        </p>
        <div>
          <button type="button" className="btn" onClick={() => update.mutate({ status: "open" })}>
            {entry.status === "done" ? "Mark not done" : "Make applicable again"}
          </button>
        </div>
        {failed}
      </div>
    );
  }
  return (
    <div className="stack">
      <div className="row">
        <button type="button" className="btn" onClick={() => update.mutate({ status: "done" })}>Mark done</button>
      </div>
      <DueDateOverride entry={entry} update={(changes) => update.mutate(changes)} />
      <div className="stack">
        <div className="row">
          <label className="field">Reason it doesn't apply<input value={reason} onChange={(event) => setReason(event.target.value)} /></label>
          <label className="field">Anything else for the team? (optional)<input value={comment} onChange={(event) => setComment(event.target.value)} /></label>
        </div>
        <EscalateTick checked={escalate} onChange={setEscalate} />
        <div>
          <button
            type="button"
            className="btn"
            disabled={!reason.trim()}
            onClick={() => update.mutate({ status: "not_applicable", status_reason: reason.trim() })}
          >
            Not applicable
          </button>
        </div>
      </div>
      {failed}
    </div>
  );
}

function useScrollToHash(ready: boolean) {
  const { hash } = useLocation();
  useEffect(() => {
    if (ready && hash) document.getElementById(hash.slice(1))?.scrollIntoView?.({ block: "start" });
  }, [ready, hash]);
}

export function EventDetailPage() {
  const project = useProject();
  const { eventId = "" } = useParams();
  const [params] = useSearchParams();
  const target = params.get("item");
  const query = useEvent(project.id, eventId);
  useScrollToHash(Boolean(query.data));
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(target ? [target] : []));
  const [highlighted, setHighlighted] = useState(target);

  // A link to another record on this same page, such as from a Why? popup, highlights it too.
  useEffect(() => {
    if (!target) return;
    setExpanded((current) => new Set(current).add(target));
    setHighlighted(target);
  }, [target]);
  const setStatus = useProjectMutation(project.id, (status: "open" | "closed") =>
    sendJson(projectPath(project.id, `events/${eventId}/`), "PATCH", { status }),
  );
  const navigate = useNavigate();
  const toast = useToast();
  const moveToBin = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/`), "DELETE"));
  const restore = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/restore/`), "POST"));
  const loaded = query.isSuccess;

  const reveal = (id: string) => {
    setExpanded((current) => new Set(current).add(id));
    setHighlighted(id);
    document.getElementById(`item-${id}`)?.scrollIntoView?.({ block: "center" });
  };

  // Scroll once the timeline exists, since it loads after the page opens.
  useEffect(() => {
    if (loaded && target) document.getElementById(`item-${target}`)?.scrollIntoView?.({ block: "center" });
  }, [loaded, target]);

  useEffect(() => {
    if (!highlighted || !loaded) return;
    const timer = setTimeout(() => setHighlighted(null), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [highlighted, loaded]);

  if (query.isPending) return <Loading />;
  if (query.isError) return <p>This event couldn't be opened. <Link to="/events">Go back to Events</Link></p>;

  const event = query.data;
  const toggle = (id: string) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  // Records are what people filed or added; the trail also holds due dates, milestones and sent documents.
  const records = event.timeline.filter((entry) => !["deadline", "milestone", "sent", "published"].includes(entry.kind));
  const binned = Boolean(event.binned_at);
  const openDue = event.timeline.filter((entry) => entry.kind === "deadline" && entry.status === "open");
  const nextDue = openDue.map((entry) => entry.date).sort()[0];

  const renderEntry = (entry: TimelineEntry) => {
    const isOpen = expanded.has(entry.id);
    const original = event.timeline.find((candidate) => candidate.id === entry.responds_to_id);
    const isDue = entry.kind === "deadline";
    const late = isDue && entry.status === "open" ? timeLeft(entry.date) : null;
    return (
      <li key={entry.id} id={`item-${entry.id}`} className={highlighted === entry.id ? "timeline-item highlighted" : "timeline-item"}>
        <div className="timeline-row">
          <button type="button" className="timeline-head" aria-expanded={isOpen} onClick={() => toggle(entry.id)}>
            <span className={isDue && entry.status === "open" ? "timeline-date due-text" : "timeline-date"}>{formatDate(entry.date)}</span>{" "}
            {/* The spaces keep words apart when a screen reader reads the row as one line. */}
            <span className="timeline-title">
              <span className={`kind kind-${isDue ? "due" : entry.direction ?? entry.kind}`}>{kindLabel(entry)}</span>{" "}
              {entry.sent_as && entry.kind !== "sent" && <><span className="tag">{entry.sent_as.document_label}</span>{" "}</>}
              <span>{isDue ? `Due: ${entry.title}` : entry.title}</span>
              {entry.party && <>{" "}<span className="quiet small">{entry.direction === "sent" || entry.kind === "sent" ? "to" : "from"} {entry.party}</span></>}
              {entry.private && <>{" "}<PrivateTag entry={entry} /></>}
              {late && <>{" "}<span className={`next-due-${late.urgency} small`}>{late.text}</span></>}
              {isDue && entry.status !== "open" && <>{" "}<span className="small quiet">{entry.status === "done" ? "Done" : "Not applicable"}</span></>}
            </span>
          </button>
          {isDue && entry.status === "open" && <WhyButton deadlineId={entry.id} />}
        </div>
        {(entry.also_in ?? []).length > 0 && (
          <p className="also-in">
            <span className="quiet small">Also in</span>
            {entry.also_in!.map((other) => <Link key={other.id} className="chip" to={`/events/${other.id}?item=${entry.id}`}>{other.title}</Link>)}
          </p>
        )}
        {isOpen && (
          <div className="timeline-body">
            {original && (
              <p className="small">
                Written in response to{" "}
                <button type="button" className="linklike" onClick={() => reveal(original.id)}>{original.title}</button>
              </p>
            )}
            {entry.body && <p className="prewrap">{entry.body}</p>}
            {/* Your own email opens in the Inbox, where it can be answered with Draft response. */}
            {entry.kind === "email" && entry.mine && <p className="small"><Link to={`/?item=${entry.id}`}>Open in Inbox</Link></p>}
            {isDue && !binned && <DeadlineActions entry={entry} />}
            {entry.sent_as && <SentDetails entry={entry} />}
            {entry.kind === "milestone" && !binned && <MilestoneActions entry={entry} />}
            {entry.kind === "published" && !binned && <PublishedRowActions entry={entry} eventId={event.id} />}
            {entry.kind === "email" && entry.direction === "sent" && !binned && <MarkAsDocument entry={entry} eventId={event.id} />}
            {!["milestone", "sent", "published", "deadline"].includes(entry.kind) && <RecordPrivacy entry={entry} readOnly={binned} />}
          </div>
        )}
      </li>
    );
  };

  return (
    <>
      <Breadcrumbs trail={[binned ? { label: "Bin", to: "/bin" } : { label: "Events", to: "/events" }, { label: event.title }]} />
      <section className="event-panel" aria-label={event.title}>
        {binned && (
          <div className="bin-banner" role="note">
            <p>This event is in the Bin. Its records are kept, but nothing can be added until it's restored.</p>
            {project.can_manage && (
              <LoadingButton type="button" pending={restore.isPending} onClick={() => restore.mutate(undefined, { onSuccess: () => toast({ message: `Restored “${event.title}”.` }) })}>
                Restore
              </LoadingButton>
            )}
          </div>
        )}
        {(moveToBin.error ?? restore.error) && <Failed error={moveToBin.error ?? restore.error} />}
        <header className="event-header">
          <div className="event-heading">
            <h1>{event.title}</h1>
            <p className="quiet">{event.description || "No description yet."}</p>
            <References references={event.references} />
          </div>
          {!binned && (
            <div className="event-actions">
              <WriteButtons eventId={event.id} records={records} />
              <DueDateCheck eventId={event.id} />
              <button type="button" className="btn" onClick={() => setStatus.mutate(event.status === "open" ? "closed" : "open")}>
                {event.status === "open" ? "Close event" : "Reopen event"}
              </button>
              {project.can_manage && (
                <HoldButton
                  label="move this event to the Bin"
                  onConfirm={() =>
                    moveToBin.mutate(undefined, {
                      onSuccess: () => {
                        toast({ message: `Moved “${event.title}” to the Bin.`, onAction: () => restore.mutate(undefined) });
                        navigate("/events");
                      },
                    })
                  }
                >
                  Move to Bin
                </HoldButton>
              )}
            </div>
          )}
        </header>
        <dl className="event-stats">
          <div><dt>Status</dt><dd>{event.status === "open" ? "Open" : "Closed"}</dd></div>
          <div><dt>Records</dt><dd>{records.length}</dd></div>
          <div><dt>Open due dates</dt><dd>{openDue.length}</dd></div>
          <div>
            <dt>Next due</dt>
            <dd>{nextDue ? <>{formatDate(nextDue)} <span className={`small next-due-${timeLeft(nextDue).urgency}`}>{timeLeft(nextDue).text}</span></> : "None"}</dd>
          </div>
        </dl>
        {!binned && (event.suggested_due_dates ?? []).length > 0 && (
          <section className="stack" aria-label="Suggested due dates" id="suggested-due-dates">
            <h2>Suggested due dates</h2>
            {event.suggested_due_dates!.map((suggestion) => <SuggestedDueDate key={suggestion.id} suggestion={suggestion} />)}
          </section>
        )}
        <Issues eventId={event.id} eventOpen={event.status === "open" && !binned} onClose={() => setStatus.mutate("closed")} />
        <EventPublished eventId={event.id} />
        {!binned && <EventDrafts eventId={event.id} />}
        {!binned && <div className="event-add">
          <details>
            <summary className="btn">Record an action</summary>
            <AddActionForm eventId={event.id} />
          </details>
          <details>
            <summary className="btn">Add a milestone</summary>
            <AddMilestoneForm eventId={event.id} />
          </details>
          <details>
            <summary className="btn">Mark something as sent</summary>
            <MarkSentForm eventId={event.id} />
          </details>
          <details>
            <summary className="btn">Add a due date</summary>
            <AddDeadlineForm eventId={event.id} records={records} />
          </details>
        </div>}
        {event.timeline.length === 0 && <p className="quiet">Nothing is linked yet. Link a record from the Inbox, or record an action above.</p>}
        {byMonth(event.timeline).map((month) => (
          <section key={month.label} className="timeline-month" aria-label={month.label}>
            <h2 className="month-label">{month.label}</h2>
            <ol className="timeline">{month.entries.map(renderEntry)}</ol>
          </section>
        ))}
      </section>
    </>
  );
}
