import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { NextStep } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { daysUntil, dueWords, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { AgreedForm } from "../event/AgreedForm";
import { Term } from "../glossary/Term";
import { ChaseButtons, ChasePanels, OwnDates, type ChasePanel } from "../next/Chase";
import { ChangeDate, NextItem, WhyDue } from "../next/NextBox";

type Panel = "" | ChasePanel | "why" | "date" | "mark" | "ended";
const ENDINGS = [
  { id: "dispute_settled", label: "We settled it" }, { id: "dispute_won", label: "We won" },
  { id: "dispute_lost", label: "We lost" }, { id: "dispute_dropped", label: "We dropped it" },
] as const;

function MarkForm({ pending, onSave }: { pending: boolean; onSave: (body: { on_date: string; note: string }) => void }) {
  const [on, setOn] = useState(toIso(new Date()));
  const [note, setNote] = useState("");
  return (
    <form className="next-form" aria-label="Mark as in dispute" onSubmit={(event) => { event.preventDefault(); onSave({ on_date: on, note }); }}>
      <label className="field">In dispute since<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
      <label className="field">Note, if you want one<input value={note} maxLength={1000} placeholder="Such as who your lawyer is" onChange={(event) => setNote(event.target.value)} /></label>
      <button type="submit" className="btn btn-primary" disabled={pending || !on}>Mark as in dispute</button>
    </form>
  );
}

/** A rejected claim, and the quiet state after it. Threadline keeps the records and doesn't follow what happens inside a dispute. */
export function DisputeStep({ step }: { step: NextStep }) {
  const project = useProject();
  const toast = useToast();
  const [panel, setPanel] = useState<Panel>("");
  const [ending, setEnding] = useState("");
  const act = useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) => sendJson(projectPath(project.id, `issues/${step.issue_id}/${action}/`), "POST", body ?? {}));
  const toggle = (next: Panel) => setPanel(panel === next ? "" : next);
  // Awaited rather than passed as onSuccess: a finished step leaves the page, and its onSuccess would go with it.
  const run = (action: string, body: unknown, done: string, undo = "reopen") => act.mutateAsync({ action, body }).then(() => {
    setPanel("");
    toast({ message: done, onAction: () => act.mutate({ action: undo }) });
  }, () => undefined);
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const rejected = step.kind === "rejected";
  const actions = rejected ? (
    <>
      <button type="button" className="btn" disabled={act.isPending} onClick={() => void run("settle", { outcome: "rejection_accepted" }, "Rejection accepted.")}>Accept it</button>
      <ChaseButtons step={step} late={false} panel={panel} toggle={toggle} />
      <button type="button" className="btn" aria-expanded={panel === "mark"} onClick={() => toggle("mark")}>Mark as in dispute</button>
      {step.why && <button type="button" className="btn btn-quiet" aria-expanded={panel === "why"} onClick={() => toggle("why")}>Why?</button>}
      {step.deadline_id && <button type="button" className="btn btn-quiet" aria-expanded={panel === "date"} onClick={() => toggle("date")}>Change date</button>}
    </>
  ) : (
    <>
      <button type="button" className="btn" aria-expanded={panel === "ended"} onClick={() => toggle("ended")}>It's ended</button>
      <button type="button" className="btn btn-quiet" disabled={act.isPending} onClick={() => void act.mutate({ action: "undispute" })}>It isn't in dispute</button>
    </>
  );
  return (
    <NextItem title={rejected && step.due_date ? `Challenge the rejection, ${dueWords(step.due_date)}` : step.title} text={step.text} late={late} help={<Term name="dispute" />} actions={actions}>
      <OwnDates step={step} />
      <ChasePanels step={step} panel={panel} onDone={() => setPanel("")} />
      {panel === "why" && step.why && <WhyDue why={step.why} deadlineId={step.deadline_id} />}
      {panel === "date" && step.deadline_id && <ChangeDate deadlineId={step.deadline_id} date={step.due_date!} counted={step.date_changed ? step.why?.due ?? null : null} onDone={() => setPanel("")} />}
      {panel === "mark" && <MarkForm pending={act.isPending} onSave={(body) => void run("dispute", body, "Marked as in dispute.", "undispute")} />}
      {panel === "ended" && (
        <div className="next-actions" role="group" aria-label="How did it end?">
          {ENDINGS.map(({ id, label }) => <button key={id} type="button" className="btn" aria-pressed={ending === id} onClick={() => setEnding(id)}>{label}</button>)}
        </div>
      )}
      {panel === "ended" && ending && (
        <>
          <p className="small">What did you get in the end? Leave both empty if nothing. Any money is suggested for your next monthly statement.</p>
          <AgreedForm dated pending={act.isPending} save="Save how it ended" onSave={(agreed) => void run("settle", { outcome: ending, ...agreed }, "Dispute ended.")} />
        </>
      )}
      {act.isError && <Failed error={act.error} />}
    </NextItem>
  );
}
