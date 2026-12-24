import { useState } from "react";
import type { InternalApproval } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { ApiError, sendJson } from "../../lib/api";

export const APPROVAL_QUESTION = "These facts come from internal emails or notes. Do you approve using them here?";

interface Props {
  approval: InternalApproval;
  path: string;  // Where the answer is sent.
  showFiles: boolean;  // Files only matter for downloads, where they can become appendices.
  onClose: () => void;
  onApproved: () => void;
}

/** Asks before internal content leaves Threadline. Unticking a fact rejects it, so the author redrafts first. */
function ApprovalDialog({ approval, path, showFiles, onClose, onApproved }: Props) {
  const toast = useToast();
  const [facts, setFacts] = useState(() => approval.facts.map((f) => f.key));
  const [files, setFiles] = useState(() => approval.appendix_files);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const toggle = (list: string[], set: (next: string[]) => void, id: string, on: boolean) => set(on ? [...list, id] : list.filter((x) => x !== id));
  const unticked = approval.facts.length - facts.length;

  const submit = async () => {
    setPending(true);
    setError(null);
    try {
      const answer = await sendJson<InternalApproval>(path, "POST", { facts, files });
      if (answer.rejected?.length) {
        toast({ message: `Rejected ${answer.rejected.length} fact${answer.rejected.length === 1 ? "" : "s"}. Redraft before you download or copy.` });
        onClose();
      } else {
        onApproved();
      }
    } catch (failure) {
      setError(failure);
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="modal-backdrop">
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="approval-title" onKeyDown={(event) => event.key === "Escape" && onClose()}>
        <h2 id="approval-title">{APPROVAL_QUESTION}</h2>
        <ul className="stack warning-list" aria-label="Internal facts">
          {approval.facts.map((fact) => (
            <li key={fact.key}>
              <label className="row approval-item">
                <input type="checkbox" checked={facts.includes(fact.key)} onChange={(event) => toggle(facts, setFacts, fact.key, event.target.checked)} />
                <span>
                  {fact.statement}
                  <span className="quiet small"> from {fact.record}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
        {showFiles && approval.files.length > 0 && (
          <section className="stack" aria-label="Files on internal records">
            <h3>Use any of these files as appendices?</h3>
            <ul className="stack warning-list">
              {approval.files.map((file) => (
                <li key={file.id}>
                  <label className="row">
                    <input type="checkbox" checked={files.includes(file.id)} onChange={(event) => toggle(files, setFiles, file.id, event.target.checked)} />
                    <span>{file.filename}<span className="quiet small"> from {file.record}</span></span>
                  </label>
                </li>
              ))}
            </ul>
          </section>
        )}
        <p className="small">
          {unticked > 0
            ? "Unticked facts will be rejected, so you’ll redraft before downloading or copying."
            : "Approved facts appear without a citation, and the internal records themselves are never attached."}
        </p>
        {Boolean(error) && <Failed error={error} />}
        <div className="row">
          <LoadingButton autoFocus type="button" className="btn btn-primary" pending={pending} onClick={() => void submit()}>
            {unticked > 0 ? `Reject ${unticked} and close` : "Approve"}
          </LoadingButton>
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
        </div>
      </div>
    </div>
  );
}

/**
 * Runs an action that may need approval (a download or a copy). When the server answers 409 with an approval, it
 * shows the popup, and once approved runs the action again.
 */
export function useApproval(path: string, showFiles: boolean) {
  const [open, setOpen] = useState<{ approval: InternalApproval; retry: () => Promise<unknown> } | null>(null);
  const run = async (action: () => Promise<unknown>) => {
    try {
      await action();
    } catch (failure) {
      const approval = failure instanceof ApiError && failure.status === 409 ? (failure.data?.approval as InternalApproval | undefined) : undefined;
      if (!approval) throw failure;
      setOpen({ approval, retry: action });
    }
  };
  const dialog = open && (
    <ApprovalDialog
      approval={open.approval}
      path={path}
      showFiles={showFiles}
      onClose={() => setOpen(null)}
      onApproved={() => {
        const retry = open.retry;
        setOpen(null);
        void retry();
      }}
    />
  );
  return { run, dialog };
}
