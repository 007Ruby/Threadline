import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { projectPath, useMembers, useNotes, useProjectMutation } from "../api/queries";
import type { Note, Project } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { Failed } from "../app/Status";
import { sendJson } from "../lib/api";
import { AiFeedback } from "./AiFeedback";
import { CompanyDomains } from "./CompanyDomains";
import { MicrosoftConnect } from "./MicrosoftConnect";
import { ContractPriority } from "./ContractPriority";
import { EmailForwarding } from "./EmailForwarding";
import { HoldButton } from "../app/HoldButton";
import { Segmented } from "../app/Segmented";
import { ContractDates } from "./contractDates/ContractDates";

function ProjectDetails({ project }: { project: Project }) {
  const [fields, setFields] = useState({
    name: project.name,
    employer_name: project.employer_name,
    contractor_name: project.contractor_name,
    engineer_name: project.engineer_name,
  });
  const [references, setReferences] = useState((project.mail_references ?? []).join(", "));
  // Codes are typed comma separated and saved as a list.
  const codes = references.split(",").map((code) => code.trim()).filter(Boolean);
  const [currency, setCurrency] = useState(project.currency ?? "AED");
  const save = useProjectMutation(project.id, () => sendJson(projectPath(project.id), "PATCH", { ...fields, mail_references: codes, currency }));
  const input = (key: keyof typeof fields, label: string) => (
    <label className="field">
      {label}
      <input
        value={fields[key]}
        disabled={!project.can_manage}
        onChange={(event) => setFields((current) => ({ ...current, [key]: event.target.value }))}
      />
    </label>
  );
  return (
    <section className="panel" aria-label="Project details">
      <h2>Project details</h2>
      {input("name", "Project name")}
      {input("employer_name", "Employer")}
      {input("contractor_name", "Contractor")}
      {input("engineer_name", "Engineer")}
      <label className="field">
        Project references in emails
        <input value={references} disabled={!project.can_manage} placeholder="For example RG-2025, SAMA/BC/014" onChange={(event) => setReferences(event.target.value)} />
      </label>
      <p className="quiet small">A new email quoting one of these goes to this project, for everyone who connects their mailbox.</p>
      <label className="field">
        Currency for payments
        <select value={currency} disabled={!project.can_manage} onChange={(event) => setCurrency(event.target.value)}>
          {["AED", "SAR", "QAR", "OMR", "USD", "EUR", "GBP"].map((code) => <option key={code} value={code}>{code}</option>)}
        </select>
      </label>
      {save.isError && <Failed error={save.error} />}
      {save.isSuccess && <p className="small" role="status">Details saved.</p>}
      {project.can_manage && (
        <div><button type="button" className="btn btn-primary" disabled={!fields.name.trim()} onClick={() => save.mutate(undefined)}>Save details</button></div>
      )}
    </section>
  );
}

function Members({ project }: { project: Project }) {
  const members = useMembers(project.id);
  const [username, setUsername] = useState("");
  const [role, setRole] = useState("member");
  const add = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, "members/"), "POST", { username: username.trim(), role }),
  );
  const remove = useProjectMutation(project.id, (membershipId: string) =>
    sendJson(projectPath(project.id, `members/${membershipId}/`), "DELETE"),
  );
  return (
    <section className="panel" aria-label="Project members">
      <h2>Project members</h2>
      {members.isError && <Failed error={members.error} />}
      <ul className="member-list">
        {members.data?.map((member) => (
          <li key={member.id} className="row">
            <span className="doc-name">{member.username} ({member.role})</span>
            <HoldButton label={`remove ${member.username}`} onConfirm={() => remove.mutate(member.id)}>Remove</HoldButton>
          </li>
        ))}
      </ul>
      {remove.isError && <Failed error={remove.error} />}
      <div className="row">
        <label className="field">
          Username to add
          <input value={username} onChange={(event) => setUsername(event.target.value)} />
        </label>
        <label className="field">
          Role
          <select value={role} onChange={(event) => setRole(event.target.value)}>
            <option value="member">Member</option>
            <option value="manager">Manager</option>
          </select>
        </label>
        <button
          type="button"
          className="btn"
          disabled={!username.trim()}
          onClick={() => add.mutate(undefined, { onSuccess: () => setUsername("") })}
        >
          Add member
        </button>
      </div>
      {add.isError && <Failed error={add.error} />}
      <p className="quiet small">Ask the person for their username. They need to have created an account first.</p>
    </section>
  );
}

function NoteGroup({ type, label, notes, projectId }: { type: Note["note_type"]; label: string; notes: Note[]; projectId: string }) {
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

type Tab = "project" | "contract-dates";

export function SettingsPage() {
  const project = useProject();
  const notes = useNotes(project.id).data ?? [];
  // The tab is in the address, so the small contract date box can link straight to it.
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get("tab") === "contract-dates" ? "contract-dates" : "project";
  return (
    <div className="settings page">
      <h1>Settings</h1>
      <Segmented<Tab>
        kind="tabs"
        label="Settings sections"
        value={tab}
        onChange={(next) => setParams(next === "project" ? {} : { tab: next })}
        options={[{ id: "project", label: "Project" }, { id: "contract-dates", label: "Contract dates" }]}
      />
      {tab === "contract-dates" ? (
        <ContractDates />
      ) : (
        <>
          <ProjectDetails project={project} />
          {project.can_manage && <Members project={project} />}
          <EmailForwarding projectId={project.id} />
          <CompanyDomains />
          <MicrosoftConnect />
          <ContractPriority projectId={project.id} />
          <section className="panel" aria-label="Chatbot notes">
            <h2>Chatbot notes</h2>
            <NoteGroup type="preference" label="Preferences, private to you" notes={notes.filter((note) => note.note_type === "preference")} projectId={project.id} />
            <NoteGroup type="contract_statement" label="Contract statements, shared with this project" notes={notes.filter((note) => note.note_type === "contract_statement")} projectId={project.id} />
            <p className="quiet small">The chatbot reads your preferences and everyone's contract statements with every question.</p>
          </section>
          <AiFeedback projectId={project.id} />
          <section className="panel" aria-label="Not available yet">
            <h2>Coming later</h2>
            <div className="row">
              <button type="button" className="btn" disabled>Upload contract (not available yet)</button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
