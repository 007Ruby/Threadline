import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { projectPath, useContractDates, useProjectMutation } from "../../api/queries";
import type { Draft } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { periodWords } from "../contractDates/words";

type Kind = "suspension" | "termination";

// The fixed reasons, matching backend/drafting/instructions.py.
const REASONS: Record<Kind, Record<string, string>> = {
  suspension: {
    late_payment: "The Employer hasn't paid an amount certified on time",
    no_certificate: "The Engineer hasn't issued a payment certificate on time",
    no_financing: "The Employer hasn't shown it can pay",
  },
  termination: {
    late_payment: "The Employer still hasn't paid an amount certified",
    prolonged_suspension: "Work has been suspended for longer than the contract allows",
    employer_default: "The Employer's other serious default under the contract",
  },
};
const LABEL: Record<Kind, string> = { suspension: "Notice of suspension", termination: "Notice of termination" };
const RULE: Record<Kind, string> = { suspension: "suspension_notice", termination: "termination_notice" };

/** The ?: what this contract says about the notice, or that it has no such clause. */
function ContractTip({ kind }: { kind: Kind }) {
  const project = useProject();
  const dates = useContractDates(project.id);
  const [open, setOpen] = useState(false);
  const date = dates.data?.dates.find((row) => row.rule === RULE[kind]);
  let text = "Not confirmed yet. Check it in Settings, Contract dates.";
  if (date && (date.status === "confirmed" || date.status === "change_suggested")) {
    if (date.state === "period") text = `Your contract${date.clause?.label ? ` (${date.clause.label})` : ""} needs notice first: ${periodWords(date)}.`;
    else if (date.state === "not_found") text = "Threadline found no clause for this in your contract.";
    else text = "Your contract has this right but gives no fixed notice period.";
  }
  return (
    <span className="why">
      <button type="button" className="why-button" aria-label={`What the contract says about a ${LABEL[kind].toLowerCase()}`} aria-expanded={open} onClick={() => setOpen(!open)}>?</button>
      {open && <span role="tooltip" className="why-popup small">{text}</span>}
    </span>
  );
}

/**
 * Notice of suspension and Notice of termination: buttons only, never suggested. Pick the reason, then the draft opens.
 * eventFor gives the event to write on, making one first for a payment.
 */
export function WarningNotices({ eventFor }: { eventFor: () => Promise<string> }) {
  const project = useProject();
  const navigate = useNavigate();
  const [kind, setKind] = useState<Kind | null>(null);
  const start = useProjectMutation(project.id, async (reason: string) => {
    const eventId = await eventFor();
    return sendJson<Draft>(projectPath(project.id, `events/${eventId}/drafts/`), "POST", { kind, reason });
  });
  return (
    <div className="stack">
      <div className="row">
        {(["suspension", "termination"] as Kind[]).map((option) => (
          <span key={option} className="row">
            <button type="button" className="btn" aria-pressed={kind === option} onClick={() => setKind(kind === option ? null : option)}>{LABEL[option]}</button>
            <ContractTip kind={option} />
          </span>
        ))}
      </div>
      {kind && (
        <div className="stack" role="group" aria-label="Why are you giving this notice?">
          <p className="small">Why are you giving this notice?</p>
          {Object.entries(REASONS[kind]).map(([key, label]) => (
            <button key={key} type="button" className="btn" onClick={() => start.mutate(key, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) })}>{label}</button>
          ))}
          <p className="small">This can have serious consequences. Get legal advice before sending.</p>
        </div>
      )}
      {start.isError && <Failed error={start.error} />}
    </div>
  );
}
