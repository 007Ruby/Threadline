import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { EventDetail, NextStep } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { daysUntil, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { termFor } from "../glossary/terms";
import { DateForm, NextItem, WhyDue } from "../next/NextBox";
import { DocumentButtons } from "./DocumentButtons";
import { nextTitle } from "./EventNext";
import { MarkSentForm } from "./TrailActions";

type Choices = Partial<Pick<EventDetail, "aware_on" | "notice_not_needed" | "first_step_not_needed">>;

function useChoices(eventId: string) {
  const project = useProject();
  return useProjectMutation(project.id, (body: Choices) => sendJson(projectPath(project.id, `events/${eventId}/`), "PATCH", body));
}

const SENT = { protect: { notice: "Your notice" }, first: { rfi: "Your RFI or letter" } };
const FLAG = { protect: "notice_not_needed", first: "first_step_not_needed" } as const;
export const isEarlyStep = (step: NextStep) => step.kind === "protect" || step.kind === "first";

/** What an event needs from the day it's opened: tell the Engineer, and protect the right to claim. Either can be turned down. */
export function EarlyStep({ step, eventId }: { step: NextStep; eventId: string }) {
  const toast = useToast();
  const save = useChoices(eventId);
  const [panel, setPanel] = useState<"" | "sent" | "why" | "aware">("");
  const toggle = (next: typeof panel) => setPanel(panel === next ? "" : next);
  const kind = step.kind as keyof typeof FLAG;
  const home = `events/${eventId}`;
  const term = termFor(step);
  // Awaited rather than passed as onSuccess: a finished step leaves the page, and its onSuccess would go with it.
  const turnDown = () => save.mutateAsync({ [FLAG[kind]]: true }).then(() => toast({ message: "Marked as not needed.", onAction: () => save.mutate({ [FLAG[kind]]: false }) }), () => undefined);
  const actions = (
    <>
      <DocumentButtons step={step} home={home} open={panel === "sent"} toggle={() => toggle("sent")} />
      {step.why && <button type="button" className="btn btn-quiet" aria-expanded={panel === "why"} onClick={() => toggle("why")}>Why?</button>}
      {kind === "protect" && <button type="button" className="btn btn-quiet" aria-expanded={panel === "aware"} onClick={() => toggle("aware")}>Change when you became aware</button>}
      <button type="button" className="btn btn-quiet" disabled={save.isPending} onClick={() => void turnDown()}>Not needed</button>
    </>
  );
  return (
    <NextItem title={nextTitle(step)} text={step.text} late={Boolean(step.due_date && daysUntil(step.due_date) < 0)} help={term && <Term name={term} />} actions={actions}>
      {panel === "why" && step.why && <WhyDue why={step.why} deadlineId={null} />}
      {panel === "sent" && <MarkSentForm home={home} kinds={SENT[kind]} publicationId={step.progress?.publication_id} onDone={() => setPanel("")} />}
      {panel === "aware" && (
        <DateForm label="Became aware on" initial={step.aware_on ?? toIso(new Date())} save="Save" pending={save.isPending}
          onSave={(day) => save.mutate({ aware_on: day }, { onSuccess: () => setPanel("") })} />
      )}
      {save.isError && <Failed error={save.error} />}
    </NextItem>
  );
}

/** What was turned down, and the way back. */
export function TurnedDown({ event }: { event: EventDetail }) {
  const save = useChoices(event.id);
  const rows = ([["notice_not_needed", "You said this needs no notice."], ["first_step_not_needed", "You said the Engineer doesn't need telling."]] as const).filter(([flag]) => event[flag]);
  return (
    <>
      {rows.map(([flag, words]) => (
        <div key={flag} className="small quiet settled-line">
          {words} <button type="button" className="linklike" disabled={save.isPending} onClick={() => save.mutate({ [flag]: false })}>Ask me again</button>
        </div>
      ))}
      {save.isError && <Failed error={save.error} />}
    </>
  );
}
