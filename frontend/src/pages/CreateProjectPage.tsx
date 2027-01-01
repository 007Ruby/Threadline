import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import type { Project } from "../api/types";
import { Failed } from "../app/Status";
import { sendJson } from "../lib/api";
import { DeletedProjects } from "./DeleteProject";

/** When someone is in no project: start one, or bring back one they deleted. */
export function NoProjectPage({ onCreated }: { onCreated: (id: string) => void }) {
  return (
    <div className="stack-wide">
      <CreateProjectPage first onCreated={onCreated} />
      <DeletedProjects />
    </div>
  );
}

/** Names a new project. onCreated runs once it's in the list, so the app can switch to it. */
export function CreateProjectPage({ first = false, onCreated }: { first?: boolean; onCreated: (id: string) => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const create = useMutation({
    mutationFn: async () => {
      const created = await sendJson<Project>("/api/projects/", "POST", { name: name.trim() });
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      return created;
    },
    onSuccess: (created) => onCreated(created.id),
  });
  return (
    <form
      className="panel create-project"
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate();
      }}
    >
      <h1>{first ? "Create your first project" : "New project"}</h1>
      <p className="quiet">
        It starts empty, with its own contract, inbox, events and payments. Only you and the people you add can see it.
      </p>
      <label className="field">
        Project name
        <input value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      {create.isError && <Failed error={create.error} />}
      <div className="row">
        <button type="submit" className="btn btn-primary" disabled={!name.trim() || create.isPending}>Create project</button>
        {!first && <button type="button" className="btn" onClick={() => navigate(-1)}>Cancel</button>}
      </div>
    </form>
  );
}

/** The same form for someone who already has a project, opened from the project list in the menu. */
export function NewProjectPage() {
  return <CreateProjectPage onCreated={useOutletContext<(id: string) => void>()} />;
}
