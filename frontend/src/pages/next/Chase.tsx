import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { Chase, Target } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { useToast } from "../../app/Toast";
import { dayLabel, parseIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { DateForm, option } from "./NextBox";

interface Chased { kind: string; chase?: Chase | null; target?: Target | null; follow_up_item_id?: string | null; reminded?: boolean }
export type ChasePanel = "follow-up" | "remind";

const MISSING: Record<string, string> = { ipc: "the payment certificate", money: "payment" };

/** A short, plain follow-up for when there's no email of yours to reply to. It claims nothing about the contract. */
export function followUpText(step: Chased) {
  const { title, sent_on } = step.chase!;
  return `We refer to “${title}”, sent on ${parseIso(sent_on).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}. We have not yet received ${MISSING[step.kind] ?? "a reply"}.\n\nPlease let us have it, or tell us when we can expect it.`;
}

/** Follow up. It's always there once something has been sent: no deadline has to pass first. */
export function ChaseButton({ step, late, panel, toggle }: { step: Chased; late: boolean; panel: string; toggle: (next: ChasePanel) => void }) {
  if (!step.chase) return null;
  const strong = late || step.reminded ? "btn btn-primary" : "btn";
  const ask = step.kind === "money" && late ? "Ask for overdue payment" : "Write a follow-up";
  return (
    step.follow_up_item_id
      ? <Link className={strong} to={`/?item=${step.follow_up_item_id}`}>{ask}</Link>
      : <button type="button" className={strong} aria-expanded={panel === "follow-up"} onClick={() => toggle("follow-up")}>{ask}</button>
  );
}

/** Remind me, for the list under More. */
export const remindOption = (step: Chased, toggle: (next: ChasePanel) => void) =>
  option(step.chase, step.chase?.remind_on ? "Change reminder" : "Remind me", "Brings this back on Today on a day you choose.", () => toggle("remind"));

/** Dates people chose for themselves, in words that never sound like the contract's. */
export function OwnDates({ step }: { step: Chased }) {
  const target = step.chase?.target ?? step.target;
  const remind = step.chase?.remind_on;
  if (!target && !remind) return null;
  return (
    <p className="small quiet">
      {remind ? `Reminder set for ${dayLabel(remind)}.` : `Your own target: ${dayLabel(target!.on)}, set by ${target!.by}. The contract gives no number of days.`}
    </p>
  );
}

export function CopyMessage({ start }: { start: string }) {
  const toast = useToast();
  const [text, setText] = useState(start);
  return (
    <div className="stack">
      <p className="small quiet">There's no email of yours linked to this, so copy this into a new one.</p>
      <label className="field">Your follow-up<textarea rows={5} value={text} onChange={(event) => setText(event.target.value)} /></label>
      <div><button type="button" className="btn btn-primary" onClick={() => void navigator.clipboard.writeText(text).then(() => toast({ message: "Copied." }), () => toast({ message: "Couldn't copy it. Select the text and copy it by hand." }))}>Copy</button></div>
    </div>
  );
}

/** What following up and Remind me open. */
export function ChasePanels({ step, panel, onDone }: { step: Chased; panel: string; onDone: () => void }) {
  const project = useProject();
  const save = useProjectMutation(project.id, (on: string | null) => sendJson(projectPath(project.id, `sent/${step.chase!.sent_id}/`), "PATCH", { chase_on: on }));
  if (!step.chase) return null;
  if (panel === "follow-up") return <CopyMessage start={followUpText(step)} />;
  if (panel !== "remind") return null;
  return (
    <DateForm label="Bring this up on Today from" initial={step.chase.remind_on ?? ""} save="Save" pending={save.isPending} error={save.error} onSave={(day) => save.mutate(day, { onSuccess: onDone })}>
      {step.chase.remind_on && <button type="button" className="btn btn-quiet" onClick={() => save.mutate(null, { onSuccess: onDone })}>No reminder</button>}
    </DateForm>
  );
}
