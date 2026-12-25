import type { InputHTMLAttributes, ReactNode } from "react";
import { microsoftLink, useSignInOptions } from "../../auth/session";

/** A labelled box on the navy pages, with an optional line of help below it. */
export function AccountField({ label, help, ...input }: { label: string; help?: ReactNode } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className="tl-field">
      <label>
        {label}
        <input {...input} />
      </label>
      {help && <p>{help}</p>}
    </div>
  );
}

/** Only shown once Microsoft is set up on the server. New people choose a username after Microsoft sends them back. */
export function MicrosoftButton() {
  const options = useSignInOptions();
  if (!options.data?.microsoft) return null;
  // A full page visit: Microsoft's sign-in can't run inside the app.
  return <a className="tl-btn tl-btn-outline" href={microsoftLink("signin")}>Continue with Microsoft</a>;
}
