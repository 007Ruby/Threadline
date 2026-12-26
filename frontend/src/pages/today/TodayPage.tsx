import { Link } from "react-router-dom";
import { projectPath, useProjectMutation, useToday } from "../../api/queries";
import type { SmallUpdate, TodayItem } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { dayLabel, dueWords } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { termForRow } from "../glossary/terms";
import { NextBox, NextItem } from "../next/NextBox";

/** Where a row leads. A payment's month and a variation's name are already in the row's own title. */
function placeOf({ event, payment, variation }: TodayItem) {
  if (event) return { name: event.title, kind: "event", to: `/events/${event.id}` };
  if (variation) return { name: variation.title, kind: "variation", to: `/variations/${variation.id}` };
  return { name: `${payment!.month} payment`, kind: "payment", to: `/payments?payment=${payment!.id}` };
}

/** One event, payment or variation: its most urgent thing, and the way to it. */
function row(item: TodayItem) {
  const term = termForRow(item);
  const place = placeOf(item);
  return (
    <NextItem
      key={`${place.to}-${item.id}`}
      title={item.due_date ? `${item.title} ${dueWords(item.due_date)}` : item.title}
      late={item.overdue}
      holder={item.holder}
      help={term && <Term name={term} />}
      text={<>{item.event && <><strong>{place.name}.</strong> </>}{item.text}{item.more > 0 && ` There ${item.more === 1 ? "is 1 more thing" : `are ${item.more} more things`} to look at there.`}</>}
      actions={<Link className="btn" to={place.to} aria-label={`Open ${place.name}`}>Open the {place.kind}</Link>}
    />
  );
}

/** What an update asks, the record it's about, and what saying yes changes. Nothing is left to "this". */
function words(update: SmallUpdate) {
  if (update.kind === "filing") {
    return {
      question: `File this email under “${update.event.title}”?`, yes: "Yes, file it",
      record: { title: update.item.title, date: update.item.date, link: `/?item=${update.item.id}`, quote: "" }, why: update.reason,
      effect: "Yes files it there, where everyone on the project can see it.",
    };
  }
  const answered = update.edits.find((edit) => edit.key === "answered_on")?.value;
  return {
    question: update.title, yes: "Yes, it's answered", record: update.sources[0], why: "",
    effect: `Yes marks it as answered${answered ? ` on ${dayLabel(answered)}` : ""}, so Threadline stops asking you to follow up.`,
  };
}

/** One small update: a yes or no question, with the email it's about in view. */
function SmallUpdateRow({ update }: { update: SmallUpdate }) {
  const project = useProject();
  const toast = useToast();
  const act = useProjectMutation(project.id, ({ path, body }: { path: string; body: unknown }) => sendJson(projectPath(project.id, path), "POST", body));
  const { question, yes, record, why, effect } = words(update);
  const answer = (path: string, body: unknown, done: string) => act.mutateAsync({ path, body }).then(() => toast({ message: done }), () => undefined);
  const accept = () => (update.kind === "filing"
    ? answer(`items/${update.item.id}/link/`, { event_id: update.event.id }, `Filed under ${update.event.title}.`)
    : answer(`suggestions/${update.id}/accept/`, {}, "Marked as answered."));
  return (
    <article className="small-update" aria-label={question}>
      <h3>{question}</h3>
      {record && <p><Link to={record.link}>{record.title}</Link>{record.date && `, ${dayLabel(record.date)}`}{record.quote && <>: “{record.quote}”</>}</p>}
      {why && <p>{why}</p>}
      <p className="quiet">{effect}</p>
      <div className="next-actions">
        <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => void accept()}>{yes}</button>
        {update.kind === "filing"
          ? <Link className="btn" to={`/?item=${update.item.id}`}>Choose somewhere else</Link>
          : <button type="button" className="btn" disabled={act.isPending} onClick={() => void answer(`suggestions/${update.id}/dismiss/`, { reason: "other" }, "Kept as not answered.")}>No</button>}
      </div>
      {act.isError && <Failed error={act.error} />}
    </article>
  );
}

/** Low-risk things Threadline noticed. Notices, claims, amounts and deadlines never come here. */
function SmallUpdates({ updates }: { updates: SmallUpdate[] }) {
  if (!updates.length) return null;
  return (
    <section className="today-extra" aria-label="Updates to confirm">
      <h2>{updates.length} {updates.length === 1 ? "update" : "updates"} to confirm</h2>
      <p className="quiet">Threadline spotted {updates.length === 1 ? "this" : "these"} in your records. Nothing changes until you say yes.</p>
      {updates.map((update) => <SmallUpdateRow key={update.id} update={update} />)}
    </section>
  );
}

/** Today: a link to each event, payment and variation that needs someone, most urgent first. Everything late always shows. */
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
