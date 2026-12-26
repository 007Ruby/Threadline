import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { DueWhy } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { dayLabel } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { ReportForm } from "../reports/ReportForm";
import { clauseLink } from "../sources/SourceDetails";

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

/** One thing to do: what, a sentence about it, then the buttons. Anything they open goes below. */
export function NextItem({ title, text, late, holder, help, actions, children }: { title: string; holder?: "engineer" | "employer" | null | undefined; help?: ReactNode; text?: ReactNode; late?: boolean; actions?: ReactNode; children?: ReactNode }) {
  return (
    <article className="next-item" aria-label={title}>
      {holder && <p className="turn">{holder === "engineer" ? "With the Engineer" : "With the Employer"}</p>}
      <div className="next-title"><h3 className={late ? "due-text" : undefined}>{title}</h3>{help}</div>
      {text && <p>{text}</p>}
      {actions && <div className="next-actions">{actions}</div>}
      {children}
    </article>
  );
}

const cleanQuote = (quote: string) => (quote.length > 220 ? `${quote.slice(0, 220).trimEnd()}…` : quote);

/** Why? The contract's words, the record that started the clock, and the count, each linked to where it came from. */
export function WhyDue({ why, deadlineId }: { why: DueWhy; deadlineId?: string | null }) {
  const [reporting, setReporting] = useState(false);
  return (
    <div className="why-panel" role="group" aria-label="Why this date">
      <dl>
        <div>
          <dt>Your contract</dt>
          <dd>
            {why.clause ? (
              <>
                {why.clause.quote ? `“${cleanQuote(why.clause.quote)}” ` : ""}
                {why.clause.chunk_id ? <Link to={clauseLink(why.clause.chunk_id, why.clause.quote)}>Open {why.clause.label || "the clause"}</Link> : why.clause.label}
              </>
            ) : "No clause was recorded for this date."}
          </dd>
        </div>
        {why.record && (
          <div>
            <dt>The record that started it</dt>
            <dd>“{why.record.title}”, {dayLabel(why.record.date)}. <Link to={why.record.link ?? `?item=${why.record.item_id}`}>Open it</Link></dd>
          </div>
        )}
        <div>
          <dt>How the date is counted</dt>
          <dd>
            {why.start && why.days !== null
              ? `${dayLabel(why.start)}${why.start_label ? ` (${why.start_label})` : ""} plus ${why.days} ${why.basis} days is ${why.due ? dayLabel(why.due) : "not known yet"}.`
              : "It was entered by hand."}
          </dd>
        </div>
      </dl>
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
