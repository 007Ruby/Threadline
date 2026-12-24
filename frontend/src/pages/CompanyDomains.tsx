import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCompanyDomains } from "../api/queries";
import type { CompanyDomains as Domains } from "../api/types";
import { Failed } from "../app/Status";
import { api } from "../lib/api";

const URL = "/api/auth/company/domains/";

function DomainsForm({ data }: { data: Domains }) {
  const queryClient = useQueryClient();
  // Start from the saved list, or the suggestion when nothing is saved yet.
  const [text, setText] = useState((data.domains.length ? data.domains : data.suggested).join(", "));
  const save = useMutation({
    mutationFn: () =>
      api<Domains>(URL, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ domains: text.split(/[\s,]+/).filter(Boolean) }),
      }),
    onSuccess: (saved) => queryClient.setQueryData(["company-domains"], saved),
  });
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <label className="field">
        Domains, separated by commas
        <input value={text} disabled={!data.can_edit} onChange={(event) => setText(event.target.value)} />
      </label>
      {data.domains.length === 0 && data.suggested.length > 0 && (
        <p className="quiet small">Suggested from your team's email addresses. Save to confirm them.</p>
      )}
      {data.can_edit ? (
        <div><button type="submit" className="btn">Save domains</button></div>
      ) : (
        <p className="quiet small">Only company administrators can change these.</p>
      )}
      {save.isError && <Failed error={save.error} />}
      {save.isSuccess && <p className="small" role="status">Domains saved.</p>}
    </form>
  );
}

/** The company's own email domains. Threadline uses them to tell which emails stayed inside the company. */
export function CompanyDomains() {
  const domains = useCompanyDomains();
  return (
    <section className="panel" aria-label="Company email domains">
      <h2>Company email domains</h2>
      <p className="quiet small">
        Threadline uses these, with your team’s own addresses, to tell which emails stayed inside your company.
        Public providers such as gmail.com can’t be added. Before you download or copy anything that uses content which
        stayed inside the company, Threadline asks you to approve it.
      </p>
      {domains.isError && <Failed error={domains.error} />}
      {domains.data && <DomainsForm data={domains.data} />}
    </section>
  );
}
