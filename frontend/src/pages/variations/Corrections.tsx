import { type ReactNode } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { EventDetail, TimelineEntry, VariationDetails } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { sendJson } from "../../lib/api";
import { useMoney } from "../payments/money";
import { Change } from "../trail/Change";
import { changeFigures } from "./figures";
import { AnswerForm, DetailsForm, PriceForm } from "./VariationForms";
import { answerBody, priceBody, useVariationAction } from "./VariationNext";

/** An event that's known to be a variation. */
export type ChangeEvent = EventDetail & { variation: VariationDetails };

/** What it's called, when you were told and whether that was in writing. */
export function DetailsChange({ event, onDone }: { event: ChangeEvent; onDone: () => void }) {
  const project = useProject();
  const { variation } = event;
  const act = useVariationAction(event.id);
  const save = useProjectMutation(project.id, (words: unknown) => sendJson(projectPath(project.id, `events/${event.id}/variation/`), "PATCH", words));
  return (
    <DetailsForm start={{ ...variation, title: event.title, description: event.description }} pending={save.isPending || act.isPending} error={save.error ?? act.error}
      onSave={({ in_writing, ...words }) => void save.mutateAsync(words)
        .then(() => (in_writing === variation.in_writing ? null : act.mutateAsync({ action: "in-writing", body: { in_writing } }))).then(onDone, () => undefined)} />
  );
}

function AnswerChange({ event, onDone }: { event: ChangeEvent; onDone: () => void }) {
  const act = useVariationAction(event.id);
  const { variation } = event;
  const { answer, agreed } = variation;
  return (
    <div className="stack">
      <AnswerForm start={{ ...agreed, answer: answer ?? undefined }} asked={variation.asked} only={["agreed", "less", "not_variation", "cancelled"]} save="Save changes" pending={act.isPending} error={act.error}
        onSave={(given) => act.mutate({ action: "answer", body: answerBody(given) }, { onSuccess: onDone })} />
      <div><button type="button" className="linklike small" onClick={() => act.mutate({ action: "answer-clear" }, { onSuccess: onDone })}>They haven't answered yet. Take it off.</button></div>
    </div>
  );
}

function OrderChange({ event, onDone }: { event: ChangeEvent; onDone: () => void }) {
  const act = useVariationAction(event.id);
  const { variation } = event;
  return (
    <div className="stack">
      <AnswerForm start={{ answer: "order", on: variation.order?.on ?? null, number: variation.order?.number, amount: variation.agreed.amount, days: variation.agreed.days }} asked={variation.asked} only={["order"]} save="Save changes" pending={act.isPending} error={act.error}
        onSave={(given) => act.mutate({ action: "answer", body: answerBody(given) }, { onSuccess: onDone })} />
      <div><button type="button" className="linklike small" onClick={() => act.mutate({ action: "order-clear" }, { onSuccess: onDone })}>There's no order yet. Take it off.</button></div>
    </div>
  );
}

function PriceChange({ event, onDone }: { event: ChangeEvent; onDone: () => void }) {
  const act = useVariationAction(event.id);
  const { variation } = event;
  return <PriceForm start={variation.asked} save="Save changes" pending={act.isPending} error={act.error} onSave={(price) => act.mutate({ action: "price-change", body: priceBody(price) }, { onSuccess: onDone })} />;
}

function Said({ lead, amount, days, none }: { lead: string; amount: number | null; days: number | null; none: string }) {
  const words = changeFigures(useMoney(), amount, days);
  return <p>{words ? `${lead} ${words}.` : none}</p>;
}

/** What a row recorded on this variation, and the form to correct it. null leaves the row as it is on any other event. */
export function correctionFor(event: ChangeEvent, entry: TimelineEntry): ReactNode {
  const { asked, agreed } = event.variation;
  const latest = event.timeline.find((row) => row.sent_as?.document_kind === "price"); // Newest first: an earlier price is history.
  if (entry.id === latest?.id) {
    return <Change name="the price" figures={<Said lead="You asked for" {...asked} none="What you asked for isn't recorded." />} form={(close) => <PriceChange event={event} onDone={close} />} />;
  }
  if (entry.milestone_kind === "variation_refused" || entry.milestone_kind === "variation_cancelled") {
    return <Change name="the answer" form={(close) => <AnswerChange event={event} onDone={close} />} />;
  }
  if (entry.milestone_kind === "variation_agreed" || entry.milestone_kind === "variation_less") {
    return <Change name="the answer" figures={<Said lead="The Engineer agreed" {...agreed} none="No amount or days are recorded as agreed." />} form={(close) => <AnswerChange event={event} onDone={close} />} />;
  }
  if (entry.milestone_kind === "variation_ordered") return <Change name="the order" figures={<p>{event.variation.order?.number || "It has no number recorded."}</p>} form={(close) => <OrderChange event={event} onDone={close} />} />;
  if (entry.milestone_kind === "instructed") return <Change name="the details" form={(close) => <DetailsChange event={event} onDone={close} />} />;
  return null;
}
