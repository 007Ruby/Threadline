import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { NextStep, VariationDetails } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { daysUntil, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { DocumentButtons } from "../event/DocumentButtons";
import { nextTitle, useStartDraft } from "../event/EventNext";
import { MarkSentForm } from "../event/TrailActions";
import { Term } from "../glossary/Term";
import { termFor } from "../glossary/terms";
import { ChaseButton, ChasePanels, OwnDates, remindOption, type ChasePanel } from "../next/Chase";
import { NextItem, option, WhyDue } from "../next/NextBox";
import { useMoney } from "../payments/money";
import { AnswerForm, PriceForm, type AnswerGiven, type PriceSent } from "./VariationForms";

export function useVariationAction(eventId: string) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson<VariationDetails>(projectPath(project.id, `events/${eventId}/variation/${action}/`), "POST", body ?? {}),
  );
}

// The API reads an empty box as "not recorded".
export const priceBody = ({ on, ...figures }: PriceSent) => ({ sent_on: on, ...figures });
export const answerBody = ({ on, ...figures }: AnswerGiven) => ({ answered_on: on, ...figures });

type Panel = "" | ChasePanel | "sent" | "answer" | "why" | "price";

// The steps only a variation has. The rest are the event's own.
const OWN = ["accepted", "order", "instruction", "price", "reply", "difference", "not_variation", "cancelled", "in_payments"];
export const isVariationStep = (step: NextStep) => OWN.includes(step.kind);

/** One step on a variation. Each one is a suggestion: every step can be done, corrected or turned down. */
export function VariationNextStep({ step, eventId, variation }: { step: NextStep; eventId: string; variation: VariationDetails }) {
  const toast = useToast();
  const money = useMoney();
  const act = useVariationAction(eventId);
  const [panel, setPanel] = useState<Panel>("");
  const home = `events/${eventId}`;
  const { start, write } = useStartDraft(home);
  const toggle = (next: Panel) => setPanel(panel === next ? "" : next);
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const chasing = Boolean(step.chase) && (late || step.reminded);
  const term = termFor(step);
  // Awaited rather than passed as onSuccess: a finished step leaves the page, and its onSuccess would go with it.
  const decide = (action: string, body: unknown, message: string, undo: { action: string; body?: unknown }) =>
    act.mutateAsync({ action, body }).then(() => toast({ message, onAction: () => act.mutate(undo) }), () => undefined);
  const nowInWriting = () => void decide("in-writing", { in_writing: true }, "Marked as in writing.", { action: "in-writing", body: { in_writing: false } });
  // Beside following up it's one of two buttons. Beside writing the confirmation it would be a third, so it goes under More.
  const inWriting = step.kind === "instruction" && Boolean(step.chase);
  const actions = (
    <>
      {chasing && <ChaseButton step={step} late={late} panel={panel} toggle={toggle} />}
      {((step.kind === "instruction" && !step.chase) || step.kind === "price") && <DocumentButtons step={step} home={home} open={panel === "sent"} toggle={() => toggle("sent")} />}
      {inWriting && (
        <button type="button" className="btn" onClick={nowInWriting}>It's in writing now</button>
      )}
      {(step.kind === "accepted" || step.kind === "order") && <button type="button" className={chasing ? "btn" : "btn btn-primary"} aria-expanded={panel === "answer"} onClick={() => toggle("answer")}>{step.kind === "order" ? "They've sent it" : "They've replied"}</button>}
      {step.kind === "reply" && <button type="button" className={chasing ? "btn" : "btn btn-primary"} aria-expanded={panel === "answer"} onClick={() => toggle("answer")}>They've answered</button>}
      {!chasing && <ChaseButton step={step} late={late} panel={panel} toggle={toggle} />}
      {step.kind === "difference" && (
        <>
          <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => act.mutate({ action: "claim" })}>Claim the rest</button>
          <button type="button" className="btn" aria-expanded={panel === "price"} onClick={() => toggle("price")}>Send a new price</button>
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void decide("accept-rest", { accepted: true }, "Accepted their answer.", { action: "accept-rest", body: { accepted: false } })}>Accept their answer</button>
        </>
      )}
      {step.kind === "not_variation" && (
        <>
          <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => act.mutate({ action: "claim" })}>Claim it</button>
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void decide("answer", { answer: "discussing", answered_on: toIso(new Date()) }, "Still open. Your claim dates keep running.", { action: "answer", body: { answer: "not_variation", answered_on: variation.agreed.on } })}>Keep talking</button>
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void decide("accept-rest", { accepted: true }, "Accepted their answer.", { action: "accept-rest", body: { accepted: false } })}>Accept their answer</button>
        </>
      )}
      {step.kind === "cancelled" && (
        <>
          <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => act.mutate({ action: "claim" })}>Yes, claim it</button>
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void decide("accept-rest", { accepted: true }, "Nothing to claim.", { action: "accept-rest", body: { accepted: false } })}>No, it didn't</button>
        </>
      )}
      {step.kind === "in_payments" && <Link className="btn" to="/payments">Open Payments</Link>}
    </>
  );
  const more = [
    ...option(step.talking, "Send a new price", "Writes or records a new price. The last answer stays in what's happened.", () => toggle("price")),
    ...option(step.kind === "price", "They've already answered", "Records their answer, even though no price has gone out.", () => toggle("answer")),
    ...option(step.kind === "instruction" && !inWriting, "It's in writing now", "Records that a written instruction has arrived.", nowInWriting),
    ...remindOption(step, toggle),
  ];
  const savePrice = (price: PriceSent) => act.mutate({
    action: "price", body: { ...priceBody(price), ...(step.kind === "price" && step.progress?.state === "published" ? { publication_id: step.progress.publication_id } : {}) },
  }, { onSuccess: () => setPanel("") });
  return (
    <NextItem title={nextTitle(step)} text={step.text} late={late} holder={step.holder} help={term && <Term name={term} />} why={step.why && { open: panel === "why", toggle: () => toggle("why") }} actions={actions} more={more}>
      {step.paid_anyway && <p>Whichever you choose, you can still be paid the {money(Number(step.paid_anyway))} they agreed. Payments will remind you to ask for it.</p>}
      <OwnDates step={step} />
      <ChasePanels step={step} panel={panel} onDone={() => setPanel("")} />
      {panel === "why" && step.why && <WhyDue why={step.why} deadlineId={step.deadline_id} />}
      {panel === "sent" && step.kind === "price" && <PriceForm pending={act.isPending} onSave={savePrice} />}
      {panel === "sent" && step.kind === "instruction" && (
        <MarkSentForm home={home} kinds={{ confirmation: "Your confirmation" }} publicationId={step.progress?.publication_id} onDone={() => setPanel("")} />
      )}
      {panel === "price" && (
        <div className="stack">
          <p>
            Already sent one? Record it here. If not,{" "}
            <button type="button" className="linklike" disabled={start.isPending} onClick={() => write("price")}>write it now</button>. Either way, the Engineer's last answer stays in what's happened.
          </p>
          <PriceForm start={{ amount: variation.asked.amount, days: variation.asked.days }} pending={act.isPending} onSave={savePrice} />
        </div>
      )}
      {panel === "answer" && (
        <AnswerForm asked={step.kind === "order" ? variation.agreed : variation.asked} priced={Boolean(variation.asked.on)} {...(step.kind === "order" ? { only: ["order"], start: { answer: "order", amount: variation.agreed.amount, days: variation.agreed.days } } : {})} pending={act.isPending} onSave={(answer) => act.mutate({ action: "answer", body: answerBody(answer) }, { onSuccess: () => setPanel("") })} />
      )}
      {(act.isError || start.isError) && <Failed error={act.error ?? start.error} />}
    </NextItem>
  );
}

