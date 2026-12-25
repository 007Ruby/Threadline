import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useFinishMicrosoft } from "../auth/session";
import { PRODUCT_NAME } from "../brand";
import { LoadingButton } from "../app/LoadingButton";
import { api } from "../lib/api";
import { AccountField } from "./landing/AccountFields";
import { AccountPage } from "./landing/AccountPage";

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
      <AccountPage>
        <div className="tl-form">
          <h1>This Microsoft sign-in has expired.</h1>
          <Link className="tl-link" to="/sign-in">Sign in again</Link>
        </div>
      </AccountPage>
    );
  }
  const { name, email, needs_company: needsCompany } = pending.data;
  return (
    <AccountPage>
      <form
        className="tl-form"
        onSubmit={(event) => {
          event.preventDefault();
          finish.mutate({ username, company_name: company }, { onSuccess: () => navigate("/") });
        }}
      >
        <h1>Welcome, {name || email}</h1>
        <p>Choose the username colleagues will use to add you to projects.</p>
        <AccountField label="Username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value.toLowerCase())} />
        {needsCompany ? (
          <AccountField label="Company name" value={company} onChange={(event) => setCompany(event.target.value)} />
        ) : (
          <p>You’ll join your organisation’s company in {PRODUCT_NAME}. You’ll see a project once someone adds you to it.</p>
        )}
        {finish.isError && <p className="notice" role="alert">{finish.error.message}</p>}
        <LoadingButton type="submit" className="tl-btn tl-btn-light" pending={finish.isPending} disabled={!username || (needsCompany && !company.trim())}>
          Continue
        </LoadingButton>
      </form>
    </AccountPage>
  );
}
