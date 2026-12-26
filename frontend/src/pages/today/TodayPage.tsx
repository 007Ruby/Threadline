import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation, useToday } from "../../api/queries";
import type { SmallUpdate, TodayItem } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { dueWords } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { termForRow } from "../glossary/terms";
import { NextBox, NextItem } from "../next/NextBox";

/** One event or payment: its most urgent thing, and the way to it. */
function row(item: TodayItem) {
  const term = termForRow(item);
  const place = item.event ? { name: item.event.title, to: `/events/${item.event.id}` } : { name: `${item.payment!.month} payment`, to: `/payments?payment=${item.payment!.id}` };
  return (
    <NextItem
      key={`${place.to}-${item.id}`}
      title={item.due_date ? `${item.title} ${dueWords(item.due_date)}` : item.title}
      late={item.overdue}
      holder={item.holder}
      help={term && <Term name={term} />}
      text={<>{item.event && <><strong>{place.name}.</strong> </>}{item.text}{item.more > 0 && ` There ${item.more === 1 ? "is 1 more thing" : `are ${item.more} more things`} to look at there.`}</>}
      actions={<Link className="btn" to={place.to} aria-label={`Open ${place.name}`}>{item.event ? "Open the event" : "Open the payment"}</Link>}
    />
  );
}

function label(update: SmallUpdate) {
  return update.kind === "filing" ? `File “${update.item.title}” under ${update.event.title}` : `${update.title}: ${update.reason}`;
}

/** Low-risk updates together, with one Accept all. Notices, claims, amounts and deadlines never come here. */
function SmallUpdates({ updates }: { updates: SmallUpdate[] }) {
  const project = useProject();
  const acceptAll = useProjectMutation(project.id, async () => {
    for (const update of updates) {
      if (update.kind === "filing") await sendJson(projectPath(project.id, `items/${update.item.id}/link/`), "POST", { event_id: update.event.id });
      else await sendJson(projectPath(project.id, `suggestions/${update.id}/accept/`), "POST", {});
    }
  });
  const [open, setOpen] = useState(false);
  if (!updates.length) return null;
  return (
    <section className="today-extra" aria-label="Small updates">
      <h2>{updates.length} small {updates.length === 1 ? "update" : "updates"}</h2>
      <p className="quiet">Low-risk changes Threadline is fairly sure of.</p>
      <div className="next-actions">
        <button type="button" className="btn" disabled={acceptAll.isPending} onClick={() => acceptAll.mutate(undefined)}>Accept all</button>
        <button type="button" className="btn btn-quiet" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide" : "See what"}</button>
      </div>
      {open && <ul>{updates.map((update) => <li key={update.id}>{label(update)}</li>)}</ul>}
      {acceptAll.isError && <Failed error={acceptAll.error} />}
    </section>
  );
}

/** Today: a link to each event and payment that needs someone, most urgent first. Everything late always shows. */
export function TodayPage() {
  const project = useProject();
  const today = useToday(project.id);
  if (today.isPending) return <Loading />;
  if (today.isError) return <Failed error={today.error} />;
  const { items, shown, small, asked } = today.data;
  const late = items.filter((item) => item.overdue).length;
  const count = items.length === 1 ? "1 thing needs you" : `${items.length} things need you`;
  return (
    <div className="page record-page">
      <header className="record-header">
        <h1>Today</h1>
        {items.length > 0 && <p className="lede">{count}{late > 0 && `, and ${late === 1 ? "1 is" : `${late} are`} late`}.</p>}
      </header>
      <NextBox empty="Nothing needs you right now." shown={Math.max(shown, late)}>{items.map(row)}</NextBox>
      <SmallUpdates updates={small} />
      {asked.length > 0 && (
        <section className="today-extra" aria-label="Contract dates to check">
          <h2>Colleagues asked you to check</h2>
          <ul>{asked.map((date) => <li key={date.rule}>{date.label}, asked by {date.asked_by}</li>)}</ul>
          <div><Link className="btn" to="/settings?tab=contract-dates">Open Contract dates</Link></div>
        </section>
      )}
    </div>
  );
}
