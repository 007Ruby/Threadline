import { Fragment, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { PaymentDetail } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { dayLabel } from "../../data/dates";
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

/** Where every dirham went: asked for, less what was deducted or refused, then what's come in. Each figure can be changed. */
export function MoneyTable({ payment }: { payment: PaymentDetail }) {
  const money = useMoney();
  const [open, setOpen] = useState("");
  if (!payment.dates.statement && payment.certified === null) return null;
  const left = payment.certified === null ? 0 : (payment.owed ?? payment.certified) - payment.paid;
  const invoiced = payment.invoice?.amount ?? null;
  const close = () => setOpen("");
  const row = (key: string, label: ReactNode, value: string, form?: ReactNode, name?: string, total = false) => (
    <Fragment key={key}>
      <tr className={total ? "is-total" : undefined}>
        <th scope="row">{label}</th>
        <td>{value}</td>
        <td className="money-change">
          {form && <button type="button" className="linklike small" aria-label={`Change ${name}`} aria-expanded={open === key} onClick={() => setOpen(open === key ? "" : key)}>{open === key ? "Close" : "Change"}</button>}
        </td>
      </tr>
      {form && open === key && <tr className="money-form"><td colSpan={3}>{form}</td></tr>}
    </Fragment>
  );
  return (
    <section className="happened" aria-label="The money">
      <h2>The money</h2>
      <table className="money-table">
        <tbody>
          {row("asked", "Asked for", payment.asked === null ? "Not recorded" : money(payment.asked), payment.dates.statement && <StatementChange payment={payment} onDone={close} />, "what you asked for")}
          {payment.deductions.map((line) => row(line.id, <>{line.label}{(line.kind === "retention" || line.kind === "advance_recovery") && <Term name={line.kind} />}</>, `− ${money(line.amount)}`))}
          {payment.refused_lines.map((line) => row(line.id, (
            <>
              Refused by the Engineer<Term name="refused" />
              {line.decision !== "open" && line.decision !== "event" && <span className="quiet"> ({line.decision_label.toLowerCase()})</span>}
              {line.decision === "event" && payment.event_id && <span className="quiet">, disputed in <Link to={`/events/${payment.event_id}`}>{payment.event_title}</Link></span>}
            </>
          ), `− ${money(line.amount)}`))}
          {payment.certified !== null && row("certified", <>Certified<Term name="certified" /></>, money(payment.certified), <IpcChange payment={payment} onDone={close} />, "the IPC", true)}
          {payment.dates.invoice && payment.certified !== null && (
            <>
              {invoiced !== null && invoiced > payment.certified && row("vat", "VAT", money(invoiced - payment.certified))}
              {row("invoice", <>Tax invoice{payment.invoice?.number && ` ${payment.invoice.number}`}<Term name="tax_invoice" /></>, invoiced === null ? "Amount not recorded" : money(invoiced), <InvoiceChange payment={payment} onDone={close} />, "the tax invoice", true)}
            </>
          )}
          {(payment.receipts ?? []).map((receipt) => row(receipt.id, `Received ${dayLabel(receipt.on)}`, money(receipt.amount), <ReceiptChange payment={payment} receipt={receipt} onDone={close} />, `the money received ${dayLabel(receipt.on)}`))}
          {payment.certified !== null && !payment.receipts?.length && row("none", "Received so far", money(payment.paid))}
          {left > 0 && row("left", "Still to come", money(left))}
        </tbody>
      </table>
    </section>
  );
}
