import { useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { EventDetail, EventType } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { sendJson } from "../../lib/api";
import { EVENT_TYPES, typeLabel } from "./types";

/** What caused the event, changed in place. Nothing on the event moves, and there's a way back. */
export function TypePicker({ event }: { event: EventDetail }) {
  const project = useProject();
  const toast = useToast();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState(event.type_name ?? "");
  const save = useProjectMutation(project.id, (body: { type: EventType; type_name?: string }) => sendJson(projectPath(project.id, `events/${event.id}/`), "PATCH", body));
  const before = event.type ? { type: event.type, type_name: event.type_name ?? "" } : null;
  const change = (body: { type: EventType; type_name?: string }) => save.mutateAsync(body).then(() => {
    setNaming(false);
    toast({ message: `Now ${typeLabel(body.type, body.type_name)}. Every record is still here.`, ...(before ? { onAction: () => save.mutate(before) } : {}) });
  }, () => undefined);
  return (
    <div className="type-picker">
      <label>Type{" "}
        <select value={naming ? "other" : event.type ?? ""} disabled={save.isPending}
          onChange={(chosen) => (chosen.target.value === "other" ? setNaming(true) : void change({ type: chosen.target.value as EventType }))}>
          {!event.type && <option value="" disabled>Choose what caused it</option>}
          {EVENT_TYPES.map((type) => <option key={type.id} value={type.id}>{type.label}</option>)}
        </select>
      </label>
      {!naming && event.type === "other" && (
        <span>{event.type_name || "Not named"} <button type="button" className="linklike small" onClick={() => setNaming(true)}>Rename</button></span>
      )}
      {naming && (
        <form className="type-name" onSubmit={(sent) => { sent.preventDefault(); void change({ type: "other", type_name: name.trim() }); }}>
          <input autoFocus aria-label="What would you call it?" placeholder="Such as Storm damage" maxLength={60} value={name} onChange={(typed) => setName(typed.target.value)} />
          <button type="submit" className="btn" disabled={!name.trim() || save.isPending}>Save</button>
          <button type="button" className="btn btn-quiet" onClick={() => setNaming(false)}>Cancel</button>
        </form>
      )}
      {save.isError && <Failed error={save.error} />}
    </div>
  );
}
