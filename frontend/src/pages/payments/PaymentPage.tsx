import { Link, useSearchParams } from "react-router-dom";
import { usePayment } from "../../api/queries";
import type { PaymentDetail } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { ThreadSteps, type ThreadStep } from "../../app/Thread";
import { dayLabel, monthName } from "../../data/dates";
import { useStartDraft } from "../event/EventNext";
import { Documents } from "../event/EventDrafts";
import { AddDueDateForm, AddMilestoneForm, AddNoteForm, MarkSentForm, PAYMENT_DOCUMENTS, PAYMENT_MILESTONES } from "../event/TrailActions";
import { AddPanel } from "../trail/AddPanel";
import { Trail } from "../trail/Trail";
import { useMoney } from "./money";
import { PaymentNext, ReceivedForm } from "./PaymentNext";
import { WarningNotices } from "./WarningNotices";

function steps({ dates, invoice_not_needed: noInvoice, due }: PaymentDetail): ThreadStep[] {
  const when = (day: string | null, waiting: string) => (day ? dayLabel(day) : waiting);
  return [
    { key: "statement", label: "Statement sent", done: Boolean(dates.statement), note: when(dates.statement, due.statement ? `Due ${dayLabel(due.statement)}` : "Not yet") },
    { key: "certified", label: "Certified", done: Boolean(dates.certified), note: when(dates.certified, due.ipc ? `Due ${dayLabel(due.ipc)}` : "Not yet") },
    { key: "invoice", label: "Tax invoice", done: Boolean(dates.invoice) || noInvoice, note: noInvoice && !dates.invoice ? "Not needed" : when(dates.invoice, "Not sent yet") },
    { key: "paid", label: "Paid", done: Boolean(dates.paid), note: when(dates.paid, due.payment ? `Due ${dayLabel(due.payment)}` : "Not yet") },
  ];
}

function sentence(payment: PaymentDetail, money: (value: number) => string) {
  const said = [];
  if (payment.asked !== null) said.push(`You asked for ${money(payment.asked)}.`);
  if (payment.certified !== null) said.push(`The Engineer certified ${money(payment.certified)}.`);
  if (payment.paid > 0) said.push(`${money(payment.paid)} has arrived.`);
  return said.join(" ");
}

/** Where every dirham went: asked for, less what was deducted or refused, then what's come in. */
function Money({ payment }: { payment: PaymentDetail }) {
  const money = useMoney();
  if (payment.asked === null && payment.certified === null) return null;
  const left = payment.certified === null ? 0 : payment.certified - payment.paid;
  return (
    <section className="happened" aria-label="The money">
      <h2>The money</h2>
      <table className="money-table">
        <tbody>
          {payment.asked !== null && <tr><th scope="row">Asked for</th><td>{money(payment.asked)}</td></tr>}
          {payment.deductions.map((line) => <tr key={line.id}><th scope="row">{line.label}</th><td>− {money(line.amount)}</td></tr>)}
          {payment.refused_lines.map((line) => (
            <tr key={line.id}>
              <th scope="row">
                Refused by the Engineer
                {line.decision !== "open" && line.decision !== "event" && <span className="quiet"> ({line.decision_label.toLowerCase()})</span>}
                {line.decision === "event" && payment.event_id && <span className="quiet">, disputed in <Link to={`/events/${payment.event_id}`}>{payment.event_title}</Link></span>}
              </th>
              <td>− {money(line.amount)}</td>
            </tr>
          ))}
          {payment.certified !== null && <tr className="is-total"><th scope="row">Certified</th><td>{money(payment.certified)}</td></tr>}
          {payment.certified !== null && <tr><th scope="row">Received so far</th><td>{money(payment.paid)}</td></tr>}
          {left > 0 && <tr><th scope="row">Still to come</th><td>{money(left)}</td></tr>}
        </tbody>
      </table>
    </section>
  );
}

function Write({ payment }: { payment: PaymentDetail }) {
  const { start, write } = useStartDraft(`payments/${payment.id}`);
  return (
    <section aria-label="Write your own">
      <div className="write-row">
        <span className="quiet">Or write your own</span>
        {payment.follow_up_item_id ? <Link className="btn" to={`/?item=${payment.follow_up_item_id}`}>Follow-up</Link> : (
          <button type="button" className="btn" disabled title="A follow-up replies to the statement or invoice email. File that email here first.">Follow-up</button>
        )}
        <LoadingButton type="button" className="btn" pending={start.isPending} onClick={() => write("notice")}>Notice</LoadingButton>
        {start.isError && <Failed error={start.error} />}
      </div>
      <WarningNotices paymentId={payment.id} />
    </section>
  );
}

/** One payment: how far it's got, what it needs next, the money, and what's happened. */
export function PaymentPage({ paymentId }: { paymentId: string }) {
  const project = useProject();
  const [params] = useSearchParams();
  const money = useMoney();
  const found = usePayment(project.id, paymentId);
  if (found.isPending) return <Loading />;
  if (found.isError) return <p>This payment couldn't be opened. <Link to="/payments">Go back to Payments</Link></p>;
  const payment = found.data;
  const home = `payments/${payment.id}`;
  const title = `${monthName(payment.month)} payment`;
  const said = sentence(payment, money);
  const records = payment.timeline.filter((entry) => !["milestone", "sent", "published", "receipt"].includes(entry.kind) && !entry.private);
  return (
    <div className="page record-page">
      <div className="page-top"><Link className="back-link" to="/payments">All payments</Link></div>
      <header className="record-header">
        <h1>{title}</h1>
        {said && <p className="lede">{said}</p>}
      </header>
      <div className="payment-steps"><ThreadSteps label="How far this payment has got" steps={steps(payment)} /></div>
      <PaymentNext payment={payment} />
      <Write payment={payment} />
      <Documents home={home} />
      <Money payment={payment} />
      <section className="happened" aria-label="What's happened">
        <AddPanel
          choices={[
            { key: "money", label: "Money received", form: (done) => <ReceivedForm paymentId={payment.id} onDone={done} /> },
            { key: "sent", label: "Something you sent", form: (done) => <MarkSentForm home={home} kinds={PAYMENT_DOCUMENTS} onDone={done} /> },
            { key: "note", label: "A note or file", form: (done) => <AddNoteForm home={home} onDone={done} /> },
            { key: "due", label: "A due date", form: (done) => <AddDueDateForm home={home} records={records} onDone={done} /> },
            { key: "milestone", label: "Work stopped or restarted", form: (done) => <AddMilestoneForm home={home} kinds={PAYMENT_MILESTONES} onDone={done} /> },
          ]}
        />
        {payment.timeline.length === 0 && <p className="quiet">Nothing yet. File an email here from the Inbox, or add something yourself.</p>}
        <Trail entries={payment.timeline} home={home} documents={PAYMENT_DOCUMENTS} markLabel="Mark as a statement, invoice or notice" target={params.get("item")} />
      </section>
    </div>
  );
}
