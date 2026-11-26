import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Health, type LogRow, type Policy } from "../api";
import { fmtTime } from "../format";
import { SimTag } from "./bits";

export function TopBar({ health, onPolicy }: { health: Health | undefined; onPolicy: () => void }) {
  const dot = (ok: boolean | undefined, label: string, value: string) => (
    <span className="health" title={`${label}: ${value}`}>
      <span className={`dot ${ok === undefined ? "" : ok ? "ok" : "bad"}`} />
      {label} <span className="faint">{value}</span>
    </span>
  );
  return (
    <header className="topbar">
      <span className="wordmark">
        <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
          <rect x="1" y="11" width="12" height="2" rx="1" fill="currentColor" />
          <rect x="3" y="2" width="8" height="5" rx="1" fill="currentColor" />
          <rect x="6" y="7" width="2" height="4" fill="currentColor" />
        </svg>
        gavel
      </span>
      <span className="topbar-sub">on call for Flagsmith experiments</span>
      <span className="faint mono small">env {health?.env_key ?? "n/a"}</span>
      {health?.replay && (
        <span className="replay-tag" title={health.replay.note}>
          Replay of a recorded run, {new Date(health.replay.recorded_at).toLocaleString([], { hour12: false })}: not live
        </span>
      )}
      <span className="spacer" />
      {!health?.replay && dot(health ? health.flagsmith === "ok" : undefined, "Flagsmith", health?.flagsmith ?? "checking")}
      {!health?.replay && dot(health ? health.mcp === "ok" : undefined, "MCP", health?.mcp ?? "checking")}
      {health?.actions && (
        <span
          className={`agent-controls ${health.actions.enabled ? "on" : "off"}`}
          title={`${health.actions.detail}. Read at ${health.actions.read_at} from ${health.actions.source}`}
        >
          Agent controls, from Flagsmith: <b>{health.actions.enabled ? "actions on" : "actions off"}</b>
        </span>
      )}
      <button className="ghost" onClick={onPolicy}>
        Policy
      </button>
      <SimTag />
    </header>
  );
}

const KIND_LABEL: Record<string, string> = {
  proposal_raised: "proposed",
  refusal: "refused",
  superseded: "withdrawn",
  approved: "approved",
  rejected: "rejected",
  intent: "about to call",
  applied: "called",
  verified: "verified",
  reconciled: "reconciled",
  error: "error",
  blocked: "blocked",
  actions_switch: "switch",
  policy_applied: "policy",
};

const REC_WORDS: Record<string, string> = { ship: "ship", rollback: "roll back", stop_inconclusive: "stop and keep control", wait: "wait", investigate: "investigate" };
const STEP_WORDS: Record<string, string> = { complete: "complete", pr: "cleanup PR" };

// One readable sentence per row. The raw payload stays in the database; this is how a person scans it.
function describe(r: LogRow, flags: Record<number, string>): string {
  const p = r.payload as Record<string, unknown>;
  const flag = r.experiment_id ? flags[r.experiment_id] ?? `experiment ${r.experiment_id}` : "";
  const step = STEP_WORDS[String(p.step)] ?? String(p.step);
  switch (r.kind) {
    case "refusal":
      return p.verdict === "invalid"
        ? `Refused to act on ${flag}: the data is invalid (rule ${p.rule}).`
        : `Waiting on ${flag}: not enough data yet (rule ${p.rule}).`;
    case "proposal_raised":
      return `Proposed to ${REC_WORDS[String(p.recommendation)] ?? p.recommendation}${p.winner_key && p.recommendation === "ship" ? ` ${p.winner_key}` : ""} on ${flag} (rule ${p.rule}). Waiting for a person.`;
    case "intent":
      return p.method === "GIT"
        ? `${flag}: about to write the cleanup change`
        : `${flag}: about to ${p.method} ${String(p.path).replace(/^\/api\/v1\/environments\/[^/]+/, ".../env")}`;
    case "applied":
      if (p.branch)
        return p.url
          ? `${flag}: cleanup PR opened, ${p.url}.`
          : `${flag}: cleanup diff for ${p.branch} written to ${p.patch ?? "a patch file"} (no git, not pushed).`;
      return `${flag}: ${step} call returned ${p.status ?? "ok"}${p.note ? `, ${p.note}` : ""}.`;
    case "verified":
      return `${flag}: ${step} ${p.ok ? "confirmed" : "NOT confirmed"} by reading it back from Flagsmith.`;
    case "reconciled":
      return `${flag}: after a restart, found ${step} ${p.found} in Flagsmith, so it was ${p.found === "done" ? "not repeated" : "finished"}.`;
    case "approved":
      return `${r.actor} approved the proposal on ${flag}.`;
    case "rejected":
      return `${r.actor} rejected the proposal on ${flag}.`;
    case "superseded":
      return `${flag}: proposal withdrawn, the reading changed to ${REC_WORDS[String(p.by_recommendation)] ?? p.by_recommendation}.`;
    case "policy_applied":
      return `Stopping policy ${p.previous ? `changed from ${p.previous} to` : "loaded,"} ${p.policy_hash}.`;
    case "error":
      return `${flag}: ${p.message}. Stopped; it needs a fresh approval.`;
    case "blocked":
      return `${flag}: did not run ${step}: ${p.reason}. Stopped; it needs a fresh approval.`;
    case "actions_switch":
      return `GAVEL's actions are ${p.enabled ? "on" : "off"} in Flagsmith (${p.flag}).`;
    default:
      return JSON.stringify(p);
  }
}

