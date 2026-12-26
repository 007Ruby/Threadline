import { useState } from "react";
import { Link } from "react-router-dom";
import { useCalendar } from "../api/queries";
import type { CalendarDay } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { homeLink } from "./sources/links";
import { WhyButton } from "./sources/WhyButton";
import { Failed, Loading } from "../app/Status";
import { formatDate, monthGrid, parseIso, toIso } from "../data/dates";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MAX_ITEMS = 3;
const EMPTY_DAY: CalendarDay = { entries: [], items: [] };

type Entry = CalendarDay["entries"][number];

function entryLink(entry: Entry): string {
  if (entry.payment_id || entry.variation_id) return homeLink({ id: "", payment_id: entry.payment_id, variation_id: entry.variation_id });
  return entry.kind === "event" ? `/events/${entry.event_id}` : `/events/${entry.event_id}?item=${entry.id}`;
}

function itemLink(item: CalendarDay["items"][number]): string {
  return item.event_id ? `/events/${item.event_id}?item=${item.id}` : `/?item=${item.id}`;
}

export function CalendarPage() {
  const project = useProject();
  const now = new Date();
  const today = toIso(now);
  const [view, setView] = useState({ year: now.getFullYear(), month: now.getMonth() });
  const [selected, setSelected] = useState<string | null>(null);
  const monthKey = `${view.year}-${String(view.month + 1).padStart(2, "0")}`;
  const calendar = useCalendar(project.id, monthKey);

  const shift = (delta: number) => {
    const next = new Date(view.year, view.month + delta, 1);
    setView({ year: next.getFullYear(), month: next.getMonth() });
  };
  const title = new Date(view.year, view.month, 1).toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  const dayOf = (date: string) => calendar.data?.[date] ?? EMPTY_DAY;
  const selectedDay = selected ? dayOf(selected) : null;

  return (
    <>
      <div className="row calendar-head">
        <h1>{title}</h1>
        <div className="row push-right">
          <button type="button" className="btn" onClick={() => shift(-1)}>Previous month</button>
          <button type="button" className="btn" onClick={() => setView({ year: now.getFullYear(), month: now.getMonth() })}>Today</button>
          <button type="button" className="btn" onClick={() => shift(1)}>Next month</button>
        </div>
      </div>
      {calendar.isPending && <Loading />}
      {calendar.isError && <Failed error={calendar.error} />}
      <div className="calendar" role="grid" aria-label={title}>
        {WEEKDAYS.map((day) => <div key={day} className="weekday" role="columnheader">{day}</div>)}
        {monthGrid(view.year, view.month).map((date) => {
          const inMonth = parseIso(date).getMonth() === view.month;
          // The API returns one month, so days from neighbouring months stay empty here.
          const day = inMonth ? dayOf(date) : EMPTY_DAY;
          const hidden = day.entries.length - MAX_ITEMS;
          const hasDue = day.entries.some((entry) => entry.kind === "due");
          const classes = ["day", inMonth ? "" : "day-outside", date === today ? "day-today" : "", hasDue ? "day-has-due" : ""];
          return (
            <div key={date} role="gridcell" className={classes.join(" ")}>
              <button
                type="button"
                className="day-number"
                aria-label={`Open ${formatDate(date)}`}
                aria-pressed={selected === date}
                onClick={() => setSelected(date)}
              >
                {parseIso(date).getDate()}
              </button>
              <div className="day-items">
                {day.entries.slice(0, MAX_ITEMS).map((entry) => (
                  <Link key={entry.id} to={entryLink(entry)} className={entry.kind === "due" ? "day-item day-item-due" : "day-item"}>
                    {entry.label}
                  </Link>
                ))}
                {hidden > 0 && <button type="button" className="linklike small" onClick={() => setSelected(date)}>+{hidden} more</button>}
                {day.items.length > 0 && (
                  <button type="button" className="linklike small email-count" onClick={() => setSelected(date)}>
                    {day.items.length} {day.items.length === 1 ? "record" : "records"}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
      {selected && selectedDay && (
        <section className="day-panel" aria-label={`Activity on ${formatDate(selected)}`}>
          <h2>{formatDate(selected)}</h2>
          {selectedDay.entries.length === 0 && selectedDay.items.length === 0 && <p className="quiet">Nothing was recorded on this day.</p>}
          {selectedDay.entries.length > 0 && (
            <ul>
              {selectedDay.entries.map((entry) => (
                <li key={entry.id}>
                  <Link to={entryLink(entry)} className={entry.kind === "due" ? "due-text" : ""}>{entry.label}</Link>{" "}
                  {entry.kind === "due" && (entry.payment_id || entry.variation_id ? entry.why && <WhyButton why={entry.why} /> : <WhyButton deadlineId={entry.id} />)}
                </li>
              ))}
            </ul>
          )}
          {selectedDay.items.length > 0 && (
            <>
              <h3>Records</h3>
              <ul>
                {selectedDay.items.map((item) => <li key={item.id}><Link to={itemLink(item)}>{item.title}</Link></li>)}
              </ul>
            </>
          )}
        </section>
      )}
    </>
  );
}
