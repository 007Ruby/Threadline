import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useEvents } from "../api/queries";
import type { EventSummary, EventType } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { SearchExpand } from "../app/SearchExpand";
import { Segmented } from "../app/Segmented";
import { Failed, Loading } from "../app/Status";
import { dayLabel, daysUntil, formatDate, timeLeft } from "../data/dates";
import { EVENT_TYPES, typeLabel } from "./event/types";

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
  if (!event.next_due) return null;
  const left = timeLeft(event.next_due);
  return (
    <p className={`small next-due next-due-${left.urgency}`}>
      {event.status === "closed" ? "Closed, next due" : "Next due"} {formatDate(event.next_due)} <span className="next-due-left">· {left.text}</span>
    </p>
  );
}

/** Every type, with how many events have it. One at a time, and All shows everything. */
function TypeFilter({ events, value, onChange }: { events: EventSummary[]; value: EventType | ""; onChange: (type: EventType | "") => void }) {
  const chips = [{ id: "" as const, label: "All", count: events.length }, ...EVENT_TYPES.map(({ id, label }) => ({ id, label, count: events.filter((event) => event.type === id).length }))];
  return (
    <div className="type-filter" role="group" aria-label="Filter by type">
      {chips.map(({ id, label, count }) => (
        <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>{label} <span>{count}</span></button>
      ))}
    </div>
  );
}

/** One event: its name, how much is in it, and on the right what it needs and by when. The whole row opens it. */
function Row({ event }: { event: EventSummary }) {
  return (
    <li>
      <Link to={`/events/${event.id}${waiting(event) ? "#next" : ""}`} className={event.status === "closed" ? "event-row event-row-closed" : "event-row"}>
        <div>
          <h2>{event.title}</h2>
          <p className="small">{[typeLabel(event.type, event.type_name) || "No type yet", event.where].filter(Boolean).join(" · ")}</p>
          <p className="quiet small">
            {event.item_count} {event.item_count === 1 ? "item" : "items"}{event.last_activity && `, last activity ${dayLabel(event.last_activity.slice(0, 10))}`}
          </p>
        </div>
        <div className="event-row-next">
          <NextDue event={event} />
          {waiting(event) > 0 && <p className="small">{waiting(event)} {waiting(event) === 1 ? "suggestion" : "suggestions"} to review</p>}
        </div>
      </Link>
    </li>
  );
}

export function EventsPage() {
  const project = useProject();
  const events = useEvents(project.id);
  const [query, setQuery] = useState("");
  // In the address, so a filtered list can be linked to and the Back button returns to it.
  const [params, setParams] = useSearchParams();
  const type = EVENT_TYPES.find((entry) => entry.id === params.get("type"))?.id ?? "";
  const [sort, setSort] = useState<Sort>("activity");

  if (events.isPending) return <Loading />;
  if (events.isError) return <Failed error={events.error} />;

  const open = events.data.filter((event) => event.status !== "closed");
  const comingUp = open.filter((event) => event.next_due && daysUntil(event.next_due) <= COMING_UP_DAYS).length;
  // Closed events come last, however the list is sorted.
  const rows = events.data
    .filter((event) => !type || event.type === type)
    .filter((event) => event.title.toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a, b) => {
      if (a.status !== b.status && (a.status === "closed" || b.status === "closed")) return a.status === "closed" ? 1 : -1;
      if (sort === "review" && waiting(a) !== waiting(b)) return waiting(b) - waiting(a);
      return sort === "deadline"
        ? (a.next_due ?? "9999").localeCompare(b.next_due ?? "9999")
        : (b.last_activity ?? "").localeCompare(a.last_activity ?? "");
    });

  return (
    <div className="page record-page">
      <header className="record-header">
        <h1>Events</h1>
        <p className="purpose">Anything that goes wrong or changes on the job, from the first email to a claim if it needs one. Monthly money is in Payments.</p>
        <p className="lede">{open.length} open, {comingUp} with a due date in the next {COMING_UP_DAYS} days.</p>
      </header>
      <div className="events-toolbar">
        <Segmented label="Sort by" value={sort} options={SORTS} onChange={setSort} />
        <SearchExpand label="Search events" value={query} onChange={setQuery} />
        <Link className="btn" to="/events/new">New event</Link>
      </div>
      <TypeFilter events={events.data} value={type} onChange={(next) => setParams(next ? { type: next } : {}, { replace: true })} />
      {rows.length === 0 && <p className="quiet">{type && !query ? `No ${typeLabel(type)} events yet.` : "No events to show. Create an event, or clear the search."}</p>}
      <ul className="event-rows">{rows.map((event) => <Row key={event.id} event={event} />)}</ul>
    </div>
  );
}
