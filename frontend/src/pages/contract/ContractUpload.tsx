import { useRef } from "react";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { ContractCheck } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { api, sendJson } from "../../lib/api";

/** Choose the contract file. It's read straight away, and nothing uses it until it's been checked. */
export function UploadButton({ label, main = false }: { label: string; main?: boolean }) {
  const project = useProject();
  const input = useRef<HTMLInputElement>(null);
  const upload = useProjectMutation(project.id, (file: File) => {
    const form = new FormData();
    form.set("file", file);
    return api<ContractCheck>(projectPath(project.id, "contract/upload/"), { method: "POST", body: form });
  });
  return (
    <>
      <input ref={input} type="file" hidden aria-label="Contract file" accept=".pdf,.docx" onChange={(event) => {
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
  const decide = useProjectMutation(project.id, (action: "use" | "discard") => sendJson(projectPath(project.id, `contract/uploads/${check.id}/${action}/`), "POST", {}));
  const choose = (action: "use" | "discard", message: string) => decide.mutateAsync(action).then(() => toast({ message }), () => undefined);
  return (
    <section className="whats-next" aria-labelledby="check-contract">
      <h2 id="check-contract">Check what was read from {check.file}</h2>
      <p>
        {[check.pages && count(check.pages, "page"), count(check.clauses, "numbered clause"), count(check.words, "word")].filter(Boolean).join(", ")}.{" "}
        {check.replaces ? "It'll replace the contract you're using now. Dates someone already accepted stay until a manager accepts a change." : "Once you use it, Threadline reads its dates and suggests them for you to accept."}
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
      <p className="small quiet">Compare the parts and first clauses with your own copy. If one is missing, remove this and upload a better copy.</p>
      <div className="next-actions">
        <button type="button" className="btn btn-primary" disabled={decide.isPending} onClick={() => void choose("use", "Contract added. Its dates are being read.")}>Use this contract</button>
        <button type="button" className="btn btn-quiet" disabled={decide.isPending} onClick={() => void choose("discard", "Upload removed.")}>Remove it</button>
      </div>
      {decide.isError && <Failed error={decide.error} />}
    </section>
  );
}
