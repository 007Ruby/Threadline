import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { projectPath, usePayment, usePayments, useProjectMutation } from "../../api/queries";
import type { Draft, PaymentDetail } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { formatDate, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { WarningNotices } from "./WarningNotices";

// Deductions an IPC normally makes. Refused work is kept apart from these.
const DEDUCTIONS: Record<string, string> = {
  retention: "Retention", advance_recovery: "Advance payment recovery", materials_recovery: "Materials on site recovery",
  other_deduction: "Other agreed deduction",
};

function useMoney() {
  const project = useProject();
  return (value: number | null | undefined) =>
    value === null || value === undefined ? "—" : `${project.currency ?? "AED"} ${Number(value).toLocaleString("en-GB", { maximumFractionDigits: 2 })}`;
}

function usePaymentAction(paymentId: string) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson<PaymentDetail>(projectPath(project.id, `payments/${paymentId}/${action}/`), "POST", body ?? {}),
  );
}

function StatementForm({ payment }: { payment: PaymentDetail }) {
  const act = usePaymentAction(payment.id);
  const [sentOn, setSentOn] = useState(toIso(new Date()));
  const [amount, setAmount] = useState("");
  return (
    <form className="row" onSubmit={(event) => { event.preventDefault(); act.mutate({ action: "statement", body: { sent_on: sentOn, amount: amount || null } }); }}>
      <label className="field">Statement sent on<input type="date" value={sentOn} onChange={(event) => setSentOn(event.target.value)} /></label>
      <label className="field">Amount asked (optional)<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
      <button type="submit" className="btn btn-primary">Mark the statement sent</button>
      {act.isError && <Failed error={act.error} />}
    </form>
  );
}

