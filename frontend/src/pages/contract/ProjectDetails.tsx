import { useState } from "react";
import { projectPath, useMembers, useNotes, useProjectMutation } from "../../api/queries";
import type { Project } from "../../api/types";
import { HoldButton } from "../../app/HoldButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";
import { AiChecks } from "../AiChecks";
import { AiFeedback } from "../AiFeedback";
import { DeleteProject } from "../DeleteProject";
import { NoteGroup } from "../NoteGroup";

function Details({ project }: { project: Project }) {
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

/** Contract → Project details: everything about this project that isn't the contract itself. */
export function ProjectDetails() {
  const project = useProject();
  const notes = useNotes(project.id).data ?? [];
  return (
    <div className="settings">
      <Details project={project} />
      {project.can_manage && <Members project={project} />}
      <section className="panel" aria-label="Contract statements">
        <h2>Contract statements</h2>
        <p className="quiet small">Facts about this project the contract doesn't say. Everyone on it can see them, and the chatbot reads them with every question.</p>
        <NoteGroup type="contract_statement" label="Contract statements, shared with this project" notes={notes.filter((note) => note.note_type === "contract_statement")} projectId={project.id} />
      </section>
      <AiFeedback projectId={project.id} />
      <AiChecks projectId={project.id} />
      {project.can_manage && <DeleteProject project={project} />}
    </div>
  );
}
