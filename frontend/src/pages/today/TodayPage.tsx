import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation, useToday } from "../../api/queries";
import type { SmallUpdate, TodayItem } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { formatDate, timeLeft } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { SuggestionCard } from "./SuggestionCard";

function Item({ item }: { item: TodayItem }) {
  if (item.kind === "suggestion") return <SuggestionCard card={item} />;
  if (item.kind === "ask_manager") {
    return (
      <article className="suggestion-card" aria-label={item.title}>
        <strong>{item.title}</strong>
        <p className="small">{item.asked_by} asked a manager to check this. <Link to="/settings?tab=contract-dates">Open Contract dates</Link></p>
      </article>
    );
  }
  const left = timeLeft(item.due_date);
  return (
    <article className="suggestion-card" aria-label={item.title}>
      <header className="row">
        <strong>{item.title}</strong>
        <Link className="small" to={`/events/${item.event.id}`}>{item.event.title}</Link>
        {item.contract && <span className="tag">Contract deadline</span>}
      </header>
      <p className={`small next-due-${left.urgency}`}>{item.overdue ? `Overdue since ${formatDate(item.due_date)}` : `Due ${formatDate(item.due_date)}, ${left.text}`}</p>
    </article>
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
    <section className="suggestion-card" aria-label="Small updates">
      <header className="row">
        <strong>{updates.length} small {updates.length === 1 ? "update" : "updates"}</strong>
        <button type="button" className="btn btn-primary" disabled={acceptAll.isPending} onClick={() => acceptAll.mutate(undefined)}>Accept all</button>
        <button type="button" className="linklike small" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide" : "See them"}</button>
      </header>
      {open && <ul className="small">{updates.map((update) => <li key={update.id}>{label(update)}</li>)}</ul>}
      {acceptAll.isError && <Failed error={acceptAll.error} />}
    </section>
  );
}

/** Today: up to five things, most urgent first. Overdue items and contract deadlines always show. */
export function TodayPage() {
  const project = useProject();
  const today = useToday(project.id);
  const [more, setMore] = useState(false);
  if (today.isPending) return <Loading />;
  if (today.isError) return <Failed error={today.error} />;
  const { items, shown, small } = today.data;
  const visible = more ? items : items.filter((item, index) => index < shown || item.pinned);
  const hidden = items.length - visible.length;
  return (
    <div className="today">
      <div className="page-head"><h1>Today</h1></div>
      {items.length === 0 && small.length === 0 && <p className="quiet">Nothing needs you right now.</p>}
      <div className="stack">
        {visible.map((item) => <Item key={`${item.kind}-${item.id}`} item={item} />)}
        <SmallUpdates updates={small} />
      </div>
      {hidden > 0 && <button type="button" className="btn" onClick={() => setMore(true)}>Show {hidden} more</button>}
    </div>
  );
}
