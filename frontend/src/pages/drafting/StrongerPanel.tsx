import { Link } from "react-router-dom";
import type { Draft } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { Failed } from "../../app/Status";

/** "What would make this stronger": neutral suggestions of things worth adding. */
export function StrongerPanel({ draft, ask }: { draft: Draft; ask: { mutate: () => void; isPending: boolean; error: unknown } }) {
  const items = draft.stronger.items;
  const stale = items && draft.stronger.version !== draft.latest;
  return (
    <section className={draft.status === "writing" ? "panel is-locked" : "panel"} aria-label="What would make this stronger">
      <div className="row">
        <h2>What would make this stronger</h2>
        <LoadingButton type="button" className="btn push-right" pending={ask.isPending} disabled={draft.status === "writing" || !draft.version} onClick={() => ask.mutate()}>
          {items ? "Ask again" : "Suggest additions"}
        </LoadingButton>
      </div>
      {Boolean(ask.error) && <Failed error={ask.error} />}
      {stale && <p className="quiet small">These suggestions were for an earlier version.</p>}
      {items?.length === 0 && <p className="quiet small">Nothing to add stood out.</p>}
      {items && items.length > 0 && (
        <ul className="stack suggestions">
          {items.map((item, index) => (
            <li key={index}>
              <p>{item.text}</p>
              <p className="quiet small">
                {item.why}
                {item.clause && <> <Link to={`/contract?chunk=${item.clause.chunk_id}`}>{item.clause.label}</Link></>}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
