import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useEventSuggestions, useProjectMutation } from "../../api/queries";
import type { SuggestionCard as Card } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { clauseLink } from "../sources/SourceDetails";

const REMIND = [
  { id: "tomorrow", label: "Tomorrow" },
  { id: "three_days", label: "In 3 days" },
  { id: "next_week", label: "Next week" },
];

const shown = (value: string | null) => (value && /^\d{4}-\d{2}-\d{2}$/.test(value) ? formatDate(value) : value === "yes" ? "Yes, claim" : value === "no" ? "No claim needed" : value ?? "");

function useAct(card: Card) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson<{ event_id?: string | null; item_id?: string | null; payment_id?: string | null }>(projectPath(project.id, `suggestions/${card.id}/${action}/`), "POST", body ?? {}),
  );
}

/** Why? The exact clause and the emails behind the card, each a link. */
function Why({ card }: { card: Card }) {
  return (
    <div className="why-popup" role="dialog" aria-label="Why Threadline suggests this">
      {card.clause && (
        <p>
          <strong>Contract:</strong> <Link to={clauseLink(card.clause.chunk_id, card.clause.quote)}>{card.clause.label}</Link>
          <br />“{card.clause.quote}”
        </p>
      )}
      {card.sources.map((source) => (
        <p key={source.item_id}>
          <strong>{formatDate(source.date)}:</strong> <Link to={`/?item=${source.item_id}`}>{source.title}</Link>
          {source.quote && <><br />“{source.quote}”</>}
        </p>
      ))}
      {card.due_date && <p className="small">Due {formatDate(card.due_date)}, worked out from the confirmed contract date.</p>}
    </div>
  );
}

/** Edit: only date pickers and choices. The proposal stays beside what you pick, with undo. */
function Edits({ card, onDone }: { card: Card; onDone: () => void }) {
  const act = useAct(card);
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(card.edits.map((edit) => [edit.key, edit.value ?? edit.ai_value ?? (edit.kind === "date" ? toIso(new Date()) : edit.options?.[0]?.id ?? "")])),
  );
  return (
    <form className="row" onSubmit={(event) => { event.preventDefault(); act.mutate({ action: "edit", body: { values } }, { onSuccess: onDone }); }}>
      {card.edits.map((edit) => (
        <label key={edit.key} className="field">
          {edit.label}
          {edit.kind === "date" ? (
            <input type="date" value={values[edit.key]} onChange={(event) => setValues({ ...values, [edit.key]: event.target.value })} />
          ) : edit.kind === "number" ? (
            <input type="number" min="0" step="0.01" value={values[edit.key]} onChange={(event) => setValues({ ...values, [edit.key]: event.target.value })} />
          ) : (
            <select value={values[edit.key]} onChange={(event) => setValues({ ...values, [edit.key]: event.target.value })}>
              {edit.options?.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
            </select>
          )}
        </label>
      ))}
      <button type="submit" className="btn">Save</button>
      <button type="button" className="btn btn-quiet" onClick={onDone}>Cancel</button>
      {act.isError && <Failed error={act.error} />}
    </form>
  );
}

function Dismiss({ card, onDone }: { card: Card; onDone: () => void }) {
  const act = useAct(card);
  const [reason, setReason] = useState("");
  const [doneOn, setDoneOn] = useState(toIso(new Date()));
  return (
    <div className="stack" role="group" aria-label="Why dismiss it?">
      <div className="row">
        {card.dismiss_reasons.map((option) => (
          <button key={option.id} type="button" className={reason === option.id ? "btn btn-primary" : "btn"}
            onClick={() => (option.id === "already_done" ? setReason(option.id) : act.mutate({ action: "dismiss", body: { reason: option.id } }))}>
            {option.label}
          </button>
        ))}
        <button type="button" className="btn btn-quiet" onClick={onDone}>Cancel</button>
      </div>
      {reason === "already_done" && (
        <div className="row">
          <label className="field">Done on<input type="date" value={doneOn} onChange={(event) => setDoneOn(event.target.value)} /></label>
          <button type="button" className="btn btn-primary" onClick={() => act.mutate({ action: "dismiss", body: { reason, done_on: doneOn } })}>Save</button>
        </div>
      )}
      {act.isError && <Failed error={act.error} />}
    </div>
  );
}

