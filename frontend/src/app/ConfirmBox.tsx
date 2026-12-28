import { useEffect, useRef, useState } from "react";
import { onConfirm, type Question } from "../lib/confirm";

interface Asking { questions: Question[]; answer: (reason: string | null) => void }

/** Asks about anything odd the server noticed before saving. Going back is the default, and carrying on is always allowed. */
export function ConfirmBox() {
  const [asking, setAsking] = useState<Asking | null>(null);
  const [reason, setReason] = useState("");
  const back = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    onConfirm((questions) => new Promise((answer) => { setReason(""); setAsking({ questions, answer }); }));
    return () => onConfirm(null);
  }, []);
  useEffect(() => back.current?.focus(), [asking]);
  if (!asking) return null;
  const close = (answer: string | null) => { asking.answer(answer); setAsking(null); };
  const needsReason = asking.questions.some((question) => question.reason);
  return (
    <div className="modal-backdrop">
      <div className="modal" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" onKeyDown={(event) => event.key === "Escape" && close(null)}>
        <h2 id="confirm-title">Check this first</h2>
        <ul className="stack warning-list">{asking.questions.map((question) => <li key={question.key}>{question.text}</li>)}</ul>
        {needsReason && <label className="field">Your reason<input value={reason} maxLength={300} onChange={(event) => setReason(event.target.value)} /></label>}
        <p className="small quiet">Nothing has been saved yet. If you carry on, it's kept in the history.</p>
        <div className="row">
          <button ref={back} type="button" className="btn btn-primary" onClick={() => close(null)}>Go back</button>
          <button type="button" className="btn" disabled={needsReason && !reason.trim()} onClick={() => close(reason.trim())}>Carry on</button>
        </div>
      </div>
    </div>
  );
}
