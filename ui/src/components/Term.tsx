import { useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

// Plain definitions for the few statistics words the console uses. Shown on hover or keyboard focus.
export const GLOSSARY = {
  chance: {
    term: "Chance to beat control",
    text: "Flagsmith's estimate of how likely this variant is to be truly better than control, given the data so far. GAVEL ships only at 95% or more.",
  },
  lift: {
    term: "Lift",
    text: "How much better or worse the variant converts than control, as a percentage of control's rate.",
  },
  interval: {
    term: "95% interval",
    text: "The range the true lift very likely sits in. A wide range means the data is still uncertain, even when the chance to win is high.",
  },
  srm: {
    term: "Sample ratio mismatch (SRM)",
    text: "Flagsmith checks whether users really landed in each variant in the configured proportions. A p-value below 0.001 means the split is broken (lost events, a bug, a bot), so every other number is untrustworthy.",
  },
  quarantine: {
    term: "Quarantined users",
    text: "Users who saw more than one variant. Flagsmith leaves them out of every arm. Many of them means the experiment is contaminated.",
  },
  floor: {
    term: "Data floor",
    text: "The minimum before results mean anything: 50 users per variant (Flagsmith's documented floor) and 5 conversions.",
  },
  refresh: {
    term: "Refresh",
    text: "Flagsmith computes experiment results only when asked, at most once every 5 minutes per experiment. GAVEL asks on that schedule.",
  },
} as const;

export type TermKey = keyof typeof GLOSSARY;

export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  const [pos, setPos] = useState<{ x: number; y: number; below: boolean } | null>(null);
  const ref = useRef<HTMLSpanElement>(null);
  const id = useId();
  const g = GLOSSARY[k];
  const show = () => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const below = r.top < 160;
    setPos({ x: Math.min(Math.max(r.left + r.width / 2, 170), window.innerWidth - 170), y: below ? r.bottom + 8 : r.top - 8, below });
  };
  return (
    <>
      <span
        ref={ref}
        className="term"
        tabIndex={0}
        aria-describedby={pos ? id : undefined}
        onMouseEnter={show}
        onMouseLeave={() => setPos(null)}
        onFocus={show}
        onBlur={() => setPos(null)}
      >
        {children ?? g.term}
      </span>
      {pos &&
        createPortal(
          <div id={id} role="tooltip" className={`term-tip ${pos.below ? "below" : ""}`} style={{ left: pos.x, top: pos.y }}>
            <strong>{g.term}</strong>
            <span>{g.text}</span>
          </div>,
          document.body,
        )}
    </>
  );
}
