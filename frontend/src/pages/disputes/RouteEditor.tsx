import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { DisputeSteps } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";

type Step = DisputeSteps["steps"][number];
const STEPS: Record<Step, string> = { notice: "A written notice of dispute", decision: "Someone decides it", talks: "Talks to settle it", final: "A final decision" };
const DECIDERS = { board: "A dispute board", adjudicator: "An adjudicator", engineer: "The Engineer", other: "Someone else" };
const FINALS = { arbitration: "Arbitration", court: "Court" };

/** The steps this contract sets, in its order. A contract can have any of them, so none is filled in for you. */
export function RouteEditor({ start, onDone }: { start: DisputeSteps | null; onDone: () => void }) {
  const project = useProject();
  const [steps, setSteps] = useState<Step[]>(start?.steps ?? []);
  const [decider, setDecider] = useState(start?.decider || "board");
  const [final, setFinal] = useState(start?.final || "arbitration");
  const save = useProjectMutation(project.id, () => sendJson(projectPath(project.id, "dispute-route/"), "PATCH", { steps, decider, final }));
  const missing = (Object.keys(STEPS) as Step[]).filter((step) => !steps.includes(step));
  // The final decision always comes last.
  const add = (step: Step) => setSteps(step === "final" ? [...steps, step] : [...steps.filter((s) => s !== "final"), step, ...steps.filter((s) => s === "final")]);
  const up = (index: number) => setSteps(steps.map((step, i) => (i === index - 1 ? steps[index]! : i === index ? steps[index - 1]! : step)));
  return (
    <form className="stack" aria-label="The steps in your contract" onSubmit={(event) => { event.preventDefault(); save.mutate(undefined, { onSuccess: onDone }); }}>
      {steps.length === 0 && <p className="quiet">Add each step your contract's dispute clause sets, in order.</p>}
      <ol className="dispute-steps">
        {steps.map((step, index) => (
          <li key={step}>
            <span>{STEPS[step]}</span>
            {step === "decision" && (
              <select aria-label="Who decides it?" value={decider} onChange={(event) => setDecider(event.target.value)}>
                {Object.entries(DECIDERS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            )}
            {step === "final" && (
              <select aria-label="Where is it finally decided?" value={final} onChange={(event) => setFinal(event.target.value)}>
                {Object.entries(FINALS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            )}
            {index > 0 && step !== "final" && <button type="button" className="btn btn-quiet" aria-label={`Move “${STEPS[step]}” up`} onClick={() => up(index)}>Move up</button>}
            <button type="button" className="btn btn-quiet" aria-label={`Remove “${STEPS[step]}”`} onClick={() => setSteps(steps.filter((s) => s !== step))}>Remove</button>
          </li>
        ))}
      </ol>
      {missing.length > 0 && (
        <div className="next-actions" role="group" aria-label="Add a step">
          {missing.map((step) => <button key={step} type="button" className="btn" onClick={() => add(step)}>Add: {STEPS[step].toLowerCase()}</button>)}
        </div>
      )}
      <div className="next-actions">
        <button type="submit" className="btn btn-primary" disabled={!steps.length || save.isPending}>Save</button>
        <button type="button" className="btn btn-quiet" onClick={onDone}>Cancel</button>
      </div>
      {save.isError && <Failed error={save.error} />}
    </form>
  );
}
