import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useFinishMicrosoft } from "../auth/session";
import { PRODUCT_NAME } from "../brand";
import { LoadingButton } from "../app/LoadingButton";
import { api } from "../lib/api";

interface Pending {
  name: string;
  email: string;
  needs_company: boolean;
}

/**
 * A first Microsoft sign-in: the person chooses a username, because colleagues add people to projects by username.
 * The first person from an organisation, or anyone with a personal account, also names their company.
 */
export function MicrosoftFinishPage() {
  const navigate = useNavigate();
  const pending = useQuery({ queryKey: ["microsoft-pending"], queryFn: () => api<Pending>("/api/auth/microsoft/pending/"), retry: false });
  const finish = useFinishMicrosoft();
  const [username, setUsername] = useState("");
  const [company, setCompany] = useState("");
  if (pending.isPending) return null;
  if (pending.isError) {
    return (
      <main className="signin">
        <div className="signin-card">
          <h1>{PRODUCT_NAME}</h1>
          <p>This Microsoft sign-in has expired.</p>
          <Link to="/sign-in">Sign in again</Link>
        </div>
      </main>
    );
  }
  const { name, email, needs_company: needsCompany } = pending.data;
  return (
    <main className="signin">
      <form
        className="signin-card"
        onSubmit={(event) => {
          event.preventDefault();
          finish.mutate({ username, company_name: company }, { onSuccess: () => navigate("/") });
        }}
      >
        <h1>Welcome, {name || email}</h1>
        <p className="small quiet">Choose the username colleagues will use to add you to projects.</p>
        <label className="field">
          Username
          <input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value.toLowerCase())} />
        </label>
        {needsCompany ? (
          <label className="field">
            Company name
            <input value={company} onChange={(event) => setCompany(event.target.value)} />
          </label>
        ) : (
          <p className="small">You’ll join your organisation’s company in {PRODUCT_NAME}. You’ll see a project once someone adds you to it.</p>
        )}
        {finish.isError && <p className="notice" role="alert">{finish.error.message}</p>}
        <LoadingButton type="submit" className="btn btn-primary" pending={finish.isPending} disabled={!username || (needsCompany && !company.trim())}>
          Continue
        </LoadingButton>
      </form>
    </main>
  );
}
