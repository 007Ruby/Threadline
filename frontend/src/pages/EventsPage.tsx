import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useEvents, useProjectMutation } from "../api/queries";
import type { EventSummary } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { LoadingButton } from "../app/LoadingButton";
import { SearchExpand } from "../app/SearchExpand";
import { Segmented } from "../app/Segmented";
import { WhyButton } from "./sources/WhyButton";
import { Failed, Loading } from "../app/Status";
import { daysUntil, formatDate, timeLeft } from "../data/dates";
import { sendJson } from "../lib/api";

type Sort = "activity" | "deadline" | "review";
const SORTS: { id: Sort; label: string }[] = [
  { id: "activity", label: "Last activity" },
  { id: "deadline", label: "Next due date" },
  { id: "review", label: "Needs review first" },
];
// Due dates this close count toward "coming up" in the page summary.
const COMING_UP_DAYS = 14;

function waiting(event: EventSummary) {
  return event.suggestion_count ?? 0;
}

function NextDue({ event }: { event: EventSummary }) {
  if (!event.next_due) return <p className="small quiet">No due dates</p>;
  const left = timeLeft(event.next_due);
  return (
    <p className={`small next-due next-due-${left.urgency}`}>
      Next due {formatDate(event.next_due)} <span className="next-due-left">· {left.text}</span>
    </p>
  );
}

export function EventsPage() {
  const project = useProject();
  const events = useEvents(project.id);
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [title, setTitle] = useState("");
  const [sort, setSort] = useState<Sort>("activity");
  const create = useProjectMutation(project.id, () =>
    sendJson<{ id: string }>(projectPath(project.id, "events/"), "POST", { title: title.trim() }),
  );

  if (events.isPending) return <Loading />;
  if (events.isError) return <Failed error={events.error} />;

  const open = events.data.filter((event) => event.status !== "closed");
  const comingUp = open.filter((event) => event.next_due && daysUntil(event.next_due) <= COMING_UP_DAYS).length;
  const cards = events.data
    .filter((event) => event.title.toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a, b) => {
      if (sort === "review" && waiting(a) !== waiting(b)) return waiting(b) - waiting(a);
      return sort === "deadline"
        ? (a.next_due ?? "9999").localeCompare(b.next_due ?? "9999")
        : (b.last_activity ?? "").localeCompare(a.last_activity ?? "");
    });

  return (
    <>
      <div className="page-head">
        <h1>Events</h1>
        <p>{open.length} open · {comingUp} with a due date in the next {COMING_UP_DAYS} days</p>
      </div>
      <div className="events-toolbar">
        <SearchExpand label="Search events" value={query} onChange={setQuery} />
        <Segmented label="Sort by" value={sort} options={SORTS} onChange={setSort} />
        <form
          className="row push-right"
          onSubmit={(event) => {
            event.preventDefault();
            create.mutate(undefined, { onSuccess: (created) => navigate(`/events/${created.id}`) });
          }}
        >
          <label className="field">
            New event title
            <input value={title} onChange={(event) => setTitle(event.target.value)} />
          </label>
          <LoadingButton type="submit" className="btn btn-primary" pending={create.isPending} disabled={!title.trim()}>Create event</LoadingButton>
        </form>
      </div>
      {create.isError && <Failed error={create.error} />}
      {cards.length === 0 && <p className="quiet">No events to show. Create an event, or clear the search.</p>}
      <div className="event-grid">
        {cards.map((event) => (
          <div key={event.id} className="event-card-wrap">
            <Link to={`/events/${event.id}${waiting(event) ? "#suggestions" : ""}`} className={event.status === "closed" ? "event-card event-card-closed" : "event-card"}>
              <h2>{event.title}</h2>
              {waiting(event) > 0 && (
                <p>
                  <span className="tag tag-attention">
                    {waiting(event)} {waiting(event) === 1 ? "suggestion" : "suggestions"} to review
                  </span>
                </p>
              )}
              <p className="quiet small">{event.status === "open" ? "Open" : "Closed"}, {event.item_count} {event.item_count === 1 ? "item" : "items"}</p>
              {event.last_activity && <p className="small quiet">Last activity {formatDate(event.last_activity.slice(0, 10))}</p>}
              <NextDue event={event} />
            </Link>
            {/* Outside the card's link, as a button can't sit inside a link. */}
            {event.next_due_id && <WhyButton deadlineId={event.next_due_id} />}
          </div>
        ))}
      </div>
    </>
  );
}
