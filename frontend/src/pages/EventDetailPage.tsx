import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { projectPath, useEvent, useProjectMutation } from "../api/queries";
import { HoldButton } from "../app/HoldButton";
import { LoadingButton } from "../app/LoadingButton";
import { useProject } from "../app/ProjectContext";
import { References } from "../app/References";
import { Failed, Loading } from "../app/Status";
import { useToast } from "../app/Toast";
import { sendJson } from "../lib/api";
import { Documents, WriteButtons } from "./event/EventDrafts";
import { EventNext } from "./event/EventNext";
import { AddDueDateForm, AddMilestoneForm, AddNoteForm, DOCUMENT_KINDS, MarkSentForm } from "./event/TrailActions";
import { AddPanel } from "./trail/AddPanel";
import { homeLink } from "./sources/links";
import { Trail } from "./trail/Trail";

/** One event: what it needs next, a way to write something yourself, and what's happened so far. */
export function EventDetailPage() {
  const project = useProject();
  const { eventId = "" } = useParams();
  const [params] = useSearchParams();
  const target = params.get("item");
  const query = useEvent(project.id, eventId);
  const navigate = useNavigate();
  const toast = useToast();
  const setStatus = useProjectMutation(project.id, (status: "open" | "closed") =>
    sendJson(projectPath(project.id, `events/${eventId}/`), "PATCH", { status }),
  );
  const moveToBin = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/`), "DELETE"));
  const restore = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/restore/`), "POST"));

  if (query.isPending) return <Loading />;
  if (query.isError) return <p>This event couldn't be opened. <Link to="/events">Go back to Events</Link></p>;
  // A link to a payment's or a variation's record, such as from the inbox or a chat source.
  if (query.data.payment_id || query.data.variation_id) return <Navigate to={homeLink(query.data, target)} replace />;
  const event = query.data;
  const binned = Boolean(event.binned_at);
  const open = event.status === "open";
  const home = `events/${event.id}`;
  const close = () => setStatus.mutate("closed", { onSuccess: () => toast({ message: `Closed “${event.title}”.`, onAction: () => setStatus.mutate("open") }) });
  const bin = () =>
    moveToBin.mutate(undefined, {
      onSuccess: () => {
        toast({ message: `Moved “${event.title}” to the Bin.`, onAction: () => restore.mutate(undefined) });
        navigate("/events");
      },
    });
  // Only shared records can start a due date, since everyone on the project sees it.
  const records = event.timeline.filter((entry) => !["milestone", "sent", "published"].includes(entry.kind) && !entry.private);
  const error = setStatus.error ?? moveToBin.error ?? restore.error;

  return (
    <div className="page record-page">
      <div className="page-top">
        <Link className="back-link" to={binned ? "/bin" : "/events"}>{binned ? "Back to the Bin" : "All events"}</Link>
        {!binned && (
          <div className="page-corner">
            <button type="button" className="btn btn-quiet" onClick={open ? close : () => setStatus.mutate("open")}>{open ? "Close event" : "Reopen event"}</button>
            {project.can_manage && <HoldButton label="move this event to the Bin" onConfirm={bin}>Move to Bin</HoldButton>}
          </div>
        )}
      </div>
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
      {error && <Failed error={error} />}
      <header className="record-header">
        <h1>{event.title}</h1>
        {event.came_from && <p>Came from the {event.came_from.kind === "variation" && "variation "}<Link to={event.came_from.link}>{event.came_from.title}</Link></p>}
        {event.description && <p className="lede">{event.description}</p>}
        {!open && !binned && <p className="quiet">This event is closed.</p>}
        <References references={event.references} />
      </header>
      {!binned && <EventNext eventId={event.id} onClose={close} />}
      {!binned && <WriteButtons home={home} />}
      <Documents home={home} readOnly={binned} />
      <section className="happened" aria-label="What's happened">
        {binned ? <h2>What's happened</h2> : (
          <AddPanel
            choices={[
              { key: "note", label: "A note or file", form: (done) => <AddNoteForm home={home} onDone={done} /> },
              { key: "sent", label: "Something you sent", form: (done) => <MarkSentForm home={home} onDone={done} /> },
              { key: "milestone", label: "A milestone", form: (done) => <AddMilestoneForm home={home} onDone={done} /> },
              { key: "due", label: "A due date", form: (done) => <AddDueDateForm home={home} records={records} onDone={done} /> },
            ]}
          />
        )}
        {event.timeline.length === 0 && <p className="quiet">Nothing yet. File an email here from the Inbox, or add something yourself.</p>}
        <Trail entries={event.timeline} home={home} documents={DOCUMENT_KINDS} markLabel="Mark as a notice, claim or RFI" readOnly={binned} target={target} />
      </section>
    </div>
  );
}
