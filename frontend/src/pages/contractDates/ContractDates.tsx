import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useContractDates, useProjectMutation } from "../../api/queries";
import type { ContractDate, ContractDateClause, DueDateMove } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { clauseLink } from "../sources/SourceDetails";
import { EditContractDate, MovesList } from "./EditContractDate";
import { periodWords } from "./words";

const STATUS_WORDS: Record<ContractDate["status"], string> = {
  confirmed: "Confirmed",
  to_check: "Check this",
  change_suggested: "Change suggested",
  empty: "Not filled in",
};

function ClauseLink({ clause }: { clause: ContractDateClause | null }) {
  if (!clause) return null;
  const words = clause.label || "Clause";
  return clause.chunk_id ? <Link to={clauseLink(clause.chunk_id, clause.quote)}>{words}</Link> : <span>{words}</span>;
}

/** Agree to the AI's reading. Agreeing to a change first shows which due dates will move. */
function AgreeButton({ date }: { date: ContractDate }) {
  const project = useProject();
  const [moves, setMoves] = useState<DueDateMove[] | null>(null);
  const path = projectPath(project.id, `contract-dates/${date.rule}/agree/`);
  const preview = useProjectMutation(project.id, () => sendJson<{ moves: DueDateMove[] }>(`${path}?preview=1`, "POST"));
  const agree = useProjectMutation(project.id, () => sendJson(path, "POST"));
  const start = () => {
    if (date.status !== "change_suggested" || moves !== null) return agree.mutate(undefined);
    preview.mutate(undefined, { onSuccess: (result) => (result.moves.length ? setMoves(result.moves) : agree.mutate(undefined)) });
  };
  return (
    <>
      {moves !== null && <MovesList moves={moves} />}
      {(preview.isError || agree.isError) && <Failed error={preview.error ?? agree.error} />}
      <button type="button" className="btn btn-primary" disabled={preview.isPending || agree.isPending} onClick={start}>
        {moves !== null ? "Agree and move these dates" : "Agree"}
      </button>
    </>
  );
}

function AskButton({ date }: { date: ContractDate }) {
  const project = useProject();
  const ask = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `contract-dates/${date.rule}/ask/`), "POST"));
  if (ask.isSuccess) return <span className="small" role="status">A manager will see this on their Today page.</span>;
  return (
    <>
      {ask.isError && <Failed error={ask.error} />}
      <button type="button" className="btn" onClick={() => ask.mutate(undefined)}>Ask a manager</button>
    </>
  );
}

function Row({ date, canEdit }: { date: ContractDate; canEdit: boolean }) {
  const [editing, setEditing] = useState(false);
  const suggestion = date.suggested;
  const confirmed = date.status === "confirmed" || date.status === "change_suggested";
  const canAgree = suggestion !== null && (date.status === "to_check" || (date.status === "change_suggested" && canEdit));
  return (
    <li className="contract-date" aria-label={date.label}>
      <div className="row">
        <strong>{date.label}</strong>
        <span className={date.status === "confirmed" ? "tag" : "tag tag-attention"}>{STATUS_WORDS[date.status]}</span>
      </div>
      {confirmed && <p>{periodWords(date)}</p>}
      {date.status === "to_check" && suggestion && <p>Threadline read: {periodWords(suggestion)}</p>}
      {date.status === "change_suggested" && suggestion && (
        <p>In use: {periodWords(date)} → The contract now says: {periodWords(suggestion)}</p>
      )}
      {date.status === "empty" && <p className="quiet">Not filled in yet. {canEdit ? "Enter it by hand." : "A manager can enter it."}</p>}
      <p className="small">
        <ClauseLink clause={date.status === "to_check" ? suggestion?.clause ?? null : date.clause ?? suggestion?.clause ?? null} />
        {confirmed && date.confirmed_by && (
          <span className="quiet"> · {date.entered_by_hand ? "Entered" : "Confirmed"} by {date.confirmed_by}</span>
        )}
      </p>
      {date.asked_by && canEdit && <p className="small">{date.asked_by} asked a manager to check this.</p>}
      {editing ? (
        <EditContractDate date={date} onDone={() => setEditing(false)} />
      ) : (
        <div className="row">
          {canAgree && <AgreeButton date={date} />}
          {canEdit && <button type="button" className="btn" onClick={() => setEditing(true)}>Edit</button>}
          {!canEdit && date.status !== "to_check" && <AskButton date={date} />}
        </div>
      )}
    </li>
  );
}

/** Settings → Contract dates: one row per rule, each with its period, starting point, clause and status. */
export function ContractDates() {
  const project = useProject();
  const dates = useContractDates(project.id);
  const check = useProjectMutation(project.id, () => sendJson(projectPath(project.id, "contract-dates/check/"), "POST"));
  if (dates.isPending) return <Loading />;
  if (dates.isError) return <Failed error={dates.error} />;
  const { can_edit: canEdit } = dates.data;
  return (
    <section className="panel" aria-label="Contract dates">
      <h2>Contract dates</h2>
      <p className="quiet small">
        Due dates are worked out from these once someone confirms them. Threadline never fills a gap with a standard-form period.
        {canEdit ? "" : " Only a project manager can edit them, but anyone can agree."}
      </p>
      <ul className="contract-dates">
        {dates.data.dates.map((date) => <Row key={date.rule} date={date} canEdit={canEdit} />)}
      </ul>
      {canEdit && (
        <div className="row">
          <button type="button" className="btn" disabled={check.isPending} onClick={() => check.mutate(undefined)}>Read the contract again</button>
          {check.isSuccess && <span className="small" role="status">Threadline is reading the contract. Suggestions appear here.</span>}
          {check.isError && <Failed error={check.error} />}
        </div>
      )}
    </section>
  );
}
