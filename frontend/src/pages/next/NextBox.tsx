import { useId, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { DueWhy } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { dayLabel } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { ReportForm } from "../reports/ReportForm";
import { clauseLink } from "../sources/links";

// Enough to act on without becoming a list to work through.
const SHOWN = 3;

/** The pale blue box at the top of an event, a payment and Payments. It's always there, and often has nothing to say. */
export function NextBox({ children, empty, shown: limit = SHOWN }: { children: ReactNode[]; empty: string; shown?: number }) {
  const [all, setAll] = useState(false);
  const shown = all ? children : children.slice(0, limit);
  return (
    <section className="whats-next" aria-labelledby="whats-next" id="next">
      <h2 id="whats-next" className="next-label">What's next</h2>
      {children.length === 0 ? <p className="next-empty">{empty}</p> : <div className="next-list">{shown}</div>}
      {children.length > shown.length && (
        <div><button type="button" className="btn btn-quiet" onClick={() => setAll(true)}>Show {children.length - shown.length} more</button></div>
      )}
    </section>
  );
}

/** Something you can do but usually don't need to. says is one line on what it does, so nobody has to guess. */
export interface MoreOption { label: string; says: string; onSelect: () => void }

/** An option that only shows sometimes, for building the list. */
export const option = (show: unknown, label: string, says: string, onSelect: () => void): MoreOption[] => (show ? [{ label, says, onSelect }] : []);

export function MoreList({ options, onPick }: { options: MoreOption[]; onPick: () => void }) {
  const id = useId();
  return (
    <div className="more-panel" role="group" aria-label="More">
      {options.map(({ label, says, onSelect }, index) => (
        <button key={label} type="button" aria-label={label} aria-describedby={`${id}-${index}`} onClick={() => { onPick(); onSelect(); }}>
          <strong>{label}</strong><span id={`${id}-${index}`}>{says}</span>
        </button>
      ))}
    </div>
  );
}

/** Why? in the corner of an item, away from the buttons that do something. */
export interface WhyToggle { open: boolean; toggle: () => void }

export const WhyCorner = ({ open, toggle }: WhyToggle) => <button type="button" className="btn btn-quiet next-why" aria-expanded={open} onClick={toggle}>Why?</button>;

/**
 * One thing to do: what, a sentence about it, then the buttons. At most two do the usual things, unless it's a real
 * choice, where every answer shows. Why? is in the corner, and the rest wait under More. What they open goes below.
 */
export function NextItem({ title, text, late, holder, help, why, actions, more = [], children }: { why?: WhyToggle | false | null | undefined; more?: MoreOption[]; title: string; holder?: "engineer" | "employer" | null | undefined; help?: ReactNode; text?: ReactNode; late?: boolean; actions?: ReactNode; children?: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <article className="next-item" aria-label={title}>
      {why && <WhyCorner {...why} />}
      {holder && <p className="turn">{holder === "engineer" ? "With the Engineer" : "With the Employer"}</p>}
      <div className="next-title"><h3 className={late ? "due-text" : undefined}>{title}</h3>{help}</div>
      {text && <p>{text}</p>}
      {(actions || more.length > 0) && (
        <div className="next-actions">
          {actions}
          {more.length > 0 && <button type="button" className="btn btn-quiet next-more" aria-expanded={open} onClick={() => setOpen(!open)}>More</button>}
        </div>
      )}
      {open && more.length > 0 && <MoreList options={more} onPick={() => setOpen(false)} />}
      {children}
    </article>
  );
}

const cleanQuote = (quote: string) => (quote.length > 220 ? `${quote.slice(0, 220).trimEnd()}…` : quote);

/** Where the number of days comes from: the clause itself, or whoever chose it. There's always something to open. */
function Period({ why }: { why: DueWhy }) {
  const { clause } = why;
  const words = clause && (
    <>
      {clause.quote ? `“${cleanQuote(clause.quote)}” ` : ""}
      {clause.chunk_id ? <Link to={clauseLink(clause.chunk_id, clause.quote)}>Open {clause.label || "the clause"}</Link> : <>{clause.label && `${clause.label}. `}<Link to="/contract">Open the contract</Link></>}
    </>
  );
  const dates = <Link to="/settings?tab=contract-dates">Open Contract dates</Link>;
  if (why.target_by) return <>{why.target_by} set this target. The contract gives no number of days{words ? <>: {words}</> : <>. {dates}</>}</>;
  if (why.entered_by && why.origin === "contract") return <>{why.entered_by} entered it by hand. {words ? <>Compare it with the clause: {words}</> : <>It isn't linked to a clause. {dates}</>}</>;
  if (words) return why.entered_by ? <>{why.entered_by} added this date, using: {words}</> : words;
  return <>{why.entered_by ? `${why.entered_by} added this date by hand. ` : ""}It isn't linked to a clause. {why.origin === "contract" ? dates : <Link to="/contract">Open the contract</Link>}</>;
}

/**
 * Why? The one explanation of a date, used everywhere a date has one: where the period comes from, what started the
 * clock, and the count. Each part links to where it can be checked. What a word means is the question mark's job.
 */
export function WhyDue({ why, deadlineId }: { why: DueWhy; deadlineId?: string | null }) {
  const [reporting, setReporting] = useState(false);
  const { record, place } = why;
  return (
    <div className="why-panel" role="group" aria-label="Why this date">
      <dl>
        <div>
          <dt>{why.clause && !why.target_by && !(why.entered_by && why.origin === "contract") ? "Your contract" : "Where the period comes from"}</dt>
          <dd><Period why={why} /></dd>
        </div>
        <div>
          <dt>What started it</dt>
          <dd>{record ? <>“{record.title}”, {dayLabel(record.date)}. <Link to={record.link}>Open it</Link></> : <>{why.started}{why.start && `, ${dayLabel(why.start)}`}. <Link to={place.link}>Open {place.title}</Link></>}</dd>
        </div>
        <div>
          <dt>How the date is counted</dt>
          <dd>
            {why.start && why.days !== null
              ? `${dayLabel(why.start)}${why.start_label ? ` (${why.start_label})` : ""} plus ${why.days} ${why.basis} days is ${why.due ? dayLabel(why.due) : "not known yet"}.`
              : "It was entered by hand."}
            {why.changed && ` Then changed by hand to ${dayLabel(why.changed.to)}${why.changed.reason ? `: ${why.changed.reason}` : ""}.`}
          </dd>
        </div>
      </dl>
      {why.note && <p className="small">{why.note}</p>}
      {why.accepted_by && <p className="small quiet">Suggested by the AI and accepted by {why.accepted_by}.{why.reason && ` ${why.reason}`}</p>}
      {/* Only the AI's own reading can be wrong in a way worth reporting. */}
      {why.origin === "ai" && deadlineId && !reporting && (
        <div><button type="button" className="linklike small" onClick={() => setReporting(true)}>This source is wrong</button></div>
      )}
      {reporting && deadlineId && <ReportForm kind="wrong_source" targetId={deadlineId} prompt="What's wrong with this source?" />}
    </div>
  );
}

/** A date and one button, for anything that only needs to know when. */
export function DateForm({ label, initial, save, pending, onSave, error, children }: {
  label: string; initial: string; save: string; pending?: boolean; onSave: (day: string) => void; error?: unknown; children?: ReactNode;
}) {
  const [day, setDay] = useState(initial);
  return (
    <form className="next-form" onSubmit={(event) => { event.preventDefault(); onSave(day); }}>
      <label className="field">{label}<input type="date" value={day} onChange={(event) => setDay(event.target.value)} /></label>
      {children}
      <button type="submit" className="btn" disabled={!day || pending}>{save}</button>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}

/** Change a due date by hand, or go back to the counted one, which is never lost. */
export function ChangeDate({ deadlineId, date, counted, onDone }: { deadlineId: string; date: string; counted: string | null; onDone: () => void }) {
  const project = useProject();
  const update = useProjectMutation(project.id, (due: string | null) =>
    sendJson(projectPath(project.id, `deadlines/${deadlineId}/`), "PATCH", { due_date_override: due }),
  );
  return (
    <DateForm label="Due date" initial={date} save="Save" pending={update.isPending} error={update.error} onSave={(day) => update.mutate(day, { onSuccess: onDone })}>
      {counted && (
        <button type="button" className="btn btn-quiet" onClick={() => update.mutate(null, { onSuccess: onDone })}>Go back to {dayLabel(counted)}</button>
      )}
    </DateForm>
  );
}