function IpcForm({ payment }: { payment: PaymentDetail }) {
  const act = usePaymentAction(payment.id);
  const [certifiedOn, setCertifiedOn] = useState(toIso(new Date()));
  const [certified, setCertified] = useState("");
  const [lines, setLines] = useState<{ kind: string; amount: string }[]>([]);
  const set = (index: number, change: Partial<{ kind: string; amount: string }>) => setLines(lines.map((line, i) => (i === index ? { ...line, ...change } : line)));
  return (
    <form className="stack" onSubmit={(event) => { event.preventDefault(); act.mutate({ action: "ipc", body: { certified_on: certifiedOn, certified_amount: certified, lines } }); }}>
      <div className="row">
        <label className="field">IPC dated<input type="date" value={certifiedOn} onChange={(event) => setCertifiedOn(event.target.value)} /></label>
        <label className="field">Amount certified for payment<input type="number" min="0" step="0.01" value={certified} onChange={(event) => setCertified(event.target.value)} /></label>
      </div>
      {lines.map((line, index) => (
        <div key={index} className="row">
          <label className="field">
            {line.kind === "refused" ? "Refused by the Engineer" : "Deduction"}
            {line.kind === "refused" ? null : (
              <select value={line.kind} onChange={(event) => set(index, { kind: event.target.value })}>
                {Object.entries(DEDUCTIONS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            )}
          </label>
          <label className="field">Amount<input type="number" min="0" step="0.01" value={line.amount} onChange={(event) => set(index, { amount: event.target.value })} /></label>
          <button type="button" className="btn btn-quiet" onClick={() => setLines(lines.filter((_, i) => i !== index))}>Remove</button>
        </div>
      ))}
      <div className="row">
        <button type="button" className="btn" onClick={() => setLines([...lines, { kind: "retention", amount: "" }])}>Add a deduction</button>
        <button type="button" className="btn" onClick={() => setLines([...lines, { kind: "refused", amount: "" }])}>Add refused work</button>
        <button type="submit" className="btn btn-primary" disabled={!certified}>Record the IPC</button>
      </div>
      {act.isError && <Failed error={act.error} />}
    </form>
  );
}

function DateAction({ payment, action, label, field }: { payment: PaymentDetail; action: string; label: string; field: string }) {
  const act = usePaymentAction(payment.id);
  const [day, setDay] = useState(toIso(new Date()));
  const [amount, setAmount] = useState("");
  const withAmount = action === "received";
  return (
    <form className="row" onSubmit={(event) => { event.preventDefault(); act.mutate({ action, body: { [field]: day, ...(withAmount ? { amount } : {}) } }); }}>
      <label className="field">Date<input type="date" value={day} onChange={(event) => setDay(event.target.value)} /></label>
      {withAmount && <label className="field">Amount received<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>}
      <button type="submit" className="btn btn-primary" disabled={withAmount && !amount}>{label}</button>
      {act.isError && <Failed error={act.error} />}
    </form>
  );
}

const NEXT: Record<PaymentDetail["stage"], string> = {
  statement_due: "Send the monthly statement.",
  waiting_ipc: "Waiting for the Engineer's IPC.",
  tax_invoice: "No tax invoice has been sent. Payment may wait for it.",
  waiting_payment: "Waiting for payment.",
  paid: "Paid.",
};

/** One payment: next step at the top, the progress line, then the trail. */
export function PaymentPanel({ paymentId }: { paymentId: string }) {
  const project = useProject();
  const navigate = useNavigate();
  const money = useMoney();
  const found = usePayment(project.id, paymentId);
  const act = usePaymentAction(paymentId);
  const start = useProjectMutation(project.id, () => sendJson<Draft>(projectPath(project.id, `payments/${paymentId}/drafts/`), "POST", { kind: "notice" }));
  if (found.isPending) return <Loading />;
  if (found.isError) return <Failed error={found.error} />;
  const payment = found.data;
  const due = payment.stage === "statement_due" ? payment.due.statement : payment.stage === "waiting_ipc" ? payment.due.ipc : payment.due.payment;
  const writeNotice = () => start.mutate(undefined, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) });
  return (
    <section className="payment-panel stack" aria-label={`${payment.month_label} payment`}>
      <h2>{payment.month_label}</h2>
      <p className="next-step"><strong>{NEXT[payment.stage]}</strong>{due && payment.stage !== "paid" && ` Due ${formatDate(due)}.`}</p>
      <ol className="progress-line" aria-label="Payment progress">
        {payment.steps.map((step) => <li key={step.key} className={step.current ? "is-current" : step.done ? "is-done" : ""} aria-current={step.current ? "step" : undefined}>{step.label}</li>)}
      </ol>
      {payment.stage === "statement_due" && <StatementForm payment={payment} />}
      {payment.stage === "waiting_ipc" && <IpcForm payment={payment} />}
      {payment.stage === "tax_invoice" && <DateAction payment={payment} action="invoice" label="Mark the tax invoice sent" field="sent_on" />}
      {(payment.stage === "waiting_payment" || payment.stage === "tax_invoice") && payment.certified !== null && (
        <>
          <p className="small">Certified {money(payment.certified)}, received {money(payment.paid)}.</p>
          <DateAction payment={payment} action="received" label="Record a payment received" field="received_on" />
          {payment.paid >= (payment.certified ?? Infinity) && <button type="button" className="btn btn-primary" onClick={() => act.mutate({ action: "close" })}>Confirm it's paid</button>}
        </>
      )}
      {payment.deductions.length > 0 && <p className="small">Deductions: {payment.deductions.map((d) => `${d.label} ${money(d.amount)}`).join(", ")}.</p>}
      {payment.refused_lines.map((line) => (
        <div key={line.id} className="row small">
          <span>Refused by the Engineer: {money(line.amount)} ({line.decision_label})</span>
          {line.decision === "open" && (
            <>
              <button type="button" className="btn" onClick={() => act.mutate({ action: "refused", body: { line_id: line.id, decision: "accepted" } })}>Accept it</button>
              <button type="button" className="btn" onClick={() => act.mutate({ action: "refused", body: { line_id: line.id, decision: "ask_later" } })}>Ask again later</button>
              <button type="button" className="btn" onClick={() => act.mutate({ action: "refused", body: { line_id: line.id, decision: "event" } })}>Open an event</button>
            </>
          )}
        </div>
      ))}
      <div className="row">
        {payment.follow_up_item_id ? <Link className="btn" to={`/?item=${payment.follow_up_item_id}`}>Write follow-up</Link> : (
          <button type="button" className="btn" disabled title="Mark the statement or invoice email as sent first">Write follow-up</button>
        )}
        <button type="button" className="btn" onClick={writeNotice}>Write notice</button>
      </div>
      <WarningNotices paymentId={payment.id} />
      {act.isError && <Failed error={act.error} />}
      <ol className="timeline">
        {payment.trail.map((row, index) => (
          <li key={index} className="timeline-item">
            <span className="timeline-date">{formatDate(row.date)}</span>{" "}
            <span className={`kind kind-${row.kind === "milestone" ? "milestone" : row.kind === "received" ? "received" : "sent"}`}>{row.detail}</span> {row.title}
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Payments: one row per month, with what's overdue and what the Engineer refused at the top. */
export function PaymentsPage() {
  const project = useProject();
  const money = useMoney();
  const list = usePayments(project.id);
  const [params, setParams] = useSearchParams();
  const openId = params.get("payment");
  if (list.isPending) return <Loading />;
  if (list.isError) return <Failed error={list.error} />;
  const data = list.data;
  return (
    <div className="payments">
      <div className="page-head"><h1>Payments</h1></div>
      <dl className="event-stats">
        <div><dt>Overdue now</dt><dd>{money(data.overdue_total)}</dd></div>
        <div><dt>Refused by the Engineer</dt><dd>{money(data.refused_total)}</dd></div>
      </dl>
      {!data.statement_date_confirmed && (
        <p className="notice">Payments appear each month once the monthly statement date is confirmed in <Link to="/settings?tab=contract-dates">Contract dates</Link>.</p>
      )}
      <table className="report-table">
        <thead><tr><th>Month</th><th>Asked</th><th>Certified</th><th>Paid</th><th>Status</th></tr></thead>
        <tbody>
          {data.payments.map((row) => (
            <tr key={row.id} aria-current={row.id === openId ? "true" : undefined}>
              <td><button type="button" className="linklike" onClick={() => setParams({ payment: row.id })}>{row.month_label}</button></td>
              <td>{money(row.asked)}</td><td>{money(row.certified)}</td><td>{money(row.paid)}</td>
              <td>{row.status}{row.no_tax_invoice && <span className="tag tag-attention"> No tax invoice</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {openId && <PaymentPanel paymentId={openId} />}
    </div>
  );
}
