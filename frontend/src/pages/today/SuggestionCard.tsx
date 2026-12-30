import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { Draft, SuggestionCard as Card } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { dayLabel, dueWords, formatDate, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { termForCard } from "../glossary/terms";
import { MoreList, option, WhyCorner } from "../next/NextBox";
import { IpcForm, MoneyInForm, StatementSentForm, type Checked } from "../payments/PaymentForms";
import { AnswerForm, PriceForm, type PriceSent } from "../variations/VariationForms";
import { clauseLink, homeLink } from "../sources/links";

const REMIND = [
  { id: "tomorrow", label: "Tomorrow" },
  { id: "three_days", label: "In 3 days" },
  { id: "next_week", label: "Next week" },
];

const shown = (value: string | null) => (value && /^\d{4}-\d{2}-\d{2}$/.test(value) ? formatDate(value) : value === "yes" ? "Yes, claim" : value === "no" ? "No claim needed" : value ?? "");

function useAct(card: Card) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson<{ event_id?: string | null; item_id?: string | null; payment_id?: string | null; link?: string }>(projectPath(project.id, `suggestions/${card.id}/${action}/`), "POST", body ?? {}),
  );
}

/** The record a card is about, always in view, so "this" is never left to guess. */
export function CardSource({ source }: { source: Card["sources"][number] }) {
  return (
    <p className="card-source">
      <Link to={source.link}>{source.title}</Link>, {dayLabel(source.date)}
      {source.quote && <>: <q>{source.quote}</q></>}
    </p>
  );
}

function Clause({ name, clause }: { name: string; clause: NonNullable<Card["clause"]> }) {
  return (
    <p>
      <strong>{name}:</strong> <Link to={clauseLink(clause.chunk_id, clause.quote)}>{clause.label}</Link>
      <br />“{clause.quote}”
    </p>
  );
}

/** Why? The exact clause and every record behind the card, each a link. */
function Why({ card }: { card: Card }) {
  return (
    <div className="why-panel" role="group" aria-label="Why Threadline suggests this">
      {card.cause && <p><strong>Who caused it:</strong> {card.cause}</p>}
      {card.entitlement && <Clause name="What may entitle you" clause={card.entitlement} />}
      {card.clause && <Clause name={card.entitlement ? "The time for giving notice" : "Your contract"} clause={card.clause} />}
      {card.sources.map((source) => <CardSource key={source.item_id} source={source} />)}
      {card.due_date && <p>Due {formatDate(card.due_date)}, counted from an accepted contract date. <Link to="/settings?tab=contract-dates">Open Contract dates</Link></p>}
    </div>
  );
}

// Cards whose main button starts a document.
const STARTS: Record<string, string> = { notice_needed: "notice", late_answer_notice: "notice", rfi_needed: "rfi" };

const editLabel = (card: Card) => (card.edits.every((edit) => edit.kind === "date") ? "Change date" : "Change how it ended");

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
    <div className="stack" role="group" aria-label="Why isn't it needed?">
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

/** A payment card's form: what you'd fill in by hand, already filled in from the email beside it. */
function PaymentForm({ card }: { card: Card }) {
  const act = useAct(card);
  const save = (form: Checked) => act.mutate({ action: "accept", body: { form: { ...form, amount: form.amount || null } } });
  const props = { start: card.form ?? null, pending: act.isPending, error: act.error, onSave: save };
  if (card.type === "ipc_received") return <IpcForm {...props} asked={card.payment?.asked ?? null} />;
  return card.type === "statement_sent" ? <StatementSentForm {...props} /> : <MoneyInForm {...props} />;
}

/** The same for a variation: your price, or what the Engineer said about it. */
function VariationForm({ card }: { card: Card }) {
  const act = useAct(card);
  const start = { ...card.form!, unclear: card.form!.amount === null && (card.form!.days ?? null) === null };
  const props = { start, pending: act.isPending, error: act.error, onSave: (form: PriceSent) => act.mutate({ action: "accept", body: { form } }) };
  if (card.type === "variation_priced") return <PriceForm {...props} />;
  return <AnswerForm {...props} asked={card.form!.asked ?? {}} priced={Boolean(card.form!.asked?.on)} />;
}

