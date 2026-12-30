import { Term } from "../glossary/Term";
import { TERM_FOR_RULE } from "../glossary/terms";
import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useContractDates, useProjectMutation } from "../../api/queries";
import type { ContractDate, ContractDateClause, ContractReading, DueDateMove } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { clauseLink } from "../sources/links";
import { EditContractDate, MovesList } from "./EditContractDate";
import { periodWords } from "./words";

function ClauseLink({ clause }: { clause: ContractDateClause | null }) {
  if (!clause) return null;
  const words = clause.label || "Clause";
  return clause.chunk_id ? <Link to={clauseLink(clause.chunk_id, clause.quote)}>{words}</Link> : <span>{words}</span>;
}

/** Accept the AI's reading. Accepting a change first shows which due dates will move. */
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
      <button type="button" className={date.suggested?.check ? "btn" : "btn btn-primary"} disabled={preview.isPending || agree.isPending} onClick={start}>
        {moves !== null ? "Accept and move these dates" : date.suggested?.check && date.suggested.state === "not_found" ? "It isn't in the contract" : "Accept"}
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

/** Where a date comes from: the reason, the contract's own words and a link to the clause. */
function Reference({ clause, reason }: { clause: ContractDateClause | null; reason: string | undefined }) {
  if (!clause && !reason) return null;
  return (
    <p className="small quiet">
      {reason && <>{reason} </>}
      {clause?.quote && <>“{clause.quote}” </>}
      <ClauseLink clause={clause} />
    </p>
  );
}

/** What to look at before this one is used: clauses that look close, or a part that outranks the one that was read. */
function ToCheck({ date }: { date: ContractDate }) {
  const project = useProject();
  const pick = useProjectMutation(project.id, (chunkId: string) => sendJson(projectPath(project.id, `contract-dates/${date.rule}/agree/`), "POST", { chunk_id: chunkId }));
  const check = date.suggested!.check!;
  return (
    <div className="stack" role="group" aria-label={`Check ${date.label}`}>
      <p><strong>Check this.</strong> {check.why}</p>
      {check.clauses.map((clause) => (
        <div key={clause.chunk_id}>
          <p className="small">“{clause.quote}” <ClauseLink clause={clause} /></p>
          {clause.days && <button type="button" className="btn" disabled={pick.isPending} onClick={() => pick.mutate(clause.chunk_id!)}>Use {clause.days} {clause.basis === "working" ? "working days" : "days"}</button>}
        </div>
      ))}
      {pick.isError && <Failed error={pick.error} />}
    </div>
  );
}

function Row({ date, canEdit }: { date: ContractDate; canEdit: boolean }) {
  const [editing, setEditing] = useState(false);
  const { suggested, status } = date;
  const term = TERM_FOR_RULE[date.rule];
  const canAgree = suggested !== null && (status === "to_check" || (status === "change_suggested" && canEdit));
  return (
    <li className="contract-date" aria-label={date.label}>
      <div className="contract-date-text">
        <div className="next-title"><h3>{date.label}</h3>{term && <Term name={term} />}</div>
        {(status === "confirmed" || status === "change_suggested") && <p className="contract-date-period">{periodWords(date)}</p>}
        {date.target && <p>Your own target: {date.target.days} {date.target.basis === "working" ? "working days" : "days"} from {date.counted_from_label}, set by {date.target.by}.</p>}
        {status === "to_check" && suggested && <p className="contract-date-period">{periodWords(suggested)}</p>}
        {status === "empty" && <p className="quiet">Not found yet. {canEdit ? "Enter it by hand." : "A manager can enter it."}</p>}
        {status === "change_suggested" && suggested && <p><strong>The contract says {periodWords(suggested)}.</strong></p>}
        <Reference
          clause={status === "to_check" || status === "change_suggested" ? suggested?.clause ?? date.clause : date.clause}
          reason={status === "to_check" || status === "change_suggested" ? suggested?.reason : ""}
        />
        {canAgree && suggested?.check && <ToCheck date={date} />}
        {status !== "to_check" && date.confirmed_by && (
          <p className="small quiet">{date.entered_by_hand ? "Entered" : "Accepted"} by {date.confirmed_by}</p>
        )}
        {date.asked_by && canEdit && <p className="small">{date.asked_by} asked a manager to check this.</p>}
      </div>
      {editing ? (
        <EditContractDate date={date} onDone={() => setEditing(false)} />
      ) : (
        <div className="row">
          {canAgree && <AgreeButton date={date} />}
          {canEdit && <button type="button" className="btn btn-quiet" onClick={() => setEditing(true)}>{status === "empty" ? "Enter it" : "Edit"}</button>}
          {!canEdit && status !== "to_check" && <AskButton date={date} />}
        </div>
      )}
    </li>
  );
}

