import { useState } from "react";
import type { Draft } from "../../api/types";
import { projectPath } from "../../api/queries";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { api, downloadFile } from "../../lib/api";
import { useApproval } from "./ApprovalDialog";

interface Manifest {
  appendices: { letter: string; title: string; item_id: string; separate: { id: string; filename: string }[] }[];
}

/**
 * Download claim (or RFI): the latest published version, as a PDF whose citations jump to the cited page, or as a
 * Word file with the same text. Files that can't become pages download one by one.
 */
export function DownloadClaim({ publicationId, kind }: { publicationId: string; kind: Exclude<Draft["kind"], "response"> }) {
  const project = useProject();
  const [busy, setBusy] = useState<"pdf" | "docx" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const label = kind === "rfi" ? "RFI" : kind;
  const path = (suffix: string) => projectPath(project.id, `published/${publicationId}/download/${suffix}`);

  // The server asks for approval first when the claim uses internal content; the popup then retries.
  const approval = useApproval(projectPath(project.id, `published/${publicationId}/approval/`), true);
  const download = async (type: "pdf" | "docx") => {
    setBusy(type);
    setError(null);
    try {
      await approval.run(() => saveFile(type));
    } catch (failure) {
      setError(failure);
    } finally {
      setBusy(null);
    }
  };
  const saveFile = async (type: "pdf" | "docx") => {
    try {
      await downloadFile(path(`?type=${type}`), `${label}.${type}`, "GET");
      // After the PDF, list what it couldn't include, so nothing is missed.
      if (type === "pdf") setManifest(await api<Manifest>(path("manifest/")));
    } finally {
      setBusy(null);
    }
  };
  const separate = (manifest?.appendices ?? []).flatMap((a) => a.separate.map((file) => ({ ...file, letter: a.letter, item_id: a.item_id })));
  return (
    <div className="stack">
      <div className="row">
        <LoadingButton type="button" className="btn btn-primary" pending={busy === "pdf"} disabled={busy !== null} onClick={() => void download("pdf")}>
          Download {label}
        </LoadingButton>
        <LoadingButton type="button" className="btn" pending={busy === "docx"} disabled={busy !== null} onClick={() => void download("docx")}>
          Word file
        </LoadingButton>
      </div>
      <p className="quiet small">The latest published version. The emails it cites and any files you picked are its appendices; the Word file has the same text.</p>
      {Boolean(error) && <Failed error={error} />}
      {approval.dialog}
      {separate.length > 0 && (
        <section className="stack" aria-label="Provided separately">
          <p className="small">These files can't be shown as pages, so they're listed in the appendix index. Download them to send with it:</p>
          <ul className="member-list">
            {separate.map((file) => (
              <li key={file.id} className="row small">
                <span className="tag">Appendix {file.letter}</span>
                <button
                  type="button"
                  className="linklike"
                  onClick={() => void downloadFile(projectPath(project.id, `items/${file.item_id}/attachments/${file.id}/`), file.filename, "GET").catch(setError)}
                >
                  {file.filename}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
