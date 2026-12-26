import { type ReactNode } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { TimelineEntry, VariationDetail } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { sendJson } from "../../lib/api";
import { useMoney } from "../payments/money";
import { Change } from "../trail/Change";
import { changeFigures } from "./figures";
import { AnswerForm, DetailsForm, PriceForm } from "./VariationForms";
import { answerBody, priceBody, useVariationAction } from "./VariationNext";

/** What it's called, when you were told and whether that was in writing. */
export function DetailsChange({ variation, onDone }: { variation: VariationDetail; onDone: () => void }) {
  const project = useProject();
  const act = useVariationAction(variation.id);
  const save = useProjectMutation(project.id, (words: unknown) => sendJson(projectPath(project.id, `variations/${variation.id}/`), "PATCH", words));
  return (
    <DetailsForm start={variation} pending={save.isPending || act.isPending} error={save.error ?? act.error}
      onSave={({ in_writing, ...words }) => void save.mutateAsync(words)
        .then(() => (in_writing === variation.in_writing ? null : act.mutateAsync({ action: "in-writing", body: { in_writing } }))).then(onDone, () => undefined)} />
  );
}

function AnswerChange({ variation, onDone }: { variation: VariationDetail; onDone: () => void }) {
  const act = useVariationAction(variation.id);
  const { answer, agreed } = variation;
  return (
    <div className="stack">
      <AnswerForm start={{ ...agreed, answer: answer ?? undefined }} asked={variation.asked} save="Save changes" pending={act.isPending} error={act.error}
        onSave={(given) => act.mutate({ action: "answer", body: answerBody(given) }, { onSuccess: onDone })} />
      <div><button type="button" className="linklike small" onClick={() => act.mutate({ action: "answer-clear" }, { onSuccess: onDone })}>They haven't answered yet. Take it off.</button></div>
    </div>
  );
}

function PriceChange({ variation, onDone }: { variation: VariationDetail; onDone: () => void }) {
  const act = useVariationAction(variation.id);
  return <PriceForm start={variation.asked} save="Save changes" pending={act.isPending} error={act.error} onSave={(price) => act.mutate({ action: "price-change", body: priceBody(price) }, { onSuccess: onDone })} />;
}

function Said({ lead, amount, days, none }: { lead: string; amount: number | null; days: number | null; none: string }) {
  const words = changeFigures(useMoney(), amount, days);
  return <p>{words ? `${lead} ${words}.` : none}</p>;
}

/** What a row recorded on this variation, and the form to correct it. null leaves the row as it is on an event. */
export function correctionFor(variation: VariationDetail, entry: TimelineEntry): ReactNode {
  const { asked, agreed } = variation;
  const latest = variation.timeline.find((row) => row.sent_as?.document_kind === "price"); // Newest first: an earlier price is history.
  if (entry.id === latest?.id) {
    return <Change name="the price" figures={<Said lead="You asked for" {...asked} none="What you asked for isn't recorded." />} form={(close) => <PriceChange variation={variation} onDone={close} />} />;
  }
  if (entry.milestone_kind === "variation_agreed" || entry.milestone_kind === "variation_less") {
    return <Change name="the answer" figures={<Said lead="The Engineer agreed" {...agreed} none="No amount or days are recorded as agreed." />} form={(close) => <AnswerChange variation={variation} onDone={close} />} />;
  }
  if (entry.milestone_kind === "instructed") return <Change name="the details" form={(close) => <DetailsChange variation={variation} onDone={close} />} />;
  return null;
}
