import type { Experiment } from "../api";
import { countdown, fmtPct } from "../format";
import { bestTreatment, GROUPS, groupOf, rowSummary } from "../story";
import { LifecycleStrip, VerdictChip } from "./bits";

interface Props {
  experiments: Experiment[];
  selected: number | null;
  onSelect: (id: number) => void;
  nowMs: number;
}

// Grouped by what each experiment needs, most urgent first, so the list reads as a to-do list rather than a table.
export function ExperimentList({ experiments, selected, onSelect, nowMs }: Props) {
  return (
    <nav className="list" aria-label="Experiments">
      {GROUPS.map((g) => {
        const items = experiments.filter((e) => groupOf(e) === g.id);
        if (!items.length) return null;
        return (
          <section key={g.id} className={`group group-${g.id}`} aria-label={g.title}>
            <header className="group-head">
              <span className="group-title">
                {g.title} <span className="group-count mono">{items.length}</span>
              </span>
              <span className="group-blurb">{g.blurb}</span>
            </header>
            {items.map((e) => (
              <Row key={e.id} e={e} selected={selected === e.id} onSelect={onSelect} nowMs={nowMs} />
            ))}
          </section>
        );
      })}
    </nav>
  );
}

function Row({ e, selected, onSelect, nowMs }: { e: Experiment; selected: boolean; onSelect: (id: number) => void; nowMs: number }) {
  const best = bestTreatment(e);
  const refreshing = e.status === "running" || e.final_pending_until;
  return (
    <button className={`row ${selected ? "selected" : ""} ${e.open_proposal_id ? "needs-decision" : ""}`} onClick={() => onSelect(e.id)} aria-pressed={selected}>
      <span className="row-line">
        <span className="mono flag">{e.flag}</span>
        {e.open_proposal_id ? <span className="pending-dot" aria-label="awaiting approval" /> : null}
        <span className="spacer" />
        {best ? (
          <span className="row-chance" title={`${best.key}: chance to beat control`}>
            <span className="mono big">{fmtPct(best.chance)}</span>
            <span className="faint small mono"> {best.key}</span>
          </span>
        ) : (
          <span className="faint small">no reading yet</span>
        )}
      </span>
      <span className="row-line">
        <VerdictChip verdict={e.last_proposal?.status === "executed" ? e.last_proposal.verdict : e.decision.verdict} />
        <span className="row-summary">{rowSummary(e)}</span>
      </span>
      <span className="row-line row-foot">
        <LifecycleStrip e={e} />
        <span className="mono small refresh" title="Next time GAVEL is allowed to ask Flagsmith for results">
          {refreshing ? (
            <>
              <span className="faint">next check </span>
              {countdown(e.final_pending_until ?? e.next_refresh_at, nowMs)}
            </>
          ) : (
            <span className="faint">final</span>
          )}
        </span>
      </span>
    </button>
  );
}
