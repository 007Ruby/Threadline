import { useState } from "react";
import { toIso } from "../../data/dates";

export interface Agreed { agreed_days: string | null; agreed_amount: string | null; on_date?: string }

/** What was agreed: time, money or both. Money agreed is then asked for in the next monthly statement. */
export function AgreedForm({ start, save, dated = false, pending, onSave, onReject }: {
  start?: { days: number | null; amount: number | null }; save: string; pending: boolean; onSave: (agreed: Agreed) => void;
  // dated also asks which day it was. onReject records a part agreed, with the rest turned down.
  dated?: boolean; onReject?: ((agreed: Agreed) => void) | undefined;
}) {
  const [days, setDays] = useState(start?.days ? String(start.days) : "");
  const [amount, setAmount] = useState(start?.amount ? String(Number(start.amount)) : "");
  const [on, setOn] = useState(toIso(new Date()));
  const agreed = { agreed_days: days || null, agreed_amount: amount || null, ...(dated ? { on_date: on } : {}) };
  return (
    <form className="next-form" aria-label="What they agreed" onSubmit={(event) => { event.preventDefault(); onSave(agreed); }}>
      {dated && <label className="field">Date<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>}
      <label className="field">Extra days<input type="number" min="0" step="1" value={days} onChange={(event) => setDays(event.target.value)} /></label>
      <label className="field">Amount<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
      <button type="submit" className="btn btn-primary" disabled={pending || !on}>{save}</button>
      {onReject && <button type="button" className="btn" disabled={pending || !on || (!days && !amount)} onClick={() => onReject(agreed)}>They rejected the rest</button>}
    </form>
  );
}