// Asked as a question, so the way out is "No".
const YES_OR_NO = ["claim_rejected", "in_writing", "in_dispute", "type_change", "amendment"];
const FOR_VARIATIONS = ["variation_priced", "variation_answered"];

/** One suggestion: what, why in a line, the main action, then Why?, changes and Not needed. On its own page (here), it doesn't name it. */
export function SuggestionCard({ card, here = false }: { card: Card; here?: boolean }) {
  const project = useProject();
  const act = useAct(card);
  const navigate = useNavigate();
  const [mode, setMode] = useState<"" | "edit" | "dismiss" | "remind" | "form">("");
  const [why, setWhy] = useState(false);
  const [open, setOpen] = useState(false);
  const [ticked, setTicked] = useState(card.changes.map((change) => change.field));
  // Awaited rather than passed as onSuccess: an accepted card leaves the page, and its onSuccess would go with it.
  const accept = async () => {
    try {
      const result = await act.mutateAsync({ action: "accept", body: card.changes.length ? { ticked } : {} });
      const kind = STARTS[card.type];
      if (kind && result.event_id) {
        // "Start the notice" means just that: the draft opens and the AI starts writing.
        const draft = await sendJson<Draft>(projectPath(project.id, `events/${result.event_id}/drafts/`), "POST", { kind });
        navigate(`/drafts/${draft.id}`);
      }
      // A reply is written from the email itself.
      else if (result.link) navigate(result.link);
      // A payment follow-up answers the email being chased; other payment steps open the payment.
      else if (result.item_id) navigate(`/?item=${result.item_id}`);
      else if (result.payment_id) navigate(`/payments?payment=${result.payment_id}`);
    } catch {
      // Shown through act.isError.
    }
  };
  const term = termForCard(card);
  const more = [
    ...option(card.edits.length > 0, editLabel(card), "Corrects what was read from the email before you accept it.", () => setMode("edit")),
    ...option(card.can_remind, "Remind me later", "Hides this until the day you choose.", () => setMode("remind")),
  ];
  const edited = card.edits.filter((edit) => edit.value !== null && edit.value !== edit.ai_value);
  return (
    <article className="next-item" aria-label={card.title} id={`suggestion-${card.id}`}>
      {(card.sources.length > 0 || card.clause || card.due_date) && <WhyCorner open={why} toggle={() => setWhy(!why)} />}
      <div className="next-title"><h3>{card.due_date ? `${card.title}, ${dueWords(card.due_date)}` : card.title}</h3>{term && <Term name={term} />}</div>
      {!here && card.event && <p><Link to={homeLink(card.event)}>{card.event.title}</Link></p>}
      {!here && card.payment && <p><Link to={`/payments?payment=${card.payment.id}`}>{card.payment.month} payment</Link></p>}
      <p>{card.reason}</p>
      {card.sources[0] && <CardSource source={card.form?.quote ? { ...card.sources[0], quote: card.form.quote } : card.sources[0]} />}
      {card.checks?.map((check) => <p key={check} className="small check-note"><strong>Check first:</strong> {check}</p>)}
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
      {(mode === "" || mode === "form") && (
        <div className="next-actions">
          {card.form ? (
            <button type="button" className="btn btn-primary" aria-expanded={mode === "form"} onClick={() => setMode(mode === "form" ? "" : "form")}>{card.action}</button>
          ) : (
            <button type="button" className="btn btn-primary" disabled={act.isPending || (card.changes.length > 0 && !ticked.length)} onClick={() => void accept()}>{card.action}</button>
          )}
          <button type="button" className="btn" onClick={() => setMode("dismiss")}>{card.document || card.form || YES_OR_NO.includes(card.type) ? "No" : "Not needed"}</button>
          {more.length > 0 && <button type="button" className="btn btn-quiet next-more" aria-expanded={open} onClick={() => setOpen(!open)}>More</button>}
        </div>
      )}
      {(mode === "" || mode === "form") && open && more.length > 0 && <MoreList options={more} onPick={() => setOpen(false)} />}
      {mode === "form" && (FOR_VARIATIONS.includes(card.type) ? <VariationForm card={card} /> : <PaymentForm card={card} />)}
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
