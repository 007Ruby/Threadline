import { useState } from "react";
import { projectPath } from "../../api/queries";
import type { AttachmentFile, Item } from "../../api/types";
import { useProject } from "../../app/ProjectContext";

const SOURCE_NOTE: Record<AttachmentFile["text_source"], string> = {
  text: "",
  ocr: "Read from a scan by the AI. Check figures against the original.",
  mixed: "Some pages were read from a scan by the AI. Check figures against the original.",
  none: "No text could be read from this file.",
  unsupported: "This type of file isn't read.",
  too_large: "Too large to read.",
};

function size(bytes: number) {
  return bytes >= 1_000_000 ? `${(bytes / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1000))} KB`;
}

/** An email's attachments: each downloads as it arrived, and the text read from it can be opened in place. */
export function Attachments({ item }: { item: Item }) {
  const project = useProject();
  const [open, setOpen] = useState<string | null>(null);
  const files = item.files ?? [];
  // Older emails only kept file names.
  if (files.length === 0) {
    const names = item.email?.attachments ?? [];
    if (names.length === 0) return null;
    return (
      <p className="attachments">
        <span className="quiet small">Attachments</span>
        {names.map((name) => <span key={name} className="chip">{name}</span>)}
      </p>
    );
  }
  const shown = files.find((file) => file.id === open);
  return (
    <div className="attachment-block">
      <p className="attachments">
        <span className="quiet small">Attachments</span>
        {files.map((file) => (
          <span key={file.id} className="chip attachment-chip">
            <a href={projectPath(project.id, `items/${item.id}/attachments/${file.id}/`)} download={file.filename}>
              {file.filename} <span className="quiet">{size(file.size)}</span>
            </a>
            {file.text && (
              <button type="button" aria-expanded={open === file.id} onClick={() => setOpen(open === file.id ? null : file.id)}>
                {open === file.id ? "Hide text" : "Read"}
              </button>
            )}
          </span>
        ))}
      </p>
      {shown && (
        <section className="attachment-text" aria-label={`Text of ${shown.filename}`}>
          {SOURCE_NOTE[shown.text_source] && <p className="small attachment-note">{SOURCE_NOTE[shown.text_source]}</p>}
          <p className="prewrap small">{shown.text}{shown.truncated ? "\n…" : ""}</p>
        </section>
      )}
      {files.filter((file) => !file.text && SOURCE_NOTE[file.text_source]).map((file) => (
        <p key={file.id} className="quiet small">{file.filename}: {SOURCE_NOTE[file.text_source]}</p>
      ))}
    </div>
  );
}
