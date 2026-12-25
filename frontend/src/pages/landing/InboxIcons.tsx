/** The kinds of things that arrive in an inbox. The thread runs behind them, tying them together. */
export function InboxIcons() {
  return (
    <div className="tl-icons" data-thread="icons" aria-hidden="true">
      <svg viewBox="0 0 64 64" style={{ left: "14%", top: "56%", rotate: "-8deg" }}>
        <rect x="6" y="14" width="52" height="36" rx="3" />
        <path className="tl-bare" d="M7 17l25 19 25-19" />
      </svg>
      <svg viewBox="0 0 64 64" style={{ left: "40%", top: "17%", rotate: "7deg" }}>
        <path className="tl-tint" d="M14 6h24l12 12v40H14z" />
        <path className="tl-bare" d="M38 6v12h12M22 30h20M22 39h20M22 48h12" />
      </svg>
      <svg viewBox="0 0 64 64" style={{ left: "47%", top: "68%", rotate: "-5deg" }}>
        <rect x="7" y="10" width="50" height="44" rx="3" />
        <circle className="tl-tint" cx="21" cy="24" r="5" />
        <path className="tl-bare" d="M8 48l15-13 9 8 12-14 13 15" />
      </svg>
      <svg viewBox="0 0 64 64" style={{ left: "73%", top: "30%", rotate: "14deg" }}>
        <path className="tl-bare" style={{ strokeWidth: 3.2 }} d="M44 20v24a12 12 0 0 1-24 0V17a8 8 0 0 1 16 0v26a4 4 0 0 1-8 0V22" />
      </svg>
      <svg viewBox="0 0 64 64" style={{ left: "86%", top: "80%", rotate: "6deg" }}>
        <rect x="8" y="12" width="48" height="44" rx="3" />
        <path className="tl-tint" d="M8 25h48V15a3 3 0 0 0-3-3H11a3 3 0 0 0-3 3z" />
        <path className="tl-bare" d="M20 6v11M44 6v11M19 36h6M29 36h6M39 36h6M19 46h6M29 46h6" />
      </svg>
    </div>
  );
}
