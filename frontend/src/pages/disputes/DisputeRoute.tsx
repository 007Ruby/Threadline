import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useDisputeRoute, useProjectMutation } from "../../api/queries";
import type { ContractDateClause, DisputeSteps } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { clauseLink } from "../sources/links";
import { RouteEditor } from "./RouteEditor";

/** The contract's own words, with a link to where they are. */
export function DisputeClause({ clause }: { clause: ContractDateClause | null | undefined }) {
  if (!clause) return null;
  const label = clause.label || "The clause";
  return <p className="small quiet">“{clause.quote}” {clause.chunk_id ? <Link to={clauseLink(clause.chunk_id, clause.quote)}>{label}</Link> : label}</p>;
}

const Steps = ({ route }: { route: DisputeSteps }) => <ol className="dispute-steps">{route.labels.map((label) => <li key={label}>{label}</li>)}</ol>;

function useAgree() {
  const project = useProject();
  return useProjectMutation(project.id, () => sendJson(projectPath(project.id, "dispute-route/agree/"), "POST"));
}

/** Asked once, where a dispute first needs it: "Your contract settles a dispute like this. Right?" */
export function DisputeRouteCheck() {
  const project = useProject();
  const found = useDisputeRoute(project.id);
  const agree = useAgree();
  const [editing, setEditing] = useState(false);
  if (!found.data || found.data.status === "confirmed" || found.data.status === "change_suggested") return null;
  const { suggested, can_edit: canEdit } = found.data;
  return (
    <div className="contract-date-check" role="group" aria-label="Check how your contract settles a dispute">
      {suggested ? (
        <>
          <p><strong>Your contract settles a dispute like this. Right?</strong></p>
          <Steps route={suggested} />
          {suggested.reason && <p>{suggested.reason}</p>}
          <DisputeClause clause={suggested.clause} />
        </>
      ) : (
        <p><strong>How does your contract settle a dispute?</strong> Threadline doesn't know yet, and contracts differ. {canEdit ? <>Read its <Link to="/contract">dispute clause</Link>, then add its steps.</> : "Ask a manager to add its steps."}</p>
      )}
      {agree.isError && <Failed error={agree.error} />}
      {editing ? <RouteEditor start={suggested} onDone={() => setEditing(false)} /> : (
        <div className="next-actions">
          {suggested && <button type="button" className="btn btn-primary" disabled={agree.isPending} onClick={() => agree.mutate(undefined)}>Yes</button>}
          {canEdit && <button type="button" className="btn" onClick={() => setEditing(true)}>{suggested ? "Change it" : "Add the steps"}</button>}
        </div>
      )}
    </div>
  );
}

/** Settings → Contract dates: the steps in force, where they come from, and any change the contract suggests. */
export function DisputeRouteSection() {
  const project = useProject();
  const found = useDisputeRoute(project.id);
  const agree = useAgree();
  const [editing, setEditing] = useState(false);
  if (found.isError) return <Failed error={found.error} />;
  if (!found.data) return null;
  const { status, route, suggested, clause, can_edit: canEdit, entered_by_hand: byHand, confirmed_by: by } = found.data;
  const canAgree = status === "to_check" || (status === "change_suggested" && canEdit);
  return (
    <section className="contract-date" aria-label="How a dispute is settled">
      <div className="contract-date-text">
        <div className="next-title"><h3>How a dispute is settled</h3><Term name="dispute" /></div>
        {route && <Steps route={route} />}
        {status === "empty" && <p className="quiet">Not found yet. {canEdit ? "Enter it by hand." : "A manager can enter it."}</p>}
        {status === "change_suggested" && <p><strong>The contract says:</strong></p>}
        {suggested && <Steps route={suggested} />}
        {suggested?.reason && <p className="small quiet">{suggested.reason}</p>}
        <DisputeClause clause={suggested?.clause ?? clause} />
        {by && <p className="small quiet">{byHand ? "Entered" : "Accepted"} by {by}</p>}
        {agree.isError && <Failed error={agree.error} />}
      </div>
      {editing ? <RouteEditor start={route ?? suggested} onDone={() => setEditing(false)} /> : (
        <div className="row">
          {canAgree && <button type="button" className="btn btn-primary" disabled={agree.isPending} onClick={() => agree.mutate(undefined)}>Accept</button>}
          {canEdit && <button type="button" className="btn btn-quiet" onClick={() => setEditing(true)}>{status === "empty" ? "Enter it" : "Edit"}</button>}
        </div>
      )}
    </section>
  );
}
