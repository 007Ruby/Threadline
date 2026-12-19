import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { Fact } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";

const KINDS: { kind: Fact["kind"]; title: string }[] = [
  { kind: "date", title: "Dates" },
  { kind: "cost", title: "Costs" },
  { kind: "amount", title: "Amounts" },
  { kind: "duration", title: "Durations" },
];

/** Confirmed costs added up per currency, such as "AED 50,400". */
function costTotals(facts: Fact[]) {
  const totals = new Map<string, number>();
  for (const fact of facts) {
    if (fact.kind === "cost" && fact.status === "confirmed" && fact.number !== null) {
      totals.set(fact.currency || "", (totals.get(fact.currency || "") ?? 0) + Number(fact.number));
    }
  }
  return [...totals].map(([currency, total]) => `${currency} ${total.toLocaleString("en-GB", { maximumFractionDigits: 2 })}`.trim());
}

function FactRow({ fact, readOnly, onShowRecord }: { fact: Fact; readOnly: boolean; onShowRecord: (id: string) => void }) {
  const project = useProject();
  const [showQuote, setShowQuote] = useState(false);
  const decide = useProjectMutation(project.id, (status: Fact["status"]) => sendJson(projectPath(project.id, `facts/${fact.id}/`), "POST", { status }));
  return (
    <li className={`fact fact-${fact.status}`}>
      <div className="fact-main">
        <span className="fact-label">{fact.label}</span>
        {fact.private && <span className="tag tag-private" title="From a record only you can see">🔒 Only you</span>}
        <span className="fact-value">{fact.value}</span>
        <button type="button" className="linklike small" onClick={() => onShowRecord(fact.item_id)}>{fact.item_title}</button>
        <button type="button" className="linklike small" aria-expanded={showQuote} onClick={() => setShowQuote(!showQuote)}>
          {showQuote ? "Hide quote" : "Quote"}
        </button>
      </div>
      {showQuote && <blockquote className="fact-quote">“{fact.quote}”</blockquote>}
      {decide.isError && <Failed error={decide.error} />}
      {!readOnly && (
        <div className="fact-actions">
          {fact.status === "suggested" ? (
            <>
              {fact.private ? (
                <span className="small quiet">Share the record to confirm this. Confirmed facts are shared with the project.</span>
              ) : (
                <LoadingButton type="button" className="btn btn-primary" pending={decide.isPending && decide.variables === "confirmed"} onClick={() => decide.mutate("confirmed")}>Confirm</LoadingButton>
              )}
              <button type="button" className="btn btn-quiet" onClick={() => decide.mutate("dismissed")}>Dismiss</button>
            </>
          ) : (
            <>
              <span className={fact.status === "confirmed" ? "tag tag-ok" : "tag"}>{fact.status === "confirmed" ? "Confirmed" : "Dismissed"}</span>
              <button type="button" className="btn btn-quiet" onClick={() => decide.mutate("suggested")}>Undo</button>
            </>
          )}
        </div>
      )}
    </li>
  );
}

/** The dates, costs, amounts and durations found in an event's records. Only confirmed facts are used in drafts. */
export function FactSheet({ eventId, facts, readOnly, onShowRecord }: { eventId: string; facts: Fact[]; readOnly: boolean; onShowRecord: (id: string) => void }) {
  const project = useProject();
  const [showDismissed, setShowDismissed] = useState(false);
  const find = useProjectMutation(project.id, () => sendJson<{ found: number }>(projectPath(project.id, `events/${eventId}/facts/find/`), "POST"));
  const toReview = facts.filter((fact) => fact.status === "suggested").length;
  const dismissed = facts.filter((fact) => fact.status === "dismissed").length;
  const totals = costTotals(facts);
  const visible = facts.filter((fact) => showDismissed || fact.status !== "dismissed");

  return (
    <section className="fact-sheet" aria-label="Fact sheet">
      <div className="fact-head">
        <div>
          <h2>Fact sheet</h2>
          <p className="quiet small">
            {totals.length ? `Confirmed costs ${totals.join(" + ")}` : "No confirmed costs yet"}
            {toReview > 0 && ` · ${toReview} ${toReview === 1 ? "fact" : "facts"} to review`}
          </p>
        </div>
        {!readOnly && (
          <LoadingButton type="button" className="btn" pending={find.isPending} onClick={() => find.mutate(undefined)}>Find facts</LoadingButton>
        )}
      </div>
      {find.data && <p className="small quiet" role="status">{find.data.found ? `Found ${find.data.found} new ${find.data.found === 1 ? "fact" : "facts"}.` : "No new facts found."}</p>}
      {find.isError && <Failed error={find.error} />}
      {facts.length === 0 && <p className="quiet small">No facts yet. They're found as records are filed, or with Find facts.</p>}
      {KINDS.map(({ kind, title }) => {
        const group = visible.filter((fact) => fact.kind === kind);
        if (!group.length) return null;
        return (
          <div key={kind} className="fact-group">
            <h3>{title}</h3>
            <ul className="facts">{group.map((fact) => <FactRow key={fact.id} fact={fact} readOnly={readOnly} onShowRecord={onShowRecord} />)}</ul>
          </div>
        );
      })}
      {dismissed > 0 && (
        <button type="button" className="linklike small" onClick={() => setShowDismissed(!showDismissed)}>
          {showDismissed ? "Hide dismissed facts" : `Show ${dismissed} dismissed`}
        </button>
      )}
    </section>
  );
}
