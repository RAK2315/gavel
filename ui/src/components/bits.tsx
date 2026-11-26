import type { Experiment, Verdict } from "../api";
import { armColor } from "../charts/colors";
import { fmtTime, VERDICT_LABEL } from "../format";

// Each verdict has a shape as well as a color, so the chip never relies on color alone.
function Glyph({ verdict }: { verdict: Verdict }) {
  const c = `var(--${verdict === "insufficient_data" ? "insufficient" : verdict})`;
  switch (verdict) {
    case "winning":
      return <svg width="10" height="10" aria-hidden><path d="M5 1 L9 9 L1 9 Z" fill={c} /></svg>;
    case "losing":
      return <svg width="10" height="10" aria-hidden><path d="M1 1 L9 1 L5 9 Z" fill={c} /></svg>;
    case "invalid":
      return <svg width="10" height="10" aria-hidden><path d="M5 0.5 L9.5 5 L5 9.5 L0.5 5 Z" fill="none" stroke={c} strokeWidth="1.6" /><path d="M5 3 V5.6 M5 7 V7.4" stroke={c} strokeWidth="1.4" /></svg>;
    case "insufficient_data":
      return <svg width="10" height="10" aria-hidden><circle cx="5" cy="5" r="3.6" fill="none" stroke={c} strokeWidth="1.6" strokeDasharray="2 1.6" /></svg>;
    default:
      return <svg width="10" height="10" aria-hidden><circle cx="5" cy="5" r="3.6" fill="none" stroke={c} strokeWidth="1.6" /></svg>;
  }
}

export function VerdictChip({ verdict, size = "md" }: { verdict: Verdict; size?: "md" | "lg" }) {
  return (
    <span className={`chip chip-${verdict} chip-${size}`}>
      <Glyph verdict={verdict} />
      {VERDICT_LABEL[verdict]}
    </span>
  );
}

export function SourceCaption({ source, asOf }: { source: string; asOf?: string | null }) {
  return (
    <div className="source">
      {source}
      {asOf ? ` · as_of ${fmtTime(asOf)}` : ""}
    </div>
  );
}

export function SimTag() {
  return <span className="sim-tag">Simulated traffic</span>;
}

function treatmentsOf(e: Experiment) {
  return e.variants.filter((v) => !v.is_control).map((v) => v.key);
}

// Identities counted per arm by Flagsmith, plus the quarantined slice, which is excluded from every arm.
export function ExposureBar({ e, arms, excludedIdentities }: { e: Experiment; arms: { key: string; n: number }[]; excludedIdentities: number | null }) {
  const treatments = treatmentsOf(e);
  const excluded = excludedIdentities ?? 0;
  const segments = [...arms.map((a) => ({ key: a.key, n: a.n })), ...(excluded ? [{ key: "quarantined", n: excluded }] : [])];
  return (
    <div className="bar-block">
      <div className="bar" role="img" aria-label="Identities per arm">
        {segments.map((s) => (
          <div
            key={s.key}
            className={`seg ${s.key === "quarantined" ? "seg-quarantine" : ""}`}
            style={{ flexGrow: s.n, background: s.key === "quarantined" ? undefined : armColor(s.key, treatments) }}
            title={`${s.key}: ${s.n}`}
          />
        ))}
      </div>
      <div className="legend">
        {segments.map((s) => (
          <span key={s.key} className="legend-item">
            <span className={`swatch ${s.key === "quarantined" ? "seg-quarantine" : ""}`} style={{ background: s.key === "quarantined" ? undefined : armColor(s.key, treatments) }} />
            {s.key} <span className="mono">{s.n}</span>
          </span>
        ))}
        {!excluded && <span className="legend-item faint">quarantined <span className="mono">0</span></span>}
      </div>
    </div>
  );
}

// What Flagsmith is serving right now. This is the bar that visibly flips when a winner ships.
export function SplitBar({ e }: { e: Experiment }) {
  const treatments = treatmentsOf(e);
  const known = e.variants.every((v) => v.rollout_pct !== null);
  if (!known) return <div className="faint">Rollout not available from Flagsmith.</div>;
  return (
    <div className="bar-block">
      <div className="bar bar-split" role="img" aria-label="Current traffic split">
        {e.variants.map((v) => (
          <div key={v.key} className="seg" style={{ flexGrow: v.rollout_pct ?? 0, flexBasis: 0, background: armColor(v.key, treatments), opacity: v.rollout_pct ? 1 : 0 }} />
        ))}
      </div>
      <div className="legend">
        {e.variants.map((v) => (
          <span key={v.key} className="legend-item">
            <span className="swatch" style={{ background: armColor(v.key, treatments) }} />
            {v.key} <span className="mono">{Math.round(v.rollout_pct ?? 0)}%</span>
            {v.remainder && <span className="faint small"> (remainder)</span>}
          </span>
        ))}
      </div>
    </div>
  );
}

const STAGES = ["created", "running", "decided", "approved", "completed", "final", "cleaned up"] as const;

export function lifecycleStage(e: Experiment): number {
  const p = e.last_proposal;
  if (e.cleanup_pr) return 6;
  if (e.latest?.is_final) return 5;
  if (e.status === "completed") return 4;
  if (p && ["approved", "executing", "executed"].includes(p.status)) return 3;
  if (e.open_proposal_id) return 2;
  return e.status === "running" ? 1 : 0;
}

// GAVEL owns everything after "running". The strip shows how far along that half each experiment is.
export function LifecycleStrip({ e }: { e: Experiment }) {
  const stage = lifecycleStage(e);
  const finalDone = !!e.latest?.is_final;
  return (
    <span className="lifecycle-wrap">
      <ol className="lifecycle" aria-label={`Lifecycle: ${STAGES[stage]}`}>
        {STAGES.map((s, i) => {
          const done = s === "final" ? finalDone : i <= stage;
          return <li key={s} className={`${done ? "done" : ""} ${i >= 2 ? "gavel-half" : ""} ${i === stage ? "current" : ""}`} title={s} />;
        })}
      </ol>
      <span className="stage-label">{STAGES[stage]}</span>
    </span>
  );
}
