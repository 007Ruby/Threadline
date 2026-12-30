import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { NextStep, PaymentDetail, PaymentStep } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { dayLabel, daysUntil } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { nextTitle, Step } from "../event/EventNext";
import { Term } from "../glossary/Term";
import { termFor } from "../glossary/terms";
import { ChaseButton, ChasePanels, CopyMessage, OwnDates, remindOption, type ChasePanel } from "../next/Chase";
import { DateForm, NextBox, NextItem, option, WhyDue } from "../next/NextBox";
import { InvoiceForm, IpcForm, MoneyInForm, StatementSentForm, type Figures } from "./PaymentForms";

export function usePaymentAction(paymentId: string) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson<PaymentDetail>(projectPath(project.id, `payments/${paymentId}/${action}/`), "POST", body ?? {}),
  );
}

/** Money in, for the payment's own page. */
export function ReceivedForm({ paymentId, onDone }: { paymentId: string; onDone: () => void }) {
  const act = usePaymentAction(paymentId);
  return <MoneyInForm pending={act.isPending} error={act.error} onSave={({ on, amount }) => act.mutate({ action: "received", body: { received_on: on, amount } }, { onSuccess: onDone })} />;
}

/** The IPC as it's recorded now, for changing it. Null before there is one. */
export const recorded = (payment: PaymentDetail): Figures | null => payment.certified === null ? null : {
  on: payment.dates.certified, amount: String(payment.certified),
  lines: [...payment.deductions, ...payment.refused_lines.map((line) => ({ ...line, kind: "refused" }))].map(({ kind, amount }) => ({ kind, amount: String(amount) })),
};

const MAIN: Partial<Record<PaymentStep["kind"], string>> = { statement: "I've sent it", invoice: "I've sent it", ipc: "Record the IPC", money: "Record money received" };

