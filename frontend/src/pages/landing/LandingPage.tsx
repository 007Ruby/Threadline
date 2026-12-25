import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { PRODUCT_NAME } from "../../brand";
import { InboxIcons } from "./InboxIcons";
import { ScrollThread } from "./ScrollThread";
import { SignUpForm } from "./SignUpForm";
import "./landing.css";

const DRAFTS = ["Emails", "RFIs", "Notices", "Claims"];

/** What signed-out visitors see at "/". The /sign-up address opens the same page at its form. */
export function LandingPage({ atSignUp = false }: { atSignUp?: boolean }) {
  const page = useRef<HTMLDivElement>(null);
  const signUp = useRef<HTMLElement>(null);
  useEffect(() => {
    if (atSignUp) signUp.current?.scrollIntoView?.();
  }, [atSignUp]);
  const goToSignUp = () => {
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    signUp.current?.scrollIntoView?.({ behavior: still ? "auto" : "smooth" });
  };
  return (
    <div className="tl tl-page" ref={page}>
      <ScrollThread page={page} />
      <header className="tl-in tl-header">
        <span className="tl-name">{PRODUCT_NAME}</span>
        <nav aria-label="Account">
          <Link className="tl-btn tl-btn-small tl-btn-line" to="/sign-in">Sign in</Link>
          <button type="button" className="tl-btn tl-btn-small tl-btn-navy" onClick={goToSignUp}>Sign up</button>
        </nav>
      </header>
      <main>
        <section className="tl-in tl-hero">
          <div className="tl-over">
            {/* "Keep it." is written by the thread, so it's here in words for screen readers. */}
            <h1>Every event<br />leaves a trail.<span className="tl-spoken"> Keep it.</span></h1>
            <div className="tl-keep" data-thread="keep" />
            <p>{PRODUCT_NAME} turns project emails into a record that protects your time and money, from first instruction to final account.</p>
          </div>
          <InboxIcons />
        </section>
        <section className="tl-drafts">
          <div className="tl-in">
            <h2 className="tl-over" data-thread="heading">Draft</h2>
            <ul className="tl-over">
              {DRAFTS.map((name) => <li key={name}><span data-thread="word">{name}</span></li>)}
            </ul>
          </div>
        </section>
        <section className="tl-sign-up" ref={signUp}>
          <SignUpForm />
        </section>
      </main>
    </div>
  );
}
