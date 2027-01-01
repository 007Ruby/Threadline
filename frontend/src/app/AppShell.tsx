import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ExplainOnce } from "../pages/glossary/TermsOnPage";
import { useBrief, useEvents, useProjects } from "../api/queries";
import type { Project } from "../api/types";
import { useSession, useSignOut } from "../auth/session";
import { PRODUCT_NAME } from "../brand";
import { NoProjectPage } from "../pages/CreateProjectPage";
import { ProjectProvider } from "./ProjectContext";
import { Failed, Loading } from "./Status";

const STORAGE_KEY = "selected-project";
const NEW_PROJECT = "new";
// Pages about one record. It isn't in another project, so switching goes to Today instead.
const ONE_RECORD = /^\/(events|drafts|published|projects)\/./;

// Remembering the project is only a convenience, so blocked storage must not break the app.
function readSelected(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function saveSelected(id: string) {
  try {
    localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // The choice just won't be remembered.
  }
}

function EnvelopeIcon() {
  return (
    <svg width="18" height="14" viewBox="0 0 18 14" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <rect x="1" y="1" width="16" height="12" />
      <path d="M1 1l8 7 8-7" />
    </svg>
  );
}

/** What's waiting behind each page: emails to sort, and suggestions to review. */
function useWaiting(project: Project | undefined) {
  // With no project yet, nothing is looked up and no counts show.
  const brief = useBrief(project?.id ?? "", project !== undefined);
  const events = useEvents(project?.id ?? "", project !== undefined);
  if (!project) return { toSort: 0, toReview: 0 };
  return {
    toSort: brief.data?.decisions_needed ?? 0,
    toReview: (events.data ?? []).reduce((sum, event) => sum + (event.suggestion_count ?? 0), 0),
  };
}

function Count({ value, label, attention = false }: { value: number; label: string; attention?: boolean }) {
  if (value <= 0) return null;
  return <span className={attention ? "nav-count nav-count-attention" : "nav-count"} title={label}>{value}</span>;
}

export function AppShell() {
  const session = useSession();
  const signOut = useSignOut();
  const projects = useProjects();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [selectedId, setSelectedId] = useState(readSelected);

  const select = (id: string) => {
    saveSelected(id);
    setSelectedId(id);
  };
  const switchTo = (id: string) => {
    if (id === NEW_PROJECT) return navigate("/projects/new");
    select(id);
    if (ONE_RECORD.test(pathname)) navigate("/");
  };
  // A new project starts with its contract, which everything else is worked out from.
  const openNew = (id: string) => {
    select(id);
    navigate("/contract");
  };

  // An administrator also lists projects they aren't in, but records need membership.
  const memberProjects = projects.data?.filter((project) => project.my_role !== null) ?? [];
  const project = memberProjects.find((candidate) => candidate.id === selectedId) ?? memberProjects[0];
  const waiting = useWaiting(project);

  let content = <Loading />;
  if (projects.isError) content = <Failed error={projects.error} />;
  else if (projects.isSuccess && !project && pathname === "/settings") content = <Outlet />;
  else if (projects.isSuccess && !project) content = <NoProjectPage onCreated={openNew} />;
  else if (project) {
    content = (
      <ProjectProvider key={project.id} project={project}>
        <ExplainOnce><Outlet context={openNew} /></ExplainOnce>
      </ProjectProvider>
    );
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">{PRODUCT_NAME}</div>
        {project && (
          <label className="project-select">
            Project
            {/* While the form is open the list says New project, so choosing any project leaves it. */}
            <select value={pathname === "/projects/new" ? NEW_PROJECT : project.id} onChange={(event) => switchTo(event.target.value)}>
              {memberProjects.map((candidate) => <option key={candidate.id} value={candidate.id}>{candidate.name}</option>)}
              <hr />
              <option value={NEW_PROJECT}>New project…</option>
            </select>
          </label>
        )}
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>Today</NavLink>
          <NavLink to="/inbox"><EnvelopeIcon /> Inbox<Count value={waiting.toSort} label="emails to sort" /></NavLink>
          <NavLink to="/events">Events<Count value={waiting.toReview} label="suggestions to review" attention /></NavLink>
          <NavLink to="/payments">Payments</NavLink>
          <NavLink to="/calendar">Calendar</NavLink>
          <NavLink to="/chatbot">Chatbot</NavLink>
          <NavLink to="/contract">Contract</NavLink>
          <NavLink to="/bin">Bin</NavLink>
        </nav>
        {/* Everything above belongs to the open project. Everything here belongs to the person. */}
        <div className="account">
          <nav className="nav" aria-label="Account">
            <NavLink to="/settings">Settings</NavLink>
            {session.data?.is_staff && <NavLink to="/review">Review</NavLink>}
          </nav>
          <div className="account-name">{session.data?.display_name || session.data?.username}</div>
          <div className="account-name">{session.data?.company_name}</div>
          <button type="button" onClick={() => signOut.mutate()}>Sign out</button>
        </div>
      </aside>
      <main className="main">{content}</main>
    </div>
  );
}
