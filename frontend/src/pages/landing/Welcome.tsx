import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { PRODUCT_NAME } from "../../brand";
import { NAME_STROKE } from "./strokes";
import "./landing.css";

const WelcomeContext = createContext<() => void>(() => {});

/** Plays the thread writing the product name. Called whenever someone signs in or up. */
export const useWelcome = () => useContext(WelcomeContext);

/** The writing (1.1s), a short pause, then the fade. Matches the timings in landing.css. */
const WELCOME_MS = 1570;

const prefersStillness = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Sits over the whole app, so the first page loads underneath and the thread never adds a wait of its own. */
export function WelcomeProvider({ children }: { children: ReactNode }) {
  const [playing, setPlaying] = useState(false);
  const play = useCallback(() => {
    if (!prefersStillness()) setPlaying(true);
  }, []);
  // A timer, not the animation's own event, so the cover can never be left over the app.
  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => setPlaying(false), WELCOME_MS);
    return () => clearTimeout(timer);
  }, [playing]);
  return (
    <WelcomeContext.Provider value={play}>
      {children}
      {playing && (
        <div className="welcome">
          <svg viewBox="25 0 590 125" role="img" aria-label={PRODUCT_NAME}>
            <path pathLength={1} d={NAME_STROKE} />
            <circle cx="431" cy="50" r="4" />
          </svg>
        </div>
      )}
    </WelcomeContext.Provider>
  );
}
