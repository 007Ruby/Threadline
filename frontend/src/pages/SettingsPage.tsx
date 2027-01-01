import { useNotes } from "../api/queries";
import type { Project } from "../api/types";
import { useAnyProject } from "../app/ProjectContext";
import { CompanyDomains } from "./CompanyDomains";
import { DeletedProjects } from "./DeleteProject";
import { EmailForwarding } from "./EmailForwarding";
import { MicrosoftConnect } from "./MicrosoftConnect";
import { NoteGroup } from "./NoteGroup";

function Preferences({ project }: { project: Project }) {
  const notes = useNotes(project.id).data ?? [];
  return (
    <section className="panel" aria-label="Chatbot preferences">
      <h2>Chatbot preferences</h2>
      <p className="quiet small">How you like answers written. The chatbot follows these in all your projects, and only for you.</p>
      <NoteGroup type="preference" label="Preferences, private to you" notes={notes.filter((note) => note.note_type === "preference")} projectId={project.id} />
    </section>
  );
}

/** Your account and your company. Nothing here changes with the project; a project's own details are under Contract. */
export function SettingsPage() {
  // Saved through whichever project is open, and the same from any of them. There's none to use before the first one.
  const project = useAnyProject();
  return (
    <div className="settings page">
      <div>
        <h1>Settings</h1>
        <p className="quiet">For you and your company, the same in every project.</p>
      </div>
      <MicrosoftConnect />
      {project && <EmailForwarding projectId={project.id} />}
      {project && <Preferences project={project} />}
      <CompanyDomains />
      <DeletedProjects />
    </div>
  );
}
