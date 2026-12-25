import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { PRODUCT_NAME } from "../../brand";
import "./landing.css";

/** The navy page around signing in, with a way back to the landing page. */
export function AccountPage({ children }: { children: ReactNode }) {
  return (
    <div className="tl tl-account">
      <header className="tl-in"><Link className="tl-name" to="/">{PRODUCT_NAME}</Link></header>
      <main>{children}</main>
    </div>
  );
}
