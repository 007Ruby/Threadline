import { useRef, useState } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { ContractCheck } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { api, sendJson } from "../../lib/api";

/** Choose the contract file. It's read straight away, and nothing uses it until it's been checked. */
export function UploadButton({ label, main = false, amendment = false, eventId = null }: { label: string; main?: boolean; amendment?: boolean; eventId?: string | null }) {
  const project = useProject();
  const input = useRef<HTMLInputElement>(null);
  const upload = useProjectMutation(project.id, (file: File) => {
    const form = new FormData();
    form.set("file", file);
    if (amendment) form.set("kind", "amendment");
    if (amendment && eventId) form.set("event_id", eventId);
    return api<ContractCheck>(projectPath(project.id, "contract/upload/"), { method: "POST", body: form });
  });
  return (
    <>
      <input ref={input} type="file" hidden aria-label={amendment ? "Amendment file" : "Contract file"} accept=".pdf,.docx" onChange={(event) => {
        const file = event.target.files?.[0];
        if (file) upload.mutate(file);
        event.target.value = ""; // So the same file can be tried again.
      }} />
      <LoadingButton type="button" className={main ? "btn btn-primary" : "btn"} pending={upload.isPending} onClick={() => input.current?.click()}>{label}</LoadingButton>
      {upload.isError && <Failed error={upload.error} />}
    </>
  );
}

const count = (n: number, one: string) => `${n.toLocaleString("en")} ${n === 1 ? one : `${one}s`}`;

/** What was read from the file. A manager looks it over, then uses it or removes it. */
export function CheckUpload({ check }: { check: ContractCheck }) {
  const project = useProject();
  const toast = useToast();
  const [signed, setSigned] = useState(false);
  const [on, setOn] = useState("");
  const decide = useProjectMutation(project.id, (action: "use" | "discard") =>
    sendJson(projectPath(project.id, `contract/uploads/${check.id}/${action}/`), "POST", check.amendment && action === "use" ? { signed, signed_on: on } : {}));
  const choose = (action: "use" | "discard", message: string) => decide.mutateAsync(action).then(() => toast({ message }), () => undefined);
  return (
    <section className="whats-next" aria-labelledby="check-contract">
      <h2 id="check-contract">Check what was read from {check.file}</h2>
      <p>
        {[check.pages && count(check.pages, "page"), count(check.clauses, "numbered clause"), count(check.words, "word")].filter(Boolean).join(", ")}.{" "}
        {check.amendment ? "It'll sit beside the contract, which stays as it was signed. Any new times in it are suggested for a manager to accept." : check.replaces ? "It'll replace the contract you're using now. Dates someone already accepted stay until a manager accepts a change." : "Once you use it, Threadline reads its dates and suggests them for you to accept."}
      </p>
      {check.warnings.length > 0 && <ul className="check-warnings">{check.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
      <div className="stack">
        {check.parts.map((part) => (
          <details key={part.name}>
            <summary><strong>{part.name}</strong> <span className="quiet small">{count(part.sections, "section")}</span></summary>
            <ul className="small">{part.first.map((heading, index) => <li key={index}>{heading}</li>)}</ul>
          </details>
        ))}
      </div>
      <p className="small quiet">Compare this with your own copy. If something is missing, remove it and upload a better copy.</p>
      {check.amendment && (
        <div className="next-form">
          <label className="field">Signed on<input type="date" value={on} onChange={(event) => setOn(event.target.value)} /></label>
          <label className="row"><input type="checkbox" checked={signed} onChange={(event) => setSigned(event.target.checked)} /> Both sides have signed it</label>
        </div>
      )}
      <div className="next-actions">
        <button type="button" className="btn btn-primary" disabled={decide.isPending || (check.amendment && (!signed || !on))} onClick={() => void choose("use", check.amendment ? "Amendment added. Its dates are being read." : "Contract added. Its dates are being read.")}>{check.amendment ? "Add this amendment" : "Use this contract"}</button>
        <button type="button" className="btn btn-quiet" disabled={decide.isPending} onClick={() => void choose("discard", "Upload removed.")}>Remove it</button>
      </div>
      {decide.isError && <Failed error={decide.error} />}
    </section>
  );
}
