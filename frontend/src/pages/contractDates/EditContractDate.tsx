import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { ContractDate, ContractDateState, DueDateMove } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { STARTS } from "./words";

/** The due dates a change will move, shown before it's saved so nothing moves by surprise. */
export function MovesList({ moves }: { moves: DueDateMove[] }) {
  return (
    <div className="notice" role="status">
      <p>{moves.length === 1 ? "This open due date will move:" : `These ${moves.length} open due dates will move:`}</p>
      <ul>
        {moves.map((move) => (
          <li key={move.deadline_id}>
            {move.event_title}, {move.action}: {move.from ? formatDate(move.from) : "no date"} → {move.to ? formatDate(move.to) : "no date"}
          </li>
        ))}
      </ul>
      <p className="quiet small">Completed due dates, and dates someone changed by hand, stay as they are.</p>
    </div>
  );
}

/** A manager's own values for one rule. Only pickers and number boxes, so nothing typed goes to the AI. */
export function EditContractDate({ date, onDone }: { date: ContractDate; onDone: () => void }) {
  const project = useProject();
  const canTarget = date.can_target !== false;
  const [state, setState] = useState<ContractDateState>(date.state ?? date.suggested?.state ?? "period");
  const [days, setDays] = useState(String(date.period_days ?? date.suggested?.period_days ?? ""));
  const [basis, setBasis] = useState(date.day_basis);
  const [start, setStart] = useState(date.counted_from);
  const [moves, setMoves] = useState<DueDateMove[] | null>(null);
  const values = { state, period_days: state === "period" || (canTarget && days) ? Number(days) : null, day_basis: basis, counted_from: start };
  const path = projectPath(project.id, `contract-dates/${date.rule}/`);
  const preview = useProjectMutation(project.id, () => sendJson<{ moves: DueDateMove[] }>(`${path}?preview=1`, "PATCH", values));
  const save = useProjectMutation(project.id, () => sendJson(path, "PATCH", values));
  const valid = (state !== "period" && !days) || (Number(days) > 0 && Number(days) <= 3650);

  const submit = () => {
    if (moves !== null) return save.mutate(undefined, { onSuccess: onDone });
    preview.mutate(undefined, {
      onSuccess: (result) => (result.moves.length ? setMoves(result.moves) : save.mutate(undefined, { onSuccess: onDone })),
    });
  };

  return (
    <div className="stack" aria-label={`Edit ${date.label}`}>
      <div className="row">
        <label className="field">
          What the contract says
          <select value={state} onChange={(event) => { setState(event.target.value as ContractDateState); setDays(""); setMoves(null); }}>
            <option value="period">A fixed period</option>
            <option value="no_fixed_period">No fixed period</option>
            <option value="not_found">Not found in the contract</option>
          </select>
        </label>
        {(state === "period" || canTarget) && (
          <>
            <label className="field mini-field">
              {state === "period" ? "Days" : "Your own target, in days (optional)"}
              <input type="number" min={1} max={3650} value={days} onChange={(event) => { setDays(event.target.value); setMoves(null); }} />
            </label>
            <label className="field">
              Counted in
              <select value={basis} onChange={(event) => { setBasis(event.target.value as typeof basis); setMoves(null); }}>
                <option value="calendar">Calendar days</option>
                <option value="working">Working days</option>
              </select>
            </label>
            <label className="field">
              Counted from
              <select value={start} onChange={(event) => setStart(event.target.value)}>
                {Object.entries(STARTS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
          </>
        )}
      </div>
      <p className="quiet small">
        {state === "period" ? "Only choose this if the contract gives the number. Due dates are counted from it, and can be late."
          : canTarget ? "A target is only your own reminder. It brings things up on Today, and never says late."
          : "Read the clause before you act. Threadline won't count a date the contract doesn't give."}
      </p>
      {moves !== null && <MovesList moves={moves} />}
      {(preview.isError || save.isError) && <Failed error={preview.error ?? save.error} />}
      <div className="row">
        <button type="button" className="btn btn-primary" disabled={!valid || preview.isPending || save.isPending} onClick={submit}>
          {moves !== null ? "Save and move these dates" : "Save"}
        </button>
        <button type="button" className="btn btn-quiet" onClick={onDone}>Cancel</button>
      </div>
    </div>
  );
}
