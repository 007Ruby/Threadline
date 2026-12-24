import { Link } from "react-router-dom";
import type { DraftFact } from "../../api/types";
import { clauseLink, recordLink } from "../sources/SourceDetails";

function SourceLink({ fact }: { fact: DraftFact }) {
  if (fact.record) {
    const to = fact.record.event_id ? recordLink(fact.record.event_id, fact.record.id) : `/?item=${fact.record.id}`;
    return <Link to={to}>{fact.record.title}</Link>;
  }
  if (fact.clause) return <Link to={clauseLink(fact.clause.chunk_id, fact.quote)}>{fact.clause.label}</Link>;
  return <span>Your comment</span>;
}

/** Every fact the draft uses. Facts are accepted unless rejected; a rejection can be undone. */
export function FactList({ facts, onReject, busy, restored = new Set() }: {
  facts: DraftFact[];
  onReject: (key: string, rejected: boolean) => void;
  busy: boolean;
  restored?: Set<string>;  // Restored since this version: the next redraft may use them.
}) {
  if (facts.length === 0) return <p className="quiet small">The draft doesn't rely on any facts yet.</p>;
  return (
    <ol className="fact-list" aria-label="Facts">
      {facts.map((fact) => (
        <li key={fact.key} id={`fact-${fact.key}`} className={fact.rejected ? "fact fact-rejected" : "fact"} tabIndex={-1}>
          <div className="row">
            <span className="fact-key">{fact.key}</span>
            <span className="fact-statement">{fact.statement}</span>
            {fact.source === "comment" && <span className="tag">Unsourced</span>}
          </div>
          <blockquote className="fact-quote">“{fact.quote}”</blockquote>
          {fact.rejected && <p className="quiet small">Rejected. Undo to let the next redraft use it again.</p>}
          {!fact.rejected && restored.has(fact.key) && <p className="quiet small">Restored. Redraft to use it again.</p>}
          <div className="row small">
            <SourceLink fact={fact} />
            <button
              type="button"
              className="btn btn-quiet push-right"
              disabled={busy}
              aria-label={`${fact.rejected ? "Undo rejecting" : "Reject"} ${fact.key}: ${fact.statement}`}
              onClick={() => onReject(fact.key, !fact.rejected)}
            >
              {fact.rejected ? "Undo reject" : "Reject"}
            </button>
          </div>
        </li>
      ))}
    </ol>
  );
}
