import { Link } from "react-router-dom";
import { projectPath, useContractDates, useProjectMutation } from "../../api/queries";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { clauseLink } from "../sources/links";

/**
 * The small box that asks once, where a contract date is first needed: "Your contract says notices are due within
 * 28 days of becoming aware. Right?" Agreeing saves it to Settings, so it isn't asked again.
 */
export function ContractDateCheck({ rule }: { rule: string }) {
  const project = useProject();
  const dates = useContractDates(project.id);
  const agree = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `contract-dates/${rule}/agree/`), "POST"));
  const ask = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `contract-dates/${rule}/ask/`), "POST"));
  const date = dates.data?.dates.find((candidate) => candidate.rule === rule);
  if (!date || date.status === "confirmed" || date.status === "change_suggested") return null;
  const canEdit = dates.data?.can_edit ?? false;
  // A reading someone has to check first is settled in Settings, beside the clauses.
  const suggestion = date.suggested?.check ? null : date.suggested;
  const clause = suggestion?.clause?.chunk_id && <Link to={clauseLink(suggestion.clause.chunk_id, suggestion.clause.quote)}>See clause</Link>;
  const settings = <Link to="/settings?tab=contract-dates">Contract dates</Link>;
  return (
    <div className="contract-date-check" role="group" aria-label={`Check the ${date.label.toLowerCase()} period`}>
      {suggestion?.question ? (
        <p>{suggestion.question} Right? {clause}</p>
      ) : suggestion?.state === "no_fixed_period" ? (
        <p><strong>{date.label}:</strong> your contract gives no number of days for this. Right? {clause}</p>
      ) : suggestion?.state === "not_found" ? (
        <p><strong>{date.label}:</strong> Threadline couldn't find a time for this in your contract. Right?</p>
      ) : (
        date.suggested?.check ? <p><strong>{date.label}:</strong> {date.suggested.check.why} Check it in {settings}.</p> :
        <p><strong>{date.label}:</strong> Threadline doesn't know how long your contract gives for this yet. {canEdit ? <>Enter it in {settings}.</> : "Ask a manager to enter it."}</p>
      )}
      {(agree.isError || ask.isError) && <Failed error={agree.error ?? ask.error} />}
      {ask.isSuccess && <p className="small" role="status">A manager will see this on their Today page.</p>}
      <div className="row">
        {suggestion && <button type="button" className="btn btn-primary" onClick={() => agree.mutate(undefined)}>Yes</button>}
        {canEdit ? (
          suggestion && <Link className="btn" to="/settings?tab=contract-dates">Change it</Link>
        ) : (
          !ask.isSuccess && <button type="button" className="btn" onClick={() => ask.mutate(undefined)}>Ask a manager</button>
        )}
      </div>
    </div>
  );
}
