import { useState } from "react";
import { Failed } from "../../app/Status";
import { toIso } from "../../data/dates";
import type { ChangeFigures, VariationRow } from "../../api/types";

interface FormProps<T> { pending?: boolean; error?: unknown; save?: string; onSave: (checked: T) => void }
/** What a form starts with. unclear: read from an email that doesn't give an amount. */
type Start = Partial<Record<keyof ChangeFigures, string | number | null>> & { unclear?: boolean };

export interface PriceSent { on: string; amount: string; days: string }
export interface AnswerGiven extends PriceSent { answer: "agreed" | "less" }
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

/** What the Engineer said. Agreeing starts from what you asked for; anything less is typed in. */
export function AnswerForm({ start, asked, pending, error, save = "Save", onSave }: FormProps<AnswerGiven> & {
  start?: (Start & { answer?: string | undefined }) | undefined; asked: Start;
}) {
  const [answer, setAnswer] = useState<AnswerGiven["answer"]>(start?.answer === "less" ? "less" : "agreed");
  const [on, setOn] = useState(String(start?.on ?? today()));
  const [amount, setAmount] = useState(tidy(start?.amount ?? (answer === "agreed" ? asked.amount : null)));
  const [days, setDays] = useState(tidy(start?.days ?? (answer === "agreed" ? asked.days : null)));
  const change = (next: AnswerGiven["answer"]) => {
    setAnswer(next);
    // Only figures nobody typed or read are swapped.
    if (next === "agreed" && !amount && !days) { setAmount(tidy(asked.amount)); setDays(tidy(asked.days)); }
    if (next === "less" && amount === tidy(asked.amount) && days === tidy(asked.days)) { setAmount(""); setDays(""); }
  };
  return (
    <form className="stack" aria-label="Record the Engineer's answer" onSubmit={(event) => { event.preventDefault(); onSave({ answer, on, amount, days }); }}>
      {start?.unclear && answer === "less" && <Unclear />}
      <div className="next-form">
        <label className="field">
          What did they say?
          <select value={answer} onChange={(event) => change(event.target.value as AnswerGiven["answer"])}>
            <option value="agreed">They agreed it</option>
            <option value="less">They agreed less, or none of it</option>
          </select>
        </label>
        <label className="field">Date they answered<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
      </div>
      <p>{answer === "agreed" ? "What they agreed:" : "What they agreed, if anything:"}</p>
      <div className="next-form">
        <Figures amount={amount} days={days} onAmount={setAmount} onDays={setDays} />
        <button type="submit" className="btn btn-primary" disabled={!on || pending}>{save}</button>
      </div>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}

/** What the change is and when you were told to make it. Used to add one and to correct it. */
export function DetailsForm({ start, adding = false, pending, error, onSave }: FormProps<VariationWords> & { start?: Partial<VariationRow> | undefined; adding?: boolean }) {
  const [title, setTitle] = useState(start?.title ?? "");
  const [reference, setReference] = useState(start?.reference ?? "");
  const [description, setDescription] = useState(start?.description ?? "");
  const [instructedOn, setInstructedOn] = useState(start?.instructed_on ?? "");
  const [verbal, setVerbal] = useState(start?.in_writing === false);
  return (
    <form
      className="stack" aria-label={adding ? "Add a variation" : "Change the details"}
      onSubmit={(event) => { event.preventDefault(); onSave({ title: title.trim(), reference: reference.trim(), description: description.trim(), instructed_on: instructedOn || null, in_writing: !verbal }); }}
    >
      <div className="next-form">
        <label className="field">What's changing<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
        <label className="field">Its number (optional)<input value={reference} placeholder="Such as EI-044" onChange={(event) => setReference(event.target.value)} /></label>
        <label className="field">When you were told<input type="date" value={instructedOn} onChange={(event) => setInstructedOn(event.target.value)} /></label>
      </div>
      <label className="field">More about it (optional)<textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
      <label className="row"><input type="checkbox" checked={verbal} onChange={(event) => setVerbal(event.target.checked)} /> I was only told out loud, with nothing in writing</label>
      <div><button type="submit" className="btn btn-primary" disabled={!title.trim() || pending}>{adding ? "Add this variation" : "Save"}</button></div>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}