/** What was decided about the change, and the way back. */
export function Decided({ eventId, variation }: { eventId: string; variation: VariationDetails }) {
  const act = useVariationAction(eventId);
  const { stage, answer, payment, part_payments: parts = [] } = variation;
  const closed = stage === "closed";
  const rows = [
    ...(answer && answer !== "agreed" && variation.rest_accepted && !closed ? [{ words: answer === "cancelled" ? "You said the cancelled change cost you nothing." : "You accepted the Engineer's answer.", key: "rest", undo: "Change your mind", action: "accept-rest", body: { accepted: false } }] : []),
    ...parts.map((part) => ({ key: part.id, words: <>Part of its money was in <Link to={`/payments?payment=${part.id}`}>{part.month}'s IPA</Link>.</>, undo: "Take it out", action: "payment", body: { payment_id: part.id, included: false } })),
    ...(payment ? [{ key: payment.id, words: <>{parts.length ? "The rest of its" : "Its"} money is in <Link to={`/payments?payment=${payment.id}`}>{payment.month}'s IPA</Link>.</>, undo: "Take it out", action: "payment", body: { payment_id: payment.id, included: false } }] : []),
  ];
  return (
    <>
      {rows.map((row) => (
        <div key={row.key} className="small quiet settled-line">
          {row.words} <button type="button" className="linklike" disabled={act.isPending} onClick={() => act.mutate({ action: row.action, body: row.body })}>{row.undo}</button>
        </div>
      ))}
      {act.isError && <Failed error={act.error} />}
    </>
  );
}
