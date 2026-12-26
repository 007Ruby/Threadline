import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { PaymentDetail, TimelineEntry } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { useMoney } from "./money";
import { InvoiceForm, IpcForm, MoneyInForm } from "./PaymentForms";
import { recorded, usePaymentAction } from "./PaymentNext";

/** What was asked for, and when the statement went out and arrived. */
function StatementChange({ payment, onDone }: { payment: PaymentDetail; onDone: () => void }) {
  const act = usePaymentAction(payment.id);
  const [amount, setAmount] = useState(payment.asked === null ? "" : String(Number(payment.asked)));
  const [sentOn, setSentOn] = useState(payment.dates.statement ?? "");
  const [receivedOn, setReceivedOn] = useState(payment.dates.statement_received ?? "");
  const save = () => act.mutate({ action: "statement-change", body: { amount: amount || null, sent_on: sentOn, received_on: receivedOn || null } }, { onSuccess: onDone });
  return (
    <form className="next-form" aria-label="Change the statement" onSubmit={(event) => { event.preventDefault(); save(); }}>
      <label className="field">Amount asked for<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
      <label className="field">Statement sent<input type="date" value={sentOn} onChange={(event) => setSentOn(event.target.value)} /></label>
      <label className="field">Received by the Engineer<input type="date" value={receivedOn} onChange={(event) => setReceivedOn(event.target.value)} /></label>
      <button type="submit" className="btn" disabled={!sentOn || act.isPending}>Save</button>
      {act.isError && <Failed error={act.error} />}
    </form>
  );
}

function IpcChange({ payment, onDone }: { payment: PaymentDetail; onDone: () => void }) {
  const act = usePaymentAction(payment.id);
  return (
    <div className="stack">
      <IpcForm start={recorded(payment)} asked={payment.asked} save="Save changes" pending={act.isPending} error={act.error}
        onSave={({ on, amount, lines }) => act.mutate({ action: "ipc", body: { certified_on: on, certified_amount: amount, lines } }, { onSuccess: onDone })} />
      <div><button type="button" className="linklike small" onClick={() => act.mutate({ action: "ipc-remove" }, { onSuccess: onDone })}>This IPC isn't for this month. Take it off.</button></div>
    </div>
  );
}

function InvoiceChange({ payment, onDone }: { payment: PaymentDetail; onDone: () => void }) {
  const act = usePaymentAction(payment.id);
  return (
    <InvoiceForm start={{ on: payment.dates.invoice, number: payment.invoice?.number ?? "", amount: payment.invoice?.amount ?? null }} suggested={payment.invoice?.suggested ?? null}
      certified={payment.certified} pending={act.isPending} error={act.error} onSave={({ on, ...invoice }) => act.mutate({ action: "invoice", body: { sent_on: on, ...invoice } }, { onSuccess: onDone })} />
  );
}

function ReceiptChange({ payment, receipt, onDone }: { payment: PaymentDetail; receipt: NonNullable<PaymentDetail["receipts"]>[number]; onDone: () => void }) {
  const project = useProject();
  const change = useProjectMutation(project.id, ({ method, body }: { method: "PATCH" | "DELETE"; body?: unknown }) =>
    sendJson(projectPath(project.id, `payments/${payment.id}/receipts/${receipt.id}/`), method, body),
  );
  return (
    <div className="stack">
      <MoneyInForm start={{ on: receipt.on, amount: String(receipt.amount), lines: [] }} pending={change.isPending} error={change.error}
        onSave={({ on, amount }) => change.mutate({ method: "PATCH", body: { received_on: on, amount } }, { onSuccess: onDone })} />
      <div><button type="button" className="linklike small" onClick={() => change.mutate({ method: "DELETE" }, { onSuccess: onDone })}>This money didn't arrive. Take it off.</button></div>
    </div>
  );
}

/** What the IPC certified and left out, with where any claim for it is. */
function CertifiedFigures({ payment }: { payment: PaymentDetail }) {
  const money = useMoney();
  return (
    <dl className="figures">
      <div><dt>Certified<Term name="certified" /></dt><dd>{money(payment.certified!)}</dd></div>
      {payment.deductions.map((line) => <div key={line.id}><dt>{line.label}{(line.kind === "retention" || line.kind === "advance_recovery") && <Term name={line.kind} />}</dt><dd>{money(line.amount)}</dd></div>)}
      {payment.refused_lines.map((line) => (
        <div key={line.id}>
          <dt>
            Refused by the Engineer<Term name="refused" />
            {line.decision !== "open" && line.decision !== "event" && <span className="quiet"> ({line.decision_label.toLowerCase()})</span>}
            {line.decision === "event" && payment.event_id && <span className="quiet">, claimed in <Link to={`/events/${payment.event_id}`}>{payment.event_title}</Link></span>}
          </dt>
          <dd>{money(line.amount)}</dd>
        </div>
      ))}
    </dl>
  );
}

function InvoiceFigures({ payment }: { payment: PaymentDetail }) {
  const money = useMoney();
  const total = payment.invoice?.amount ?? null;
  if (total === null) return <p className="quiet">Its total isn't recorded.</p>;
  const vat = payment.certified === null ? 0 : total - payment.certified;
  return <p>{payment.invoice?.number && `No. ${payment.invoice.number}, for `}{money(total)}{vat > 0 && `, including ${money(vat)} VAT`}.</p>;
}

/** One button that opens the form for whatever this row recorded. */
function Change({ name, figures, form }: { name: string; figures?: ReactNode; form: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="stack">
      {figures}
      <div><button type="button" className="btn" aria-expanded={open} aria-label={`Change ${name}`} onClick={() => setOpen(!open)}>{open ? "Close" : "Change"}</button></div>
      {open && form(() => setOpen(false))}
    </div>
  );
}

/**
 * A payment's figures live with what happened: the statement, the IPC, the tax invoice and each receipt. Opening one
 * shows its figures and lets anyone correct them. null leaves the row as it is on an event.
 */
export function correctionFor(payment: PaymentDetail, entry: TimelineEntry): ReactNode {
  if (entry.sent_as?.document_kind === "statement") {
    return <Change name="the statement" figures={<Asked payment={payment} />} form={(close) => <StatementChange payment={payment} onDone={close} />} />;
  }
  if (entry.sent_as?.document_kind === "invoice") {
    return <Change name="the tax invoice" figures={<InvoiceFigures payment={payment} />} form={(close) => <InvoiceChange payment={payment} onDone={close} />} />;
  }
  if (entry.milestone_kind === "certified" && payment.certified !== null) {
    return <Change name="the IPC" figures={<CertifiedFigures payment={payment} />} form={(close) => <IpcChange payment={payment} onDone={close} />} />;
  }
  const receipt = payment.receipts?.find((candidate) => candidate.id === entry.id);
  if (receipt) return <Change name="the money received" form={(close) => <ReceiptChange payment={payment} receipt={receipt} onDone={close} />} />;
  // Closing a payment is undone with Reopen payment, at the top of its page.
  return entry.milestone_kind === "paid" ? <></> : null;
}

function Asked({ payment }: { payment: PaymentDetail }) {
  const money = useMoney();
  return <p>{payment.asked === null ? "The amount you asked for isn't recorded." : `You asked for ${money(payment.asked)}.`}</p>;
}
