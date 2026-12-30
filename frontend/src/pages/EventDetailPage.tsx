import { useState } from "react";
import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { projectPath, useEvent, useProjectMutation } from "../api/queries";
import { HoldButton } from "../app/HoldButton";
import { LoadingButton } from "../app/LoadingButton";
import { useProject } from "../app/ProjectContext";
import { References } from "../app/References";
import { Failed, Loading } from "../app/Status";
import { useToast } from "../app/Toast";
import { sendJson } from "../lib/api";
import { Documents, VARIATION_WRITES, WriteButtons } from "./event/EventDrafts";
import { EventNext } from "./event/EventNext";
import { TypePicker } from "./event/TypePicker";
import { typeLabel } from "./event/types";
import { AddDueDateForm, AddMilestoneForm, AddNoteForm, DOCUMENT_KINDS, MarkSentForm, VARIATION_DOCUMENTS } from "./event/TrailActions";
import { useMoney } from "./payments/money";
import { AddPanel } from "./trail/AddPanel";
import { homeLink } from "./sources/links";
import { Trail } from "./trail/Trail";
import { correctionFor, DetailsChange, type ChangeEvent } from "./variations/Corrections";
import { changeSentence } from "./variations/figures";

/** One event: what it needs next, a way to write something yourself, and what's happened so far. */
export function EventDetailPage() {
  const project = useProject();
  const { eventId = "" } = useParams();
  const [params] = useSearchParams();
  const target = params.get("item");
  const query = useEvent(project.id, eventId);
  const navigate = useNavigate();
  const toast = useToast();
  const money = useMoney();
  const [editing, setEditing] = useState(false);
  const setStatus = useProjectMutation(project.id, (status: "open" | "closed") =>
    sendJson(projectPath(project.id, `events/${eventId}/`), "PATCH", { status }),
  );
  const moveToBin = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/`), "DELETE"));
  const restore = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `events/${eventId}/restore/`), "POST"));

  if (query.isPending) return <Loading />;
  if (query.isError) return <p>This event couldn't be opened. <Link to="/events">Go back to Events</Link></p>;
  // A link to a payment's record, such as from the inbox or a chat source.
  if (query.data.payment_id) return <Navigate to={homeLink(query.data, target)} replace />;
  const event = query.data;
  const { variation } = event;
  const change = variation ? (event as ChangeEvent) : null;
  const documents = variation ? VARIATION_DOCUMENTS : DOCUMENT_KINDS;
  const said = variation ? changeSentence(variation, money) : "";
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
            {change && <button type="button" className="btn btn-quiet" aria-expanded={editing} onClick={() => setEditing(!editing)}>Change details</button>}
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
      {change && editing && !binned && <div className="add-panel"><DetailsChange event={change} onDone={() => setEditing(false)} /></div>}
      <header className="record-header">
        {binned ? event.type && <p className="quiet">{typeLabel(event.type, event.type_name)}</p> : <TypePicker event={event} />}
        <h1>{event.title}</h1>
        {variation && (variation.reference || variation.order?.number) && <p className="quiet">{[variation.reference, variation.order?.number && variation.order.number !== variation.reference && `Order ${variation.order.number}`].filter(Boolean).join(" · ")}</p>}
        {event.came_from && <p>Came from the <Link to={event.came_from.link}>{event.came_from.title}</Link></p>}
        {event.description && <p className="lede">{event.description}</p>}
        {said && <p className="lede">{said}</p>}
        {!open && !binned && <p className="quiet">This event is closed.</p>}
        <References references={event.references?.filter((reference) => reference !== variation?.reference)} />
      </header>
      {!binned && <EventNext event={event} onClose={close} />}
      {!binned && <WriteButtons home={home} {...(variation ? { kinds: VARIATION_WRITES } : {})} />}
      <Documents home={home} readOnly={binned} />
      <section className="happened" aria-label="What's happened">
        {binned ? <h2>What's happened</h2> : (
          <AddPanel
            choices={[
              { key: "note", label: "A note or file", form: (done) => <AddNoteForm home={home} onDone={done} /> },
              { key: "sent", label: "Something you sent", form: (done) => <MarkSentForm home={home} kinds={documents} onDone={done} /> },
              { key: "milestone", label: "A milestone", form: (done) => <AddMilestoneForm home={home} onDone={done} /> },
              { key: "due", label: "A due date", form: (done) => <AddDueDateForm home={home} records={records} onDone={done} /> },
            ]}
          />
        )}
        {event.timeline.length === 0 && <p className="quiet">Nothing yet. File an email here from the Inbox, or add something yourself.</p>}
        <Trail entries={event.timeline} home={home} documents={documents} markLabel={variation ? "Mark as your price, notice or another document" : "Mark as a notice, claim or RFI"} readOnly={binned} target={target}
          {...(change ? { change: (entry) => correctionFor(change, entry) } : {})} />
      </section>
    </div>
  );
}
