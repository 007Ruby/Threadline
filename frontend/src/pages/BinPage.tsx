import { Link } from "react-router-dom";
import { projectPath, useBin, useProjectMutation } from "../api/queries";
import { useProject } from "../app/ProjectContext";
import { Failed, Loading } from "../app/Status";
import { LoadingButton } from "../app/LoadingButton";
import { useToast } from "../app/Toast";
import { formatDate } from "../data/dates";
import { sendJson } from "../lib/api";
import { homeLink } from "./sources/links";

function binnedOn(iso: string, by: string) {
  return `Moved here ${formatDate(iso.slice(0, 10))}${by ? ` by ${by}` : ""}`;
}

/** What's been moved out of the way. Nothing here is deleted: restoring puts it back exactly where it was. */
export function BinPage() {
  const project = useProject();
  const bin = useBin(project.id);
  const toast = useToast();
  const restoreEvent = useProjectMutation(project.id, (id: string) => sendJson(projectPath(project.id, `events/${id}/restore/`), "POST"));
  const restoreItem = useProjectMutation(project.id, (id: string) => sendJson(projectPath(project.id, `items/${id}/restore/`), "POST"));

  if (bin.isPending) return <Loading />;
  if (bin.isError) return <Failed error={bin.error} />;
  const { events, items, can_restore: canRestore } = bin.data;
  const failure = restoreEvent.error ?? restoreItem.error;

  return (
    <>
      <div className="page-head">
        <h1>Bin</h1>
        <p>Events, variations and records moved out of the way. Nothing here is deleted, and restoring puts it back where it was.</p>
      </div>
      {failure && <Failed error={failure} />}
      {events.length === 0 && items.length === 0 && <p className="quiet bin-empty">The Bin is empty.</p>}
      {events.length > 0 && (
        <section className="bin-section" aria-label="Binned events">
          <h2>{events.some((event) => event.variation_id) ? "Events and variations" : "Events"}</h2>
          <ul className="bin-list">
            {events.map((event) => (
              <li key={event.id} className="bin-row">
                <div className="bin-text">
                  <Link to={homeLink(event)} className="bin-title">{event.title}</Link>
                  <p className="quiet small">
                    {event.variation_id && "Variation · "}{event.item_count} {event.item_count === 1 ? "record" : "records"} · {binnedOn(event.binned_at, event.binned_by)}
                  </p>
                </div>
                {canRestore && (
                  <LoadingButton
                    type="button"
                    pending={restoreEvent.isPending && restoreEvent.variables === event.id}
                    onClick={() => restoreEvent.mutate(event.id, { onSuccess: () => toast({ message: `Restored “${event.title}”.` }) })}
                  >
                    Restore
                  </LoadingButton>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {items.length > 0 && (
        <section className="bin-section" aria-label="Binned records">
          <h2>Your records</h2>
          <ul className="bin-list">
            {items.map((item) => (
              <li key={item.id} className="bin-row">
                <div className="bin-text">
                  <span className="bin-title">{item.title}</span>
                  <p className="quiet small">
                    {item.kind === "email" ? "Email" : "Record"} from {formatDate(item.occurred_on)} · {binnedOn(item.binned_at, item.binned_by)}
                  </p>
                </div>
                {/* Binned records are your own unfiled ones, so you restore them yourself. */}
                <LoadingButton
                  type="button"
                  pending={restoreItem.isPending && restoreItem.variables === item.id}
                  onClick={() => restoreItem.mutate(item.id, { onSuccess: () => toast({ message: `Restored “${item.title}” to the inbox.` }) })}
                >
                  Restore
                </LoadingButton>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!canRestore && events.length > 0 && (
        <p className="quiet small">Only project managers can restore events and variations from the Bin.</p>
      )}
    </>
  );
}