/** One suggestion: title, one-line reason, main action, Edit, Dismiss, Why?. */
export function SuggestionCard({ card }: { card: Card }) {
  const act = useAct(card);
  const navigate = useNavigate();
  const [mode, setMode] = useState<"" | "edit" | "dismiss" | "remind">("");
  const [why, setWhy] = useState(false);
  const [ticked, setTicked] = useState(card.changes.map((change) => change.field));
  const accept = () =>
    act.mutate({ action: "accept", body: card.changes.length ? { ticked } : {} }, {
      onSuccess: (result) => {
        // Steps that happen on the event, such as writing a claim, open it.
        if (result.event_id && ["detailed_claim_due", "interim_claim_due", "final_claim_due", "late_reply_follow_up", "rfi_needed"].includes(card.type)) navigate(`/events/${result.event_id}`);
        // A payment follow-up answers the email being chased; other payment steps open the payment.
        else if (result.item_id) navigate(`/?item=${result.item_id}`);
        else if (result.payment_id) navigate(`/payments?payment=${result.payment_id}`);
      },
    });
  const edited = card.edits.filter((edit) => edit.value !== null && edit.value !== edit.ai_value);
  return (
    <article className="suggestion-card" aria-label={card.title} id={`suggestion-${card.id}`}>
      <header className="row">
        <strong>{card.title}</strong>
        {card.event && <Link className="small" to={`/events/${card.event.id}`}>{card.event.title}</Link>}
        {card.payment && <Link className="small" to={`/payments?payment=${card.payment.id}`}>{card.payment.month} payment</Link>}
        {card.due_date && <span className="tag tag-due">Due {formatDate(card.due_date)}</span>}
      </header>
      <p className="small">{card.reason}</p>
      {card.new_evidence && <p className="small tag-suggested">{card.new_evidence}</p>}
      {card.changes.length > 0 && (
        <ul className="changes">
          {card.changes.map((change) => (
            <li key={change.field}>
              <label className="row small">
                <input type="checkbox" checked={ticked.includes(change.field)}
                  onChange={() => setTicked(ticked.includes(change.field) ? ticked.filter((f) => f !== change.field) : [...ticked, change.field])} />
                {change.label}: Threadline says {shown(change.current)} → Email says {shown(change.proposed)}
              </label>
            </li>
          ))}
        </ul>
      )}
      {edited.length > 0 && (
        <p className="small">
          {edited.map((edit) => `${edit.label}: Threadline suggested ${shown(edit.ai_value)}, you chose ${shown(edit.value)}`).join(". ")}.{" "}
          <button type="button" className="linklike" onClick={() => act.mutate({ action: "undo-edit" })}>Undo</button>
        </p>
      )}
      {mode === "" && (
        <div className="row">
          <button type="button" className="btn btn-primary" disabled={act.isPending || (card.changes.length > 0 && !ticked.length)} onClick={accept}>{card.action}</button>
          {card.edits.length > 0 && <button type="button" className="btn" onClick={() => setMode("edit")}>Edit</button>}
          <button type="button" className="btn" onClick={() => setMode("dismiss")}>Dismiss</button>
          {card.can_remind && <button type="button" className="btn btn-quiet" onClick={() => setMode("remind")}>Remind me later</button>}
          <button type="button" className="why-button" aria-expanded={why} onClick={() => setWhy(!why)}>Why?</button>
        </div>
      )}
      {mode === "edit" && <Edits card={card} onDone={() => setMode("")} />}
      {mode === "dismiss" && <Dismiss card={card} onDone={() => setMode("")} />}
      {mode === "remind" && (
        <div className="row" role="group" aria-label="Remind me">
          {REMIND.map((option) => <button key={option.id} type="button" className="btn" onClick={() => act.mutate({ action: "remind", body: { choice: option.id } })}>{option.label}</button>)}
          <button type="button" className="btn btn-quiet" onClick={() => setMode("")}>Cancel</button>
        </div>
      )}
      {why && <Why card={card} />}
      {act.isError && <Failed error={act.error} />}
    </article>
  );
}

/** The cards on one event, where the event list's marker leads. */
export function EventSuggestions({ eventId }: { eventId: string }) {
  const project = useProject();
  const cards = useEventSuggestions(project.id, eventId);
  if (!cards.data?.length) return null;
  return (
    <section className="stack" aria-label="Suggestions" id="suggestions">
      <h2>Suggestions</h2>
      {cards.data.map((card) => <SuggestionCard key={card.id} card={card} />)}
    </section>
  );
}