function MoneyStep({ step, payment }: { step: PaymentStep; payment: PaymentDetail }) {
  const project = useProject();
  const toast = useToast();
  const navigate = useNavigate();
  const act = usePaymentAction(payment.id);
  const issue = useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson(projectPath(project.id, `issues/${step.issue_id}/${action}/`), "POST", body ?? {}),
  );
  const include = useProjectMutation(project.id, (change: () => Promise<unknown>) => change());
  const [panel, setPanel] = useState<"" | ChasePanel | "main" | "why" | "received" | "ask-why" | "clause">("");
  const toggle = (next: typeof panel) => setPanel(panel === next ? "" : next);
  const close = () => setPanel("");
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const chasing = Boolean(step.chase) && (late || step.reminded);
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
  const term = termFor(step);
  const includeAgreed = () => {
    const say = (included: boolean) => act.mutateAsync({ action: "agreed", body: { issue_id: step.issue_id, included } });
    return say(true).then(() => toast({ message: "It's in this IPA.", onAction: () => void say(false) }), () => undefined);
  };
  const includeVariation = (part = false) => {
    const say = (included: boolean) => sendJson(projectPath(project.id, `events/${step.variation!.event_id}/variation/payment/`), "POST", { payment_id: payment.id, included, part });
    return include.mutateAsync(() => say(true)).then(() => toast({ message: part ? "Part of it is in this IPA. The next one asks about the rest." : "It's in this IPA.", onAction: () => include.mutate(() => say(false)) }), () => undefined);
  };
  const interest = (included: boolean, message: string) => {
    const say = (value: boolean | null) => act.mutateAsync({ action: "interest", body: { late_ids: step.late_ids, included: value } });
    return say(included).then(() => toast({ message, onAction: () => void say(null) }), () => undefined);
  };
  const claimLate = () => act.mutateAsync({ action: "claim-late" }).then((result) => navigate(`/events/${result.event_id}`), () => undefined);
  const main = MAIN[step.kind];
  // Many contracts count from the Engineer receiving the IPA, which can be later than the day it was sent.
  const countsFromReceipt = step.due_date && payment.why?.counted_from === "statement_received" && payment.dates.statement;
  return (
    <NextItem
      title={nextTitle(step)}
      text={step.text}
      late={late}
      holder={step.holder}
      help={term && <Term name={term} />}
      why={step.why ? { open: panel === "why", toggle: () => toggle("why") } : step.clause && { open: panel === "clause", toggle: () => toggle("clause") }}
      actions={
        <>
          {chasing && <ChaseButton step={step} late={late} panel={panel} toggle={toggle} />}
          {main && <button type="button" className={chasing ? "btn" : "btn btn-primary"} aria-expanded={panel === "main"} onClick={() => toggle("main")}>{main}</button>}
          {!chasing && <ChaseButton step={step} late={late} panel={panel} toggle={toggle} />}
          {step.kind === "paid" && <button type="button" className="btn btn-primary" onClick={() => act.mutate({ action: "close" })}>Yes, it's paid</button>}
          {step.kind === "unexplained" && (
            <>
              <button type="button" className="btn btn-primary" onClick={() => act.mutate({ action: "explain", body: { kind: "refused" } })}>The Engineer refused it</button>
              <button type="button" className="btn" onClick={() => act.mutate({ action: "explain", body: { kind: "retention" } })}>It's retention</button>
              <button type="button" className="btn btn-quiet" aria-expanded={panel === "main"} onClick={() => toggle("main")}>Several reasons</button>
            </>
          )}
          {step.kind === "agreed" && (
            <>
              <button type="button" className="btn btn-primary" onClick={() => includeAgreed()}>It's in this IPA</button>
              <Link className="btn" to={`/events/${step.event_id}`}>Open the event</Link>
            </>
          )}
          {step.kind === "variation" && (
            <>
              <button type="button" className="btn btn-primary" disabled={include.isPending} onClick={() => void includeVariation()}>{step.variation!.part_before ? "The rest is in this IPA" : "It's in this IPA"}</button>
              <button type="button" className="btn" disabled={include.isPending} onClick={() => void includeVariation(true)}>Only part of it</button>
            </>
          )}
          {step.kind === "interest" && (
            <>
              <button type="button" className="btn btn-primary" onClick={() => void interest(true, "It's in this IPA.")}>It's in this IPA</button>
              <button type="button" className="btn" onClick={() => void interest(false, "Interest left out.")}>Don't ask</button>
            </>
          )}
          {step.kind === "refused" && (
            <>
              {step.ask_why && (step.ask_why.item_id
                ? <Link className="btn btn-primary" to={`/?item=${step.ask_why.item_id}`}>Ask why</Link>
                : <button type="button" className="btn btn-primary" aria-expanded={panel === "ask-why"} onClick={() => toggle("ask-why")}>Ask why</button>)}
              <button type="button" className="btn" onClick={() => refused("ask_later", "Your next IPA will remind you.")}>Add it to the next IPA</button>
              <button type="button" className="btn" onClick={() => refused("event")}>Claim it</button>
              <button type="button" className="btn btn-quiet" onClick={() => refused("accepted", "Accepted.")}>Accept it</button>
            </>
          )}
          {step.kind === "fixed" && <button type="button" className="btn" onClick={() => issue.mutate({ action: "fixed" })}>{step.ended && !step.not_fixed ? "Yes, they fixed it" : "The Employer fixed the problem"}</button>}
          {step.kind === "fixed" && step.ended && !step.not_fixed && <button type="button" className="btn" onClick={() => issue.mutate({ action: "not-fixed" })}>No</button>}
        </>
      }
      more={[
        ...remindOption(step, toggle),
        ...option(step.can_claim, "Start a claim", "For when the delay cost you time or money. Opens an event linked to this payment, starting with a notice.", () => void claimLate()),
        ...option(countsFromReceipt, "Change when the IPA was received", "The due date is counted from that day, so it moves too.", () => toggle("received")),
        ...option(step.kind === "variation", "Open the event", "Shows the variation's records and what was agreed.", () => navigate(`/events/${step.variation!.event_id}`)),
        ...option(step.kind === "invoice", "Not needed", "This payment moves on without a tax invoice.", () => void noInvoice()),
      ]}
    >
      {step.remember && step.remember.length > 0 && (
        <ul aria-label="Remember" className="small">
          {step.remember.map((line) => <li key={line.text}>{line.text} Open {line.payments.map((from, n) => <span key={from.id}>{n > 0 && ", "}<Link to={`/payments?payment=${from.id}`}>{from.month}</Link></span>)}</li>)}
        </ul>
      )}
      <OwnDates step={step} />
      {panel === "ask-why" && <CopyMessage start={step.ask_why!.text} />}
      {panel === "clause" && step.clause && (
        <blockquote className="small">“{step.clause.quote}” <Link to={`/contract?chunk=${step.clause.chunk_id}&quote=${encodeURIComponent(step.clause.quote)}`}>{step.clause.label}</Link></blockquote>
      )}
      <ChasePanels step={step} panel={panel} onDone={close} />
      {panel === "why" && step.why && <WhyDue why={step.why} />}
      {panel === "received" && (
        <DateForm label="The Engineer received the IPA on" initial={payment.dates.statement_received ?? payment.dates.statement!} save="Save" pending={act.isPending}
          onSave={(day) => act.mutate({ action: "statement-received", body: { received_on: day } }, { onSuccess: close })} />
      )}
      {panel === "main" && step.kind === "statement" && (
        <StatementSentForm pending={act.isPending} onSave={({ on, amount }) => act.mutate({ action: "statement", body: { sent_on: on, amount: amount || null } }, { onSuccess: close })} />
      )}
      {panel === "main" && (step.kind === "ipc" || step.kind === "unexplained") && (
        <IpcForm asked={payment.asked} start={recorded(payment)} pending={act.isPending} onSave={({ on, amount, lines }) => act.mutate({ action: "ipc", body: { certified_on: on, certified_amount: amount, lines } }, { onSuccess: close })} />
      )}
      {panel === "main" && step.kind === "money" && <ReceivedForm paymentId={payment.id} onDone={close} />}
      {panel === "main" && step.kind === "invoice" && (
        <InvoiceForm suggested={payment.invoice?.suggested ?? null} certified={payment.certified} pending={act.isPending}
          onSave={({ on, ...invoice }) => act.mutate({ action: "invoice", body: { sent_on: on, ...invoice } }, { onSuccess: close })} />
      )}
      {(act.isError || issue.isError || include.isError) && <Failed error={act.error ?? issue.error ?? include.error} />}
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
