import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { projectPath, usePayments, useProjectMutation } from "../../api/queries";
import type { PaymentRow } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { daysUntil, dueWords, monthYear } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { termForRow } from "../glossary/terms";
import { NextBox, NextItem } from "../next/NextBox";
import { certificationCell, paymentCell, type Cell } from "./health";
import { figure, useMoney } from "./money";
import { PaymentHealth } from "./PaymentHealth";
import { PaymentPage } from "./PaymentPage";

/** "October payment 5 days late", or the plain words when nothing's due. */
export const shortTitle = (step: { short: string; due_date: string | null }) => (step.due_date ? `${step.short} ${dueWords(step.due_date)}` : step.short);

/** How early or late a step was, with its exact date underneath. */
function Health({ cell }: { cell: Cell }) {
  return (
    <td className="health-cell">
      <span className={cell.tone === "late" ? "due-text" : cell.tone === "quiet" ? "quiet" : undefined}>{cell.text}</span>
      {cell.note && <>{" "}<span className="small quiet">{cell.note}</span></>}
    </td>
  );
}

/** The current months appear by themselves; an earlier one can be added. */
function AddMonth() {
  const project = useProject();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState("");
  const add = useProjectMutation(project.id, () => sendJson<PaymentRow>(projectPath(project.id, "payments/"), "POST", { month: `${month}-01` }));
  return (
    <>
      <div className="section-head">
        <h2>Every payment</h2>
        <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Close" : "Add"}</button>
      </div>
      {open && (
        <form className="add-panel next-form" aria-label="Add a month" onSubmit={(event) => { event.preventDefault(); add.mutate(undefined, { onSuccess: (row) => navigate(`/payments?payment=${row.id}`) }); }}>
          <label className="field">Month the work was done<input type="month" value={month} onChange={(event) => setMonth(event.target.value)} /></label>
          <button type="submit" className="btn btn-primary" disabled={!/^\d{4}-\d{2}$/.test(month) || add.isPending}>Add this month</button>
          {add.isError && <Failed error={add.error} />}
        </form>
      )}
    </>
  );
}

function PaymentList() {
  const project = useProject();
  const money = useMoney();
  const list = usePayments(project.id);
  if (list.isPending) return <Loading />;
  if (list.isError) return <Failed error={list.error} />;
  const { payments, next, overdue_total: overdue, refused_total: refused, currency } = list.data;
  return (
    <div className="page record-page">
      <header className="record-header">
        <h1>Payments</h1>
        <p className="purpose">One for each month's work: what you asked for, what the Engineer certified<Term name="certified" /> and what the Employer paid.</p>
        <p className="lede">
          {overdue > 0 && <><strong>{money(overdue)}</strong> is overdue</>}
          {overdue > 0 && refused > 0 && ", and the Engineer has refused "}
          {overdue <= 0 && refused > 0 && "Nothing is overdue. The Engineer has refused "}
          {refused > 0 && <strong>{money(refused)}</strong>}
          {overdue <= 0 && refused <= 0 ? "Nothing is overdue, and nothing has been refused." : "."}
        </p>
      </header>
      <PaymentHealth payments={payments} health={list.data.health} />
      <NextBox empty="Nothing needed right now. Payments that need you will show here.">
        {next.map((step) => {
          const term = termForRow({ ...step, card_type: step.card?.type });
          return (
          <NextItem
            key={step.payment.id}
            title={shortTitle(step)}
            text={step.text}
            holder={step.holder}
            help={term && <Term name={term} />}
            late={Boolean(step.due_date && daysUntil(step.due_date) < 0)}
            actions={<Link className="btn" to={`/payments?payment=${step.payment.id}`}>Open {step.payment.month}</Link>}
          />
          );
        })}
      </NextBox>
      <section className="happened" aria-label="Every payment">
        <AddMonth />
        {payments.length === 0 && <p className="draft-note">Add your first month. After that, each new month appears by itself.</p>}
        {payments.length > 0 && (
          <div className="table-scroll">
            <table className="money-table payments-table">
              <thead><tr><th scope="col">Month</th><th scope="col">Asked for</th><th scope="col">Certified</th><th scope="col">Received</th><th scope="col">Certification health</th><th scope="col">Payment health</th></tr></thead>
              <tbody>
                {payments.map((row) => (
                  <tr key={row.id}>
                    <th scope="row"><Link to={`/payments?payment=${row.id}`}>{monthYear(row.month)}</Link>{row.number && <span className="small quiet"> IPC {row.number}</span>}</th>
                    <td className={row.asked === null ? "quiet" : undefined}>{figure(row.asked)}</td>
                    <td className={row.certified === null ? "quiet" : undefined}>{figure(row.certified)}</td>
                    <td className={row.certified === null ? "quiet" : undefined}>{row.certified === null && !row.paid ? "Not yet" : figure(row.paid)}</td>
                    <Health cell={certificationCell(row)} />
                    <Health cell={paymentCell(row)} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="small quiet">Amounts are in {currency}. Each new month appears by itself.</p>
      </section>
    </div>
  );
}

/** Payments: every month in one list, or one month on its own page. */
export function PaymentsPage() {
  const [params] = useSearchParams();
  const openId = params.get("payment");
  return openId ? <PaymentPage key={openId} paymentId={openId} /> : <PaymentList />;
}