export function DecisionLog({ flags }: { flags: Record<number, string> }) {
  const [open, setOpen] = useState(true);
  const log = useQuery({ queryKey: ["log"], queryFn: api.log, refetchInterval: 2000 });
  const rows = [...(log.data ?? [])].reverse();
  return (
    <section className={`log ${open ? "open" : ""}`} aria-label="Decision log">
      <button className="log-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span>Decision log</span>
        <span className="faint">append-only, {log.data?.length ?? 0} rows</span>
        <span className="spacer" />
        <span className="faint">{open ? "Hide" : "Show"}</span>
      </button>
      {open && (
        <ol className="log-rows">
          {rows.length === 0 && <li className="faint">Nothing logged yet. GAVEL logs every refusal, proposal, approval and call.</li>}
          {rows.map((r) => (
            <li key={r.seq} className={`log-row k-${r.kind}`}>
              <span className="mono faint">{String(r.seq).padStart(3, "0")}</span>
              <span className="mono faint">{fmtTime(r.at)}</span>
              <span className={`kind k-${r.kind}`}>{KIND_LABEL[r.kind] ?? r.kind}</span>
              <span className="what">{describe(r, flags)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function SimPanel() {
  const qc = useQueryClient();
  const sim = useQuery({ queryKey: ["sim"], queryFn: api.sim, refetchInterval: 5000 });
  const [last, setLast] = useState<string | null>(null);
  const ff = useMutation({
    mutationFn: (flag: string) => api.fastForward(flag, 400),
    onSuccess: (r, flag) => {
      setLast(`${flag}: sent 400 identities in ${(r.took_ms / 1000).toFixed(1)} s. They count at Flagsmith's next refresh.`);
      qc.invalidateQueries({ queryKey: ["sim"] });
    },
  });
  return (
    <section className="sim" aria-label="Simulated traffic">
      <div className="sim-head">
        <span className="sim-title">Simulated traffic <span className="faint small">identities sent so far</span></span>
        <span className="faint small">Synthetic identities sent through the Flagsmith Python SDK. Not real users. Each +400 sends 400 more; they count at the next refresh.</span>
      </div>
      <div className="sim-rows">
        {sim.data?.scenarios.map((s) => (
          <div key={s.flag} className="sim-row">
            <span className="mono">{s.flag}</span>
            <span className="mono faint">{s.identities_sent}</span>
            <button
              className="ghost sim-btn"
              onClick={() => ff.mutate(s.flag)}
              disabled={ff.isPending}
              aria-label={`Fast-forward ${s.flag} by 400 simulated identities`}
            >
              {ff.isPending && ff.variables === s.flag ? "Sending" : "+400"}
            </button>
          </div>
        ))}
      </div>
      {last && <div className="faint small">{last}</div>}
      {ff.error && <div className="error-text">{(ff.error as Error).message}</div>}
    </section>
  );
}

export function PolicyDrawer({ policy, onClose }: { policy: Policy | undefined; onClose: () => void }) {
  return (
    <div className="drawer-wrap" onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Stopping policy">
        <header className="card-head">
          <h2>Stopping policy</h2>
          <span className="faint mono">compiled {policy?.compiled_hash}</span>
          <button className="ghost" onClick={onClose} autoFocus>
            Close
          </button>
        </header>
        <p className="faint small">Edit policy/policy.md, then run make policy to compile, review the diff and apply. The watch loop only reads the compiled file. No model reads the policy at runtime.</p>
        <div className="policy-cols">
          <pre className="policy-text">{policy?.text}</pre>
          <pre className="policy-json mono">{policy ? JSON.stringify(policy.compiled, null, 2) : ""}</pre>
        </div>
      </aside>
    </div>
  );
}

export function ErrorPanel({ title, message, lastTick }: { title: string; message: string; lastTick?: string | null }) {
  return (
    <section className="error-panel" role="alert">
      <h2>{title}</h2>
      <p>{message}</p>
      <p className="faint">
        Numbers are hidden while this lasts, so nothing stale is shown as current.
        {lastTick ? ` Last watch tick ${fmtTime(lastTick)}.` : ""}
      </p>
    </section>
  );
}
