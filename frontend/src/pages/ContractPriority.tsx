import { useState } from "react";
import { projectPath, useContract, useProjectMutation } from "../api/queries";
import type { ContractPart } from "../api/types";
import { Failed } from "../app/Status";
import { sendJson } from "../lib/api";

// Ranked parts first, in rank order, then unconfirmed parts in document order.
function initialOrder(parts: ContractPart[]): ContractPart[] {
  return [...parts].sort((a, b) => (a.precedence_rank ?? Infinity) - (b.precedence_rank ?? Infinity));
}

export function ContractPriority({ projectId }: { projectId: string }) {
  const contract = useContract(projectId);
  const [order, setOrder] = useState<ContractPart[] | null>(null);
  const save = useProjectMutation(projectId, (ids: string[]) =>
    sendJson(projectPath(projectId, "contract/order/"), "POST", { part_ids: ids }),
  );
  if (contract.isError) return <Failed error={contract.error} />;
  if (!contract.data) return null;

  const parts = order ?? initialOrder(contract.data.parts);
  const confirmed = contract.data.parts.every((part) => part.precedence_rank !== null);
  const move = (index: number, delta: number) => {
    const next = [...parts];
    const [part] = next.splice(index, 1);
    if (part) next.splice(index + delta, 0, part);
    setOrder(next);
  };

  return (
    <section className="panel" aria-label="Contract file and priority">
      <h2>Contract file and priority</h2>
      {contract.data.documents.length === 0 && <p className="quiet">No contract has been added to this project yet.</p>}
      {contract.data.documents.map((document) => (
        <p key={document.title} className="small">
          {document.title}, version {document.version}: {document.status === "ready" ? "ready" : document.error || document.status}
        </p>
      ))}
      {parts.length > 0 && (
        <>
          <h3>Priority when parts conflict</h3>
          <p className="quiet small">
            {confirmed ? "The first part takes priority. The chatbot follows this order." : "Not confirmed yet. Check the contract's priority clause, then save the order. Until then, the chatbot points out conflicts instead of choosing."}
          </p>
          <ol className="doc-order">
            {parts.map((part, index) => (
              <li key={part.id} className="row">
                <span className="doc-name">{part.name}</span>
                {contract.data.can_manage && (
                  <>
                    <button type="button" className="btn" disabled={index === 0} aria-label={`Move ${part.name} up`} onClick={() => move(index, -1)}>Up</button>
                    <button type="button" className="btn" disabled={index === parts.length - 1} aria-label={`Move ${part.name} down`} onClick={() => move(index, 1)}>Down</button>
                  </>
                )}
              </li>
            ))}
          </ol>
          {contract.data.can_manage && (
            <div>
              <button type="button" className="btn btn-primary" onClick={() => save.mutate(parts.map((part) => part.id), { onSuccess: () => setOrder(null) })}>
                Save priority order
              </button>
            </div>
          )}
          {save.isError && <Failed error={save.error} />}
          {save.isSuccess && <p className="small" role="status">Priority order saved.</p>}
        </>
      )}
    </section>
  );
}
