import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { DisputeProgress, NextStep } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { ThreadSteps } from "../../app/Thread";
import { useToast } from "../../app/Toast";
import { dayLabel, daysUntil, dueWords, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { AgreedForm } from "../event/AgreedForm";
import { Term } from "../glossary/Term";
import type { TermName } from "../glossary/terms";
import { ChaseButtons, ChasePanels, OwnDates, type ChasePanel } from "../next/Chase";
import { ChangeDate, DateForm, NextItem, WhyDue } from "../next/NextBox";
import { DisputeClause } from "./DisputeRoute";

const ADVICE = "A dispute can have serious consequences. Get legal advice before each step.";
type Stage = NonNullable<NextStep["stage"]>;
type Panel = "" | ChasePanel | "why" | "date" | "record" | "objected" | "settled";

/** What a person records at each stage, and what the day is called. */
const RECORD: Partial<Record<Stage, { button: string; step: string; day: string }>> = {
  raise: { button: "I've raised it", step: "raised", day: "Raised on" },
  decision: { button: "They've decided", step: "decided", day: "Decided on" },
  object: { button: "Object to it", step: "objected", day: "Objected on" },
};
const TERM: Partial<Record<Stage, TermName>> = { raise: "dispute", decision: "dispute_decision", object: "objection", talks: "talks" };
const STEP_TERM: Record<string, TermName> = { raised: "dispute", decision: "dispute_decision", talks: "talks" };

/** How far the dispute has got. Only the steps this contract sets are here, so there's nothing to show until they're accepted. */
export function DisputeThread({ dispute }: { dispute: DisputeProgress }) {
  if (dispute.steps.length < 2) return null;
  const note = ({ on, due, done }: DisputeProgress["steps"][number]) => (on ? dayLabel(on) : due && !done ? `Until ${dayLabel(due)}` : done ? "" : "Not yet");
  return (
    <div className="payment-steps">
      <ThreadSteps label="How far this dispute has got" steps={dispute.steps.map((step) => {
        const term = STEP_TERM[step.key] ?? (step.label === "Arbitration" ? "arbitration" : undefined);
        return { key: step.key, label: step.label, done: step.done, note: note(step), help: term && <Term name={term} /> };
      })} />
    </div>
  );
}

/** A rejected claim and each step of a dispute. A person records what happened; nothing is written or sent from here. */
export function DisputeStep({ step }: { step: NextStep }) {
  const project = useProject();
  const toast = useToast();
  const [panel, setPanel] = useState<Panel>("");
  const act = useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) => sendJson(projectPath(project.id, `issues/${step.issue_id}/${action}/`), "POST", body ?? {}));
  const toggle = (next: Panel) => setPanel(panel === next ? "" : next);
  // Awaited rather than passed as onSuccess: a finished step leaves the page, and its onSuccess would go with it.
  const run = (action: string, body?: unknown, done?: string, undo = "reopen") => act.mutateAsync({ action, body }).then(() => {
    setPanel("");
    if (done) toast({ message: done, onAction: () => act.mutate({ action: undo }) });
  }, () => undefined);
  const today = toIso(new Date());
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const rejected = step.kind === "rejected";
  const { stage, final } = step;
  const record = stage && RECORD[stage];
  const term = rejected ? "dispute" : stage && TERM[stage];
  const quiet = (label: string, next: Panel) => <button type="button" className="btn btn-quiet" aria-expanded={panel === next} onClick={() => toggle(next)}>{label}</button>;
  const settled = (outcome: string, message: string) => run("settle", { outcome }, message);
  const actions = (
    <>
      {rejected && (
        <>
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void run("dispute", undefined, "You're disputing it. Its steps are here.", "undispute")}>Dispute it</button>
          <ChaseButtons step={step} late={false} panel={panel} toggle={toggle} />
          <button type="button" className="btn" disabled={act.isPending} onClick={() => void settled("rejection_accepted", "Rejection accepted.")}>Accept it</button>
        </>
      )}
      {stage === "object" && <button type="button" className="btn" aria-expanded={panel === "settled"} onClick={() => toggle("settled")}>Accept it</button>}
      {record && <button type="button" className={stage === "raise" ? "btn btn-primary" : "btn"} aria-expanded={panel === "record"} onClick={() => toggle("record")}>{record.button}</button>}
      {stage === "decision" && step.overdue && <button type="button" className="btn" aria-expanded={panel === "objected"} onClick={() => toggle("objected")}>I've objected, as none came</button>}
      {(stage === "talks" || stage === "final") && final && <button type="button" className="btn" aria-expanded={panel === "record"} onClick={() => toggle("record")}>It's gone to {final}</button>}
      {!rejected && stage !== "object" && stage !== "raise" && <button type="button" className="btn" aria-expanded={panel === "settled"} onClick={() => toggle("settled")}>{stage === "result" ? "It's ended" : "We've settled it"}</button>}
      {stage === "raise" && <button type="button" className="btn btn-quiet" disabled={act.isPending} onClick={() => void run("undispute", undefined, "Not disputing it.", "dispute")}>Don't dispute it</button>}
      {step.why && quiet("Why?", "why")}
      {!step.why && step.clause && quiet("Why?", "why")}
      {step.deadline_id && quiet("Change date", "date")}
    </>
  );
  const recording = record ?? { step: "final", day: `Went to ${final} on` };
  return (
    <NextItem title={step.due_date && step.subject ? `${step.subject} ${dueWords(step.due_date)}` : step.title} text={step.text} late={late} help={term && <Term name={term} />} actions={actions}>
      {!rejected && <p className="small">{ADVICE}</p>}
      <OwnDates step={step} />
      <ChasePanels step={step} panel={panel} onDone={() => setPanel("")} />
      {panel === "why" && step.why && <WhyDue why={step.why} deadlineId={step.deadline_id} />}
      {panel === "why" && step.clause && <div className="why-panel"><p><strong>How your contract settles a dispute:</strong></p><DisputeClause clause={step.clause} /></div>}
      {panel === "date" && step.deadline_id && <ChangeDate deadlineId={step.deadline_id} date={step.due_date!} counted={step.date_changed ? step.why?.due ?? null : null} onDone={() => setPanel("")} />}
      {panel === "record" && <DateForm label={recording.day} initial={today} save="Save" pending={act.isPending} onSave={(day) => void run("dispute-step", { step: recording.step, on_date: day })} />}
      {panel === "objected" && <DateForm label="Objected on" initial={today} save="Save" pending={act.isPending} onSave={(day) => void run("dispute-step", { step: "objected", on_date: day })} />}
      {panel === "settled" && (
        <>
          <p className="small">What did you get in the end? Leave both empty if nothing. Any money is suggested for your next monthly statement.</p>
          <AgreedForm dated pending={act.isPending} save="Save how it ended" onSave={(agreed) => void run("settle", { outcome: "dispute_ended", ...agreed }, "Dispute ended.")} />
        </>
      )}
      {act.isError && <Failed error={act.error} />}
    </NextItem>
  );
}
