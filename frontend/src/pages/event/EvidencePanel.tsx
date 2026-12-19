import { projectPath, useProjectMutation } from "../../api/queries";
import type { EvidenceCheck, EvidenceNeed, EvidenceNudge } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";

const STATUS: Record<EvidenceNeed["status"], { label: string; tag: string }> = {
  missing: { label: "Missing", tag: "tag tag-danger" },
  partial: { label: "Partly on file", tag: "tag tag-warn" },
  on_file: { label: "On file", tag: "tag tag-ok" },
};
// Gaps first, so what still needs chasing is at the top.
const ORDER: EvidenceNeed["status"][] = ["missing", "partial", "on_file"];

/** What a claim on this event needs under the contract, and what's already on file. */
/** A hint only you see: one of your private records may fill a gap the shared check found. */
function Nudge({ nudge, onShowRecord }: { nudge: EvidenceNudge; onShowRecord: (id: string) => void }) {
  const project = useProject();
  const share = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `items/${nudge.item_id}/privacy/`), "POST", { private: false }));
  const dismiss = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `nudges/${nudge.id}/dismiss/`), "POST"));
  return (
    <div className="nudge" role="note">
      <p className="small">
        <strong>Only you see this.</strong> The evidence check says “{nudge.need}” isn't covered. Your private record{" "}
        <button type="button" className="linklike" onClick={() => onShowRecord(nudge.item_id)}>{nudge.item_title}</button> may cover it.
      </p>
      <div className="row">
        <LoadingButton type="button" className="btn btn-primary" pending={share.isPending} onClick={() => share.mutate(undefined)}>Share it with the project</LoadingButton>
        <button type="button" className="btn btn-quiet" onClick={() => dismiss.mutate(undefined)}>Not now</button>
      </div>
      {(share.isError || dismiss.isError) && <Failed error={(share.error ?? dismiss.error) as Error} />}
    </div>
  );
}

export function EvidencePanel({ eventId, check, nudges = [], readOnly, onShowRecord }: {
  eventId: string; check: EvidenceCheck | null; nudges?: EvidenceNudge[]; readOnly: boolean; onShowRecord: (id: string) => void;
}) {
  const project = useProject();
  const run = useProjectMutation(project.id, () => sendJson<EvidenceCheck>(projectPath(project.id, `events/${eventId}/evidence-check/`), "POST"));
  const needs = [...(check?.needs ?? [])].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
  const gaps = needs.filter((need) => need.status !== "on_file").length;

  return (
    <section className="evidence" aria-label="Evidence">
      <div className="fact-head">
        <div>
          <h2>Evidence</h2>
          <p className="quiet small">
            {check
              ? `${gaps ? `${gaps} ${gaps === 1 ? "gap" : "gaps"}` : "No gaps"} · checked ${new Date(check.checked_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`
              : "Not checked yet. The check compares this event's records with what the contract asks a claim to include."}
          </p>
        </div>
        {!readOnly && (
          <LoadingButton type="button" className="btn" pending={run.isPending} onClick={() => run.mutate(undefined)}>
            {check ? "Check again" : "Check evidence"}
          </LoadingButton>
        )}
      </div>
      {run.isError && <Failed error={run.error} />}
      {!readOnly && nudges.map((nudge) => <Nudge key={nudge.id} nudge={nudge} onShowRecord={onShowRecord} />)}
      {check?.summary && <p className="evidence-summary">{check.summary}</p>}
      {needs.length > 0 && (
        <ul className="facts">
          {needs.map((need) => (
            <li key={need.need} className={`fact evidence-${need.status}`}>
              <div className="fact-main">
                <span className={STATUS[need.status].tag}>{STATUS[need.status].label}</span>
                <span className="fact-label">{need.need}</span>
              </div>
              {need.why && <p className="small">{need.why}</p>}
              {(need.records.length > 0 || need.clause) && (
                <div className="fact-main small quiet">
                  {need.records.map((record) => (
                    <button key={record.id} type="button" className="linklike small" onClick={() => onShowRecord(record.id)}>{record.title}</button>
                  ))}
                  {need.clause && <span>Required by {need.clause}</span>}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
