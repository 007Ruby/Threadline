import { useState } from "react";
import { Failed } from "../../app/Status";
import { toIso } from "../../data/dates";
import { useMoney } from "./money";

/** What a form starts with, such as the figures read from an email. An amount of null wasn't clear in it. */
export interface Figures { on: string | null; amount: string | null; quote?: string; lines: { kind: string; amount: string; quote?: string }[] }
export interface Checked { on: string; amount: string; lines: { kind: string; amount: string }[] }
interface FormProps { start?: Figures | null; pending?: boolean; error?: unknown; onSave: (checked: Checked) => void }

// Why an amount was left out. Refused work is the only one that needs chasing.
export const LEFT_OUT: Record<string, string> = {
  refused: "Work the Engineer refused", retention: "Retention", advance_recovery: "Advance payment recovery",
  materials_recovery: "Materials on site recovery", other_deduction: "Other agreed deduction",
};

// "3920000.00" reads better as "3920000" in a number box.
const tidy = (amount: string | null | undefined) => (amount ? String(Number(amount)) : "");
const today = () => toIso(new Date());

function Unclear({ start, what }: { start: Figures | null | undefined; what: string }) {
  return start && start.amount === null ? <p className="small">The email doesn't clearly say {what}, so enter it yourself.</p> : null;
}

/** The IPC: the amount certified, then why the rest was left out. It says when the figures don't add up. */
export function IpcForm({ start, asked, save = "Save the IPC", pending, error, onSave }: FormProps & { asked: number | null; save?: string }) {
  const money = useMoney();
  const [on, setOn] = useState(start?.on ?? today());
  const [certified, setCertified] = useState(tidy(start?.amount));
  const [lines, setLines] = useState((start?.lines ?? []).map(({ kind, amount, quote }) => ({ kind, amount: tidy(amount), quote })));
  const set = (index: number, change: Partial<Checked["lines"][number]>) => setLines(lines.map((line, i) => (i === index ? { ...line, ...change } : line)));
  const add = (kind: string, amount = "") => setLines([...lines, { kind, amount, quote: undefined }]);
  const left = asked === null || !certified ? null : Math.round((asked - Number(certified) - lines.reduce((sum, line) => sum + Number(line.amount), 0)) * 100) / 100;
  return (
    <form className="stack" aria-label="Record the IPC" onSubmit={(event) => { event.preventDefault(); onSave({ on, amount: certified, lines: lines.filter((line) => Number(line.amount) > 0).map(({ kind, amount }) => ({ kind, amount })) }); }}>
      <Unclear start={start} what="how much was certified" />
      <div className="next-form">
        <label className="field">IPC dated<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
        <label className="field">Amount certified<input type="number" min="0" step="0.01" value={certified} onChange={(event) => setCertified(event.target.value)} /></label>
      </div>
      {lines.map((line, index) => (
        <div key={index} className="next-form">
          <label className="field">
            Why it was left out
            <select value={line.kind} onChange={(event) => set(index, { kind: event.target.value })}>
              {Object.entries(LEFT_OUT).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <label className="field">{line.kind === "refused" ? "Amount refused" : "Amount deducted"}<input type="number" min="0" step="0.01" value={line.amount} onChange={(event) => set(index, { amount: event.target.value })} /></label>
          <button type="button" className="btn btn-quiet" onClick={() => setLines(lines.filter((_, i) => i !== index))}>Remove</button>
          {line.quote && line.quote !== start?.quote && <p className="small quiet line-quote">The email says: <q>{line.quote}</q></p>}
        </div>
      ))}
      <p className="small" role="status">
        {left !== null && left > 0 && <><strong>{money(left)}</strong> of the {money(asked!)} you asked for isn't explained yet. Was it refused, or a normal deduction?</>}
        {left === 0 && `This adds up to the ${money(asked!)} you asked for.`}
        {left !== null && left < 0 && `This is ${money(-left)} more than you asked for. Check the figures.`}
      </p>
      <div className="next-actions">
        <button type="submit" className="btn btn-primary" disabled={!certified || !on || pending}>{save}</button>
        <button type="button" className="btn btn-quiet" onClick={() => add("retention", left && left > 0 ? String(left) : "")}>Add a deduction</button>
        <button type="button" className="btn btn-quiet" onClick={() => add("refused", left && left > 0 ? String(left) : "")}>Add refused work</button>
      </div>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}

function AmountForm({ name, label, dateLabel, optional = false, what, start, pending, error, onSave }: FormProps & { name: string; label: string; dateLabel: string; optional?: boolean; what: string }) {
  const [on, setOn] = useState(start?.on ?? today());
  const [amount, setAmount] = useState(tidy(start?.amount));
  return (
    <form className="stack" aria-label={name} onSubmit={(event) => { event.preventDefault(); onSave({ on, amount, lines: [] }); }}>
      <Unclear start={start} what={what} />
      <div className="next-form">
        <label className="field">{dateLabel}<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
        <label className="field">{label}<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
        <button type="submit" className="btn btn-primary" disabled={!on || (!optional && !amount) || pending}>Save</button>
      </div>
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}

/** Money in, on the day it arrived. A part payment keeps the payment open. */
export const MoneyInForm = (props: FormProps) => <AmountForm {...props} name="Record money received" label="Amount received" dateLabel="Date received" what="how much was paid" />;

export const StatementSentForm = (props: FormProps) => <AmountForm {...props} name="Record the statement" label="Amount asked for (optional)" dateLabel="Date sent" what="how much you asked for" optional />;

/** The tax invoice: its total includes VAT, so it's what the Employer has to pay. Starts from the certified amount. */
export function InvoiceForm({ start, suggested, certified, pending, error, onSave }: {
  start?: { on: string | null; number: string; amount: number | null }; suggested: number | null; certified: number | null;
  pending?: boolean; error?: unknown; onSave: (checked: { on: string; number: string; amount: string }) => void;
}) {
  const money = useMoney();
  const [on, setOn] = useState(start?.on ?? today());
  const [number, setNumber] = useState(start?.number ?? "");
  const [amount, setAmount] = useState(tidy(String(start?.amount ?? suggested ?? "")));
  const vat = certified !== null && amount ? Math.round((Number(amount) - certified) * 100) / 100 : 0;
  return (
    <form className="stack" aria-label="Record the tax invoice" onSubmit={(event) => { event.preventDefault(); onSave({ on, number: number.trim(), amount }); }}>
      <div className="next-form">
        <label className="field">Date sent<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
        <label className="field">Invoice number (optional)<input value={number} onChange={(event) => setNumber(event.target.value)} /></label>
        <label className="field">Total with VAT<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
        <button type="submit" className="btn btn-primary" disabled={!on || pending}>Save</button>
      </div>
      {vat > 0 && <p className="small">That's {money(certified!)} certified plus {money(vat)} VAT. Change it if your invoice says something else.</p>}
      {Boolean(error) && <Failed error={error} />}
    </form>
  );
}