/** How the last reading went, in words, with the button to read the contract again. */
function Reading({ reading, canEdit }: { reading: ContractReading; canEdit: boolean }) {
  const project = useProject();
  const check = useProjectMutation(project.id, () => sendJson(projectPath(project.id, "contract-dates/check/"), "POST"));
  const words = !reading.has_contract ? "Add a contract to this project and its dates are read for you."
    : reading.state === "reading" ? "Reading the contract. Dates appear below as soon as it's done, usually within a minute."
    : reading.state === "failed" ? "The contract couldn't be read this time. Try again."
    : reading.state === "not_set_up" ? "The AI isn't set up on this server, so dates need entering by hand."
    : reading.read_at ? `Last read on ${formatDate(reading.read_at.slice(0, 10))}.` : "The contract hasn't been read for its dates yet.";
  return (
    <div className="contract-reading">
      <p role="status">{words}</p>
      {canEdit && reading.has_contract && (
        <button type="button" className="btn" disabled={check.isPending || reading.state === "reading"} onClick={() => check.mutate(undefined)}>
          {reading.state === "reading" ? "Reading…" : "Read the contract again"}
        </button>
      )}
      {check.isError && <Failed error={check.error} />}
    </div>
  );
}

/** Settings → Contract dates: suggested dates first, each with why, so accepting is the only step. */
export function ContractDates() {
  const project = useProject();
  const dates = useContractDates(project.id);
  const agreeAll = useProjectMutation(project.id, () => sendJson(projectPath(project.id, "contract-dates/agree-all/"), "POST"));
  if (dates.isPending) return <Loading />;
  if (dates.isError) return <Failed error={dates.error} />;
  const { can_edit: canEdit, reading } = dates.data;
  const waiting = dates.data.dates.filter((date) => date.status === "to_check" || date.status === "change_suggested");
  const suggested = waiting.filter((date) => date.status === "to_check" && !date.suggested?.check).length;
  const rest = dates.data.dates.filter((date) => !waiting.includes(date));
  const list = (rows: ContractDate[]) => (
    <ul className="contract-dates">{rows.map((date) => <Row key={date.rule} date={date} canEdit={canEdit} />)}</ul>
  );
  return (
    <section className="stack-wide" aria-label="Contract dates">
      <p className="quiet">
        Due dates are worked out from these once someone accepts them. A gap is never filled with a standard-form period.
        {canEdit ? "" : " Only a project manager can edit them, but anyone can accept."}
      </p>
      {reading && <Reading reading={reading} canEdit={canEdit} />}
      {waiting.length > 0 && (
        <section className="whats-next" aria-label="Dates to check">
          <div className="section-head">
            <h2>{waiting.length} {waiting.length === 1 ? "date" : "dates"} to check</h2>
            {suggested > 1 && <button type="button" className="btn btn-primary" disabled={agreeAll.isPending} onClick={() => agreeAll.mutate(undefined)}>Accept all {suggested}</button>}
          </div>
          {agreeAll.isError && <Failed error={agreeAll.error} />}
          {list(waiting)}
        </section>
      )}
      {rest.length > 0 && list(rest)}
    </section>
  );
}
