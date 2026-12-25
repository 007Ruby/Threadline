import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { NextStep, PaymentDetail, PaymentStep } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { dayLabel, daysUntil, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { nextTitle, Step } from "../event/EventNext";
import { DateForm, NextBox, NextItem, WhyDue } from "../next/NextBox";

// Deductions an IPC normally makes. Refused work is kept apart from these.
const DEDUCTIONS: Record<string, string> = {
  retention: "Retention", advance_recovery: "Advance payment recovery", materials_recovery: "Materials on site recovery",
  other_deduction: "Other agreed deduction",
};

export function usePaymentAction(paymentId: string) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson<PaymentDetail>(projectPath(project.id, `payments/${paymentId}/${action}/`), "POST", body ?? {}),
  );
}

function IpcForm({ paymentId, onDone }: { paymentId: string; onDone: () => void }) {
  const act = usePaymentAction(paymentId);
  const [certifiedOn, setCertifiedOn] = useState(toIso(new Date()));
  const [certified, setCertified] = useState("");
  const [lines, setLines] = useState<{ kind: string; amount: string }[]>([]);
  const set = (index: number, change: Partial<{ kind: string; amount: string }>) => setLines(lines.map((line, i) => (i === index ? { ...line, ...change } : line)));
  return (
    <form className="stack" aria-label="Record the IPC" onSubmit={(event) => { event.preventDefault(); act.mutate({ action: "ipc", body: { certified_on: certifiedOn, certified_amount: certified, lines } }, { onSuccess: onDone }); }}>
      <div className="next-form">
        <label className="field">IPC dated<input type="date" value={certifiedOn} onChange={(event) => setCertifiedOn(event.target.value)} /></label>
        <label className="field">Amount certified<input type="number" min="0" step="0.01" value={certified} onChange={(event) => setCertified(event.target.value)} /></label>
      </div>
      {lines.map((line, index) => (
        <div key={index} className="next-form">
          {line.kind !== "refused" && (
            <label className="field">
              Deduction
              <select value={line.kind} onChange={(event) => set(index, { kind: event.target.value })}>
                {Object.entries(DEDUCTIONS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
          )}
          <label className="field">{line.kind === "refused" ? "Amount refused" : "Amount deducted"}<input type="number" min="0" step="0.01" value={line.amount} onChange={(event) => set(index, { amount: event.target.value })} /></label>
          <button type="button" className="btn btn-quiet" onClick={() => setLines(lines.filter((_, i) => i !== index))}>Remove</button>
        </div>
      ))}
      <div className="next-actions">
        <button type="submit" className="btn" disabled={!certified}>Save the IPC</button>
        <button type="button" className="btn btn-quiet" onClick={() => setLines([...lines, { kind: "retention", amount: "" }])}>Add a deduction</button>
        <button type="button" className="btn btn-quiet" onClick={() => setLines([...lines, { kind: "refused", amount: "" }])}>Add refused work</button>
      </div>
      {act.isError && <Failed error={act.error} />}
    </form>
  );
}

/** Money in, on the day it arrived. A part payment keeps the payment open. */
export function ReceivedForm({ paymentId, onDone }: { paymentId: string; onDone: () => void }) {
  const act = usePaymentAction(paymentId);
  const [amount, setAmount] = useState("");
  return (
    <DateForm label="Date received" initial={toIso(new Date())} save="Save" pending={act.isPending || !amount} error={act.error}
      onSave={(day) => act.mutate({ action: "received", body: { received_on: day, amount } }, { onSuccess: onDone })}>
      <label className="field">Amount received<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
    </DateForm>
  );
}

function StatementForm({ paymentId, onDone }: { paymentId: string; onDone: () => void }) {
  const act = usePaymentAction(paymentId);
  const [amount, setAmount] = useState("");
  return (
    <DateForm label="Date sent" initial={toIso(new Date())} save="Save" pending={act.isPending} error={act.error}
      onSave={(day) => act.mutate({ action: "statement", body: { sent_on: day, amount: amount || null } }, { onSuccess: onDone })}>
      <label className="field">Amount asked for (optional)<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
    </DateForm>
  );
}

const MAIN: Partial<Record<PaymentStep["kind"], string>> = { statement: "I've sent it", invoice: "I've sent it", ipc: "Record the IPC", money: "Record money received" };

function MoneyStep({ step, payment }: { step: PaymentStep; payment: PaymentDetail }) {
  const project = useProject();
  const toast = useToast();
  const navigate = useNavigate();
  const act = usePaymentAction(payment.id);
  const issue = useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson(projectPath(project.id, `issues/${step.issue_id}/${action}/`), "POST", body ?? {}),
  );
  const [panel, setPanel] = useState<"" | "main" | "why" | "received">("");
  const toggle = (next: typeof panel) => setPanel(panel === next ? "" : next);
  const close = () => setPanel("");
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const followUp = late && step.follow_up_item_id && <Link className="btn btn-primary" to={`/?item=${step.follow_up_item_id}`}>Write a follow-up</Link>;
  // Awaited rather than passed as onSuccess: a decided step leaves the page, and its onSuccess would go with it.
  const refused = (decision: string, message?: string) =>
    act.mutateAsync({ action: "refused", body: { line_id: step.line_id, decision } }).then((result) => {
      if (decision === "event") navigate(`/events/${result.event_id}`);
      else toast({ message: message!, onAction: () => act.mutate({ action: "refused", body: { line_id: step.line_id, decision: "open" } }) });
    }, () => undefined);
  const noInvoice = () =>
    act.mutateAsync({ action: "invoice-needed", body: { needed: false } }).then(
      () => toast({ message: "No tax invoice needed.", onAction: () => act.mutate({ action: "invoice-needed", body: { needed: true } }) }), () => undefined,
    );
  const main = MAIN[step.kind];
  // Many contracts count from the Engineer receiving the statement, which can be later than the day it was sent.
  const countsFromReceipt = step.due_date && payment.why?.counted_from === "statement_received" && payment.dates.statement;
  return (
    <NextItem
      title={nextTitle(step)}
      text={step.text}
      late={late}
      actions={
        <>
          {followUp}
          {main && <button type="button" className={followUp ? "btn" : "btn btn-primary"} aria-expanded={panel === "main"} onClick={() => toggle("main")}>{main}</button>}
          {step.kind === "paid" && <button type="button" className="btn btn-primary" onClick={() => act.mutate({ action: "close" })}>Yes, it's paid</button>}
          {step.kind === "refused" && (
            <>
              <button type="button" className="btn" onClick={() => refused("ask_later", "It'll be in next month's reminder.")}>Ask again next month</button>
              <button type="button" className="btn" onClick={() => refused("event")}>Dispute it as an event</button>
              <button type="button" className="btn btn-quiet" onClick={() => refused("accepted", "Accepted.")}>Accept it</button>
            </>
          )}
          {step.kind === "fixed" && <button type="button" className="btn" onClick={() => issue.mutate({ action: "fixed" })}>{step.ended ? "Yes, it's been put right" : "It's been put right"}</button>}
          {step.kind === "fixed" && step.ended && !step.not_fixed && <button type="button" className="btn" onClick={() => issue.mutate({ action: "not-fixed" })}>No</button>}
          {step.why && <button type="button" className="btn btn-quiet" aria-expanded={panel === "why"} onClick={() => toggle("why")}>Why?</button>}
          {countsFromReceipt && <button type="button" className="btn btn-quiet" aria-expanded={panel === "received"} onClick={() => toggle("received")}>Change date</button>}
          {step.kind === "invoice" && <button type="button" className="btn btn-quiet" onClick={noInvoice}>Not needed</button>}
        </>
      }
    >
      {panel === "why" && step.why && <WhyDue why={{ ...step.why, record: step.why.record && { ...step.why.record, link: `/payments?payment=${payment.id}&item=${step.why.record.item_id}` } }} />}
      {panel === "received" && (
        <DateForm label="The Engineer received the statement on" initial={payment.dates.statement_received ?? payment.dates.statement!} save="Save" pending={act.isPending}
          onSave={(day) => act.mutate({ action: "statement-received", body: { received_on: day } }, { onSuccess: close })} />
      )}
      {panel === "main" && step.kind === "statement" && <StatementForm paymentId={payment.id} onDone={close} />}
      {panel === "main" && step.kind === "ipc" && <IpcForm paymentId={payment.id} onDone={close} />}
      {panel === "main" && step.kind === "money" && <ReceivedForm paymentId={payment.id} onDone={close} />}
      {panel === "main" && step.kind === "invoice" && (
        <DateForm label="Date sent" initial={toIso(new Date())} save="Save" pending={act.isPending} onSave={(day) => act.mutate({ action: "invoice", body: { sent_on: day } }, { onSuccess: close })} />
      )}
      {(act.isError || issue.isError) && <Failed error={act.error ?? issue.error} />}
    </NextItem>
  );
}

const SHARED = ["card", "write", "contract_date", "due"];

/** What this payment needs now, most urgent first. */
export function PaymentNext({ payment }: { payment: PaymentDetail }) {
  const empty = payment.closed_on ? `Paid in full. Closed on ${dayLabel(payment.closed_on)}.` : "Nothing needed right now. If a new email changes that, you'll see it here.";
  return (
    <NextBox empty={empty}>
      {payment.next.map((step) =>
        SHARED.includes(step.kind)
          ? <Step key={step.id} step={step as unknown as NextStep} home={`payments/${payment.id}`} />
          : <MoneyStep key={step.id} step={step} payment={payment} />,
      )}
    </NextBox>
  );
}
