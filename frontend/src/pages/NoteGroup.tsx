import { useState } from "react";
import { projectPath, useProjectMutation } from "../api/queries";
import type { Note } from "../api/types";
import { HoldButton } from "../app/HoldButton";
import { Failed } from "../app/Status";
import { sendJson } from "../lib/api";

/** One kind of chatbot note: a box to add one, and the ones there already. */
export function NoteGroup({ type, label, notes, projectId }: { type: Note["note_type"]; label: string; notes: Note[]; projectId: string }) {
  const [text, setText] = useState("");
  const add = useProjectMutation(projectId, () =>
    sendJson(projectPath(projectId, "notes/"), "POST", { note_type: type, text: text.trim() }),
  );
  const remove = useProjectMutation(projectId, (noteId: string) => sendJson(projectPath(projectId, `notes/${noteId}/`), "DELETE"));
  return (
    <div className="stack">
      <label className="field">
        {label}
        <textarea rows={3} value={text} onChange={(event) => setText(event.target.value)} />
      </label>
      <div><button type="button" className="btn" disabled={!text.trim()} onClick={() => add.mutate(undefined, { onSuccess: () => setText("") })}>Add to {label.split(",")[0]?.toLowerCase()}</button></div>
      {(add.isError || remove.isError) && <Failed error={add.error ?? remove.error} />}
      <ul className="member-list">
        {notes.map((note) => (
          <li key={note.id} className="row">
            <span className="doc-name prewrap">{note.text}</span>
            <HoldButton label={`delete note: ${note.text}`} onConfirm={() => remove.mutate(note.id)}>Delete</HoldButton>
          </li>
        ))}
      </ul>
    </div>
  );
}
