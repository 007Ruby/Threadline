import { createContext, useState, type ReactNode } from "react";
import type { TermName } from "./terms";

interface Mention { name: TermName; spot: HTMLElement; show: (first: boolean) => void }

/** Every place a term appears on one page, so only the first gets a question mark. */
class Mentions {
  private all = new Set<Mention>();

  add(mention: Mention) {
    this.all.add(mention);
    this.choose(mention.name);
    return () => {
      this.all.delete(mention);
      this.choose(mention.name);
    };
  }

  // Worked out again each time, as parts of a page arrive in any order.
  private choose(name: TermName) {
    const same = [...this.all].filter((mention) => mention.name === name);
    same.sort((a, b) => (a.spot.compareDocumentPosition(b.spot) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
    same.forEach((mention, index) => mention.show(index === 0));
  }
}

export const TermsOnPage = createContext<Mentions | null>(null);

/** Goes around a page's content. Without it, as in a test of one part, every term is explained. */
export function ExplainOnce({ children }: { children: ReactNode }) {
  const [mentions] = useState(() => new Mentions());
  return <TermsOnPage.Provider value={mentions}>{children}</TermsOnPage.Provider>;
}
