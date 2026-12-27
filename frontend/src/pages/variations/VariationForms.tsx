import { useState } from "react";
import { Failed } from "../../app/Status";
import { toIso } from "../../data/dates";
import type { ChangeFigures } from "../../api/types";

interface FormProps<T> { pending?: boolean; error?: unknown; save?: string; onSave: (checked: T) => void }
/** What a form starts with. unclear: read from an email that doesn't give an amount. */
type Start = Partial<Record<keyof ChangeFigures, string | number | null>> & { unclear?: boolean };

export interface PriceSent { on: string; amount: string; days: string }
export type Answer = "agreed" | "less" | "not_variation" | "cancelled" | "discussing" | "other";
export interface AnswerGiven extends PriceSent { answer: Answer; note?: string }
export interface VariationWords { title: string; reference: string; description: string; instructed_on: string | null; in_writing: boolean }

const today = () => toIso(new Date());
const tidy = (value: string | number | null | undefined) => (value === null || value === undefined || value === "" ? "" : String(Number(value)));

function Figures({ amount, days, onAmount, onDays }: { amount: string; days: string; onAmount: (value: string) => void; onDays: (value: string) => void }) {
  return (
    <>
      <label className="field">Amount (optional)<input type="number" min="0" step="0.01" value={amount} onChange={(event) => onAmount(event.target.value)} /></label>
      <label className="field">Extra days (optional)<input type="number" min="0" step="1" value={days} onChange={(event) => onDays(event.target.value)} /></label>
    </>
  );
}

const Unclear = () => <p className="small">The email doesn't clearly say how much, so enter it yourself.</p>;

/** The price and time you sent. Either can be left out: a change can cost money, time or both. */
export function PriceForm({ start, pending, error, save = "Save", onSave }: FormProps<PriceSent> & { start?: Start | undefined }) {
  const [on, setOn] = useState(String(start?.on ?? today()));
  const [amount, setAmount] = useState(tidy(start?.amount));
  const [days, setDays] = useState(tidy(start?.days));
  return (
    <form className="stack" aria-label="Record your price and time" onSubmit={(event) => { event.preventDefault(); onSave({ on, amount, days }); }}>
      {start?.unclear && <Unclear />}
      <div className="next-form">
        <label className="field">Date sent<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
        <Figures amount={amount} days={days} onAmount={setAmount} onDays={setDays} />
        <button type="submit" className="btn btn-primary" disabled={!on || pending}>{save}</button>
      </div>
      <p className="small quiet">Enter 0 extra days if you aren't asking for more time.</p>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}

/** Everything the Engineer can say about a change, and what follows from it. */
export const ANSWERS: { id: Answer; label: string; next: string }[] = [
  { id: "agreed", label: "Agreed, with price and time", next: "The money goes into your next payment, and any notice is settled." },
  { id: "less", label: "Agreed for less, or none of it", next: "You choose: claim the rest, send a new price, or accept." },
  { id: "not_variation", label: "Not a variation, but do it anyway", next: "You choose: claim it, keep talking, or accept." },
  { id: "cancelled", label: "Not going ahead", next: "You're asked if it already cost you time or money." },
  { id: "discussing", label: "Still discussing price or time", next: "It stays open, and your notice and claim dates keep running." },
  { id: "other", label: "Something else", next: "It's kept as a note. The event stays open and no dates change." },
];

/** What the Engineer said. Agreeing starts from what you asked for; anything less is typed in. Nothing is chosen for you unless an email says it. */
export function AnswerForm({ start, asked, only, pending, error, save = "Save", onSave }: FormProps<AnswerGiven> & {
  start?: (Start & { answer?: string | undefined }) | undefined; asked: Start;
  // Correcting an answer offers only the ones that settle something.
  only?: Answer[];
}) {
  const offered = ANSWERS.filter((option) => !only || only.includes(option.id));
  const [answer, setAnswer] = useState<Answer | "">(offered.find((option) => option.id === start?.answer)?.id ?? "");
  const [on, setOn] = useState(String(start?.on ?? today()));
  const [note, setNote] = useState("");
  const [amount, setAmount] = useState(tidy(start?.amount ?? (answer === "agreed" ? asked.amount : null)));
  const [days, setDays] = useState(tidy(start?.days ?? (answer === "agreed" ? asked.days : null)));
  const change = (next: Answer) => {
    setAnswer(next);
    // Only figures nobody typed or read are swapped.
    if (next === "agreed" && !amount && !days) { setAmount(tidy(asked.amount)); setDays(tidy(asked.days)); }
    if (next === "less" && amount === tidy(asked.amount) && days === tidy(asked.days)) { setAmount(""); setDays(""); }
  };
  const figures = answer === "agreed" || answer === "less";
  const ready = answer && on && (answer !== "other" || note.trim());
  return (
    <form className="stack" aria-label="Record the Engineer's answer"
      onSubmit={(event) => { event.preventDefault(); if (answer) onSave({ answer, on, amount: figures ? amount : "", days: figures ? days : "", ...(answer === "other" ? { note: note.trim() } : {}) }); }}>
      {start && start.answer === "" && <p className="small">The email doesn't clearly match one of these, so pick the closest or write it down.</p>}
      <fieldset className="event-picker">
        <legend>What did they say?</legend>
        <div className="cause-options">
          {offered.map((option) => (
            <label key={option.id}><input type="radio" name="answer" checked={answer === option.id} onChange={() => change(option.id)} /><span><strong>{option.label}</strong><span className="quiet small">{option.next}</span></span></label>
          ))}
        </div>
      </fieldset>
      {start?.unclear && answer === "less" && <Unclear />}
      {answer === "other" && <label className="field">What did they say?<textarea rows={3} value={note} onChange={(event) => setNote(event.target.value)} /></label>}
      {figures && <p>{answer === "agreed" ? "What they agreed:" : "What they agreed, if anything:"}</p>}
      <div className="next-form">
        <label className="field">Date they answered<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
        {figures && <Figures amount={amount} days={days} onAmount={setAmount} onDays={setDays} />}
        <button type="submit" className="btn btn-primary" disabled={!ready || pending}>{save}</button>
      </div>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}

/** What the change is and when you were told to make it. Used to correct it. */
export function DetailsForm({ start, pending, error, onSave }: FormProps<VariationWords> & { start?: Partial<VariationWords> | undefined }) {
  const [title, setTitle] = useState(start?.title ?? "");
  const [reference, setReference] = useState(start?.reference ?? "");
  const [description, setDescription] = useState(start?.description ?? "");
  const [instructedOn, setInstructedOn] = useState(start?.instructed_on ?? "");
  const [verbal, setVerbal] = useState(start?.in_writing === false);
  return (
    <form
      className="stack" aria-label="Change the details"
      onSubmit={(event) => { event.preventDefault(); onSave({ title: title.trim(), reference: reference.trim(), description: description.trim(), instructed_on: instructedOn || null, in_writing: !verbal }); }}
    >
      <div className="next-form">
        <label className="field">What's changing<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
        <label className="field">Its number (optional)<input value={reference} placeholder="Such as EI-044" onChange={(event) => setReference(event.target.value)} /></label>
        <label className="field">When you were told<input type="date" value={instructedOn} onChange={(event) => setInstructedOn(event.target.value)} /></label>
      </div>
      <label className="field">More about it (optional)<textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
      <label className="row"><input type="checkbox" checked={verbal} onChange={(event) => setVerbal(event.target.checked)} /> I was only told out loud, with nothing in writing</label>
      <div><button type="submit" className="btn btn-primary" disabled={!title.trim() || pending}>Save</button></div>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}
