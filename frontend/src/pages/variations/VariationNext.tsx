import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { NextStep, VariationDetails } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { daysUntil } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { KIND_NOUN } from "../drafting/DraftPage";
import { nextTitle, useStartDraft } from "../event/EventNext";
import { MarkSentForm } from "../event/TrailActions";
import { Term } from "../glossary/Term";
import { termFor } from "../glossary/terms";
import { ChaseButtons, ChasePanels, OwnDates, type ChasePanel } from "../next/Chase";
import { NextItem, WhyDue } from "../next/NextBox";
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

/** The buttons for a document of your own: write it, carry on with it, or say it's gone. */
function DocumentButtons({ step, home, open, toggle }: { step: NextStep; home: string; open: boolean; toggle: () => void }) {
  const { start, write } = useStartDraft(home);
  const noun = KIND_NOUN[step.document as keyof typeof KIND_NOUN];
  const { state = "new", draft_id, publication_id } = step.progress ?? {};
  return (
    <>
      {state === "new" && <LoadingButton type="button" className="btn btn-primary" pending={start.isPending} onClick={() => write(step.document!)}>Write the {noun}</LoadingButton>}
      {state === "draft" && <Link className="btn btn-primary" to={`/drafts/${draft_id}`}>Continue the {noun}</Link>}
      {state === "published" && <Link className="btn" to={`/published/${publication_id}`}>Open the {noun}</Link>}
      <button type="button" className={state === "published" ? "btn btn-primary" : "btn"} aria-expanded={open} onClick={toggle}>I've sent it</button>
      {start.isError && <Failed error={start.error} />}
    </>
  );
}

// The steps only a variation has. The rest are the event's own.
const OWN = ["instruction", "price", "reply", "protect", "difference", "in_payments"];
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
  const actions = (
    <>
      {chasing && <ChaseButtons step={step} late={late} panel={panel} toggle={toggle} />}
      {((step.kind === "instruction" && !step.chase) || step.kind === "price") && <DocumentButtons step={step} home={home} open={panel === "sent"} toggle={() => toggle("sent")} />}
      {step.kind === "instruction" && (
        <button type="button" className="btn" onClick={() => void decide("in-writing", { in_writing: true }, "Marked as in writing.", { action: "in-writing", body: { in_writing: false } })}>It's in writing now</button>
      )}
      {step.kind === "reply" && <button type="button" className={chasing ? "btn" : "btn btn-primary"} aria-expanded={panel === "answer"} onClick={() => toggle("answer")}>They've answered</button>}
      {!chasing && <ChaseButtons step={step} late={late} panel={panel} toggle={toggle} />}
      {step.kind === "protect" && (
        <>
          <LoadingButton type="button" className="btn btn-primary" pending={start.isPending} onClick={() => write("notice")}>Write a notice</LoadingButton>
          <button type="button" className="btn" onClick={() => void decide("notice-needed", { needed: false }, "No notice for this one.", { action: "notice-needed", body: { needed: true } })}>Not needed</button>
        </>
      )}
      {step.kind === "difference" && (
        <>
          <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => act.mutate({ action: "claim" })}>Claim the rest</button>
          <button type="button" className="btn" aria-expanded={panel === "price"} onClick={() => toggle("price")}>Send a new price</button>
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void decide("accept-rest", { accepted: true }, "Accepted their answer.", { action: "accept-rest", body: { accepted: false } })}>Accept their answer</button>
        </>
      )}
      {step.kind === "in_payments" && <Link className="btn" to="/payments">Open Payments</Link>}
      {step.why && <button type="button" className="btn btn-quiet" aria-expanded={panel === "why"} onClick={() => toggle("why")}>Why?</button>}
    </>
  );
  const savePrice = (price: PriceSent) => act.mutate({
    action: "price", body: { ...priceBody(price), ...(step.kind === "price" && step.progress?.state === "published" ? { publication_id: step.progress.publication_id } : {}) },
  }, { onSuccess: () => setPanel("") });
  return (
    <NextItem title={nextTitle(step)} text={step.text} late={late} holder={step.holder} help={term && <Term name={term} />} actions={actions}>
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
        <AnswerForm asked={variation.asked} pending={act.isPending} onSave={(answer) => act.mutate({ action: "answer", body: answerBody(answer) }, { onSuccess: () => setPanel("") })} />
      )}
      {(act.isError || start.isError) && <Failed error={act.error ?? start.error} />}
    </NextItem>
  );
}

/** What was decided about the change, and the way back. */
export function Decided({ eventId, variation }: { eventId: string; variation: VariationDetails }) {
  const act = useVariationAction(eventId);
  const { stage, answer, payment } = variation;
  const closed = stage === "closed";
  const rows = [
    ...(answer === "less" && variation.rest_accepted && !closed ? [{ words: "You accepted the Engineer's answer.", undo: "Change your mind", action: "accept-rest", body: { accepted: false } }] : []),
    ...(!answer && variation.notice_not_needed && !closed ? [{ words: "You said this needs no notice.", undo: "Ask me again", action: "notice-needed", body: { needed: true } }] : []),
    ...(payment ? [{ words: <>Its money is in <Link to={`/payments?payment=${payment.id}`}>{payment.month}'s statement</Link>.</>, undo: "Take it out", action: "payment", body: { payment_id: payment.id, included: false } }] : []),
  ];
  return (
    <>
      {rows.map((row) => (
        <div key={row.action} className="small quiet settled-line">
          {row.words} <button type="button" className="linklike" disabled={act.isPending} onClick={() => act.mutate({ action: row.action, body: row.body })}>{row.undo}</button>
        </div>
      ))}
      {act.isError && <Failed error={act.error} />}
    </>
  );
}
