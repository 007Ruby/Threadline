import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useContractDates, useProjectMutation } from "../../api/queries";
import type { Draft } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { periodWords } from "../contractDates/words";
import { LEGAL_ADVICE } from "../drafting/DraftPage";
import { clauseLink } from "../sources/links";

type Kind = "suspension" | "termination";

// The fixed reasons, all about being paid, matching backend/drafting/instructions.py.
const REASONS: Record<Kind, Record<string, string>> = {
  suspension: {
    late_payment: "The Employer hasn't paid an amount certified on time",
    no_certificate: "The Engineer hasn't issued a payment certificate on time",
    no_financing: "The Employer hasn't shown it can pay",
  },
  termination: {
    late_payment: "The Employer still hasn't paid an amount certified",
  },
};
const LABEL: Record<Kind, string> = { suspension: "Notice of suspension", termination: "Notice of termination" };
const RULE: Record<Kind, string> = { suspension: "suspension_notice", termination: "termination_notice" };

const RIGHT: Record<Kind, string> = { suspension: "suspend work when you haven't been paid on time", termination: "end the contract over non-payment" };

/** When this contract allows the notice, or that it has no such clause. Shown once you pick one, always with a link. */
function InThisContract({ kind, standing }: { kind: Kind; standing: string }) {
  const project = useProject();
  const dates = useContractDates(project.id);
  const date = dates.data?.dates.find((row) => row.rule === RULE[kind]);
  const confirmed = date?.status === "confirmed" || date?.status === "change_suggested";
  const values = confirmed ? date : date?.suggested;
  const clause = confirmed ? date?.clause : date?.suggested?.clause;
  const typed = confirmed && date?.entered_by_hand && date.state === "period";
  let text = "This contract hasn't been read for this yet.";
  if (typed) text = `${date.confirmed_by} entered ${periodWords(date).replace(" from sending the notice", "' notice")} by hand for when you ${RIGHT[kind]}. Check it against the clause before you send one.`;
  else if (values?.state === "period") text = `Your contract asks for ${periodWords(values).replace(" from sending the notice", "' notice")} before you ${RIGHT[kind]}. The clause can set other conditions first, such as how late the payment must be, so read it before you send one.`;
  else if (values?.state === "not_found") text = "No clause for this was found in your contract.";
  else if (values?.state === "no_fixed_period") text = `Your contract lets you ${RIGHT[kind]}, but gives no fixed notice period. Read the clause for its other conditions.`;
  return (
    <p>
      {standing && <strong>{standing} </strong>}
      {text}{values && !confirmed && " Nobody has accepted this date yet."}{" "}
      {clause?.chunk_id ? <Link to={clauseLink(clause.chunk_id, clause.quote)}>Open {clause.label || "the clause"}</Link> : <Link to="/settings?tab=contract-dates">Open Contract dates</Link>}
    </p>
  );
}

/**
 * Notice of suspension and Notice of termination: always here, never suggested. Pick the reason, then the draft opens.
 * They're about not being paid, so they're only on a payment.
 */
export function WarningNotices({ paymentId, standing = "" }: { paymentId: string; standing?: string }) {
  const project = useProject();
  const navigate = useNavigate();
  const [kind, setKind] = useState<Kind | null>(null);
  const start = useProjectMutation(project.id, (reason: string) =>
    sendJson<Draft>(projectPath(project.id, `payments/${paymentId}/drafts/`), "POST", { kind, reason }),
  );
  return (
    <div className="stack">
      <div className="write-row">
        <span className="quiet">If you aren't paid</span>
        {(["suspension", "termination"] as Kind[]).map((option) => (
          <span key={option} className="with-help">
            <button type="button" className="btn btn-quiet" aria-pressed={kind === option} onClick={() => setKind(kind === option ? null : option)}>{LABEL[option]}</button>
            <Term name={option} />
          </span>
        ))}
      </div>
      {kind && (
        <div className="stack soft-panel" role="group" aria-label="Why are you giving this notice?">
          <InThisContract kind={kind} standing={standing} />
          <p><strong>Why are you giving this notice?</strong></p>
          <div className="row">
            {Object.entries(REASONS[kind]).map(([key, label]) => (
              <button key={key} type="button" className="btn" disabled={start.isPending} onClick={() => start.mutate(key, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) })}>{label}</button>
            ))}
          </div>
          <p className="small">{LEGAL_ADVICE}</p>
        </div>
      )}
      {start.isError && <Failed error={start.error} />}
    </div>
  );
}
