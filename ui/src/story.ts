// Plain-language reading of each experiment's state. Wording only: every number comes from Flagsmith or the engine.
import type { Check, Experiment } from "./api";
import { countdown, fmtClock, fmtP, fmtPct } from "./format";

export type Group = "decide" | "refused" | "waiting" | "watching" | "done";
export type Actor = "you" | "gavel" | "blocked" | "done";

export const GROUPS: { id: Group; title: string; blurb: string }[] = [
  { id: "decide", title: "Needs your decision", blurb: "GAVEL has a proposal. Nothing changes until a person approves it." },
  { id: "refused", title: "Refused to act", blurb: "The data is broken, so GAVEL will not propose anything." },
  { id: "waiting", title: "Waiting for data", blurb: "Too few users to read the results yet." },
  { id: "watching", title: "Watching", blurb: "Healthy, but no clear winner yet." },
  { id: "done", title: "Done", blurb: "Decided, executed and cleaned up." },
];

export function bestTreatment(e: Experiment): { key: string; chance: number } | null {
  const inf = (e.latest?.inference ?? []).filter((i) => !i.null && i.chance_to_win != null);
  if (!inf.length) return null;
  const b = inf.reduce((a, c) => ((c.chance_to_win as number) > (a.chance_to_win as number) ? c : a));
  return { key: b.key, chance: b.chance_to_win as number };
}

// A failed or blocked run is not "done": it waits for a fresh approval, so it sits with the other decisions.
const executed = (e: Experiment) => e.last_proposal && ["approved", "executing", "executed"].includes(e.last_proposal.status);

export function groupOf(e: Experiment): Group {
  if (e.open_proposal_id) return "decide";
  if (executed(e) || e.status === "completed") return "done";
  if (e.decision.verdict === "invalid") return "refused";
  if (e.decision.verdict === "insufficient_data") return "waiting";
  return "watching";
}

export function decidedCheck(e: Experiment): Check | undefined {
  return e.decision.checks?.find((c) => c.status === "decided");
}

export function rowSummary(e: Experiment): string {
  const p = e.last_proposal;
  const best = bestTreatment(e);
  if (p && executed(e)) {
    if (p.status !== "executed") return "executing the approved calls";
    if (p.recommendation === "ship") return `shipped ${p.winner_key} to everyone`;
    return p.recommendation === "rollback" ? "rolled back to control" : "stopped, control kept";
  }
  if (e.open_proposal_id) {
    if (p?.status === "failed") return "stopped, needs a fresh approval";
    const r = e.decision.recommendation;
    if (r === "ship") return `approve to ship ${e.decision.winner_key}`;
    if (r === "rollback") return "approve to roll back";
    return "approve to stop, keep control";
  }
  switch (e.decision.verdict) {
    case "invalid":
      if (e.decision.fired_rule.id === "srm_unavailable") return best ? `reads ${fmtPct(best.chance)}, split never checked` : "split never checked";
      return best ? `reads ${fmtPct(best.chance)}, but the split is broken` : "the split is broken";
    case "insufficient_data":
      return "not enough users yet";
    default:
      return best ? `best is ${best.key}, no clear winner` : "no clear winner yet";
  }
}

export interface Headline {
  title: string;
  body: string;
  actor: Actor;
  actorLabel: string;
}

export function headline(e: Experiment, nowMs: number, ship = 0.95, rollback = 0.05): Headline {
  const p = e.last_proposal;
  const best = bestTreatment(e);
  const next = countdown(e.next_refresh_at, nowMs);

  if (p && executed(e)) {
    if (p.status !== "executed")
      return { title: "Executing the approved calls.", body: `Approved by ${p.approver}. Each call is verified against Flagsmith before the next one runs.`, actor: "gavel", actorLabel: "GAVEL is acting" };
    const what =
      p.recommendation === "ship" ? `Shipped ${p.winner_key} to every user.` : p.recommendation === "rollback" ? "Rolled back to control." : "Stopped. Control stays for everyone.";
    const fin = e.final_pending_until
      ? ` Flagsmith finalizes the results at ${fmtClock(e.final_pending_until)}, GAVEL's next allowed refresh.`
      : e.latest?.is_final
        ? " Results are final."
        : "";
    const pr = e.cleanup_pr
      ? e.cleanup_pr.url
        ? " A cleanup PR deletes the code for the variants that lost."
        : " A cleanup diff deletes the code for the variants that lost (not pushed: no demo repo is configured)."
      : "";
    return { title: what, body: `Approved by ${p.approver}. The experiment is closed in Flagsmith.${fin}${pr}`, actor: "done", actorLabel: "Done" };
  }

  if (e.open_proposal_id) {
    if (p?.status === "failed") {
      const why = p.stopped_because?.reason ?? p.stopped_because?.message ?? "an error";
      return {
        title: "The approved run stopped. It needs a fresh approval.",
        body: `Approved by ${p.approver}, then stopped: ${why}. GAVEL never retries a write on its own; approving again runs only the steps not yet done.`,
        actor: "you",
        actorLabel: "Your decision",
      };
    }
    const r = e.decision.recommendation;
    if (r === "ship")
      return {
        title: `${e.decision.winner_key} is winning. GAVEL proposes shipping it.`,
        body: `${e.decision.winner_key} has ${fmtPct(best?.chance)} chance to beat control, past the policy's ${fmtPct(ship, 0)}. Nothing changes until you approve the exact calls on the right.`,
        actor: "you",
        actorLabel: "Your decision",
      };
    if (r === "rollback")
      return {
        title: "Every variant is losing. GAVEL proposes rolling back.",
        body: `No variant beats control with more than ${fmtPct(rollback, 0)} chance. Approving sends everyone back to control.`,
        actor: "you",
        actorLabel: "Your decision",
      };
    return {
      title: "No winner within the time limit. GAVEL proposes stopping.",
      body: "The experiment ran past the policy's maximum duration without a clear result. Approving keeps control for everyone and closes the experiment.",
      actor: "you",
      actorLabel: "Your decision",
    };
  }

  const d = e.decision;
  if (d.verdict === "invalid") {
    const body =
      d.fired_rule.id === "srm" && e.latest
        ? `${best ? `${best.key} reads ${fmtPct(best.chance)} chance to win, which looks like a winner. ` : ""}But Flagsmith's own traffic-split check failed (p = ${fmtP(e.latest.srm_p_value)}). When the split is broken, that number cannot be trusted, so GAVEL will not propose anything until someone fixes the data.`
        : `${d.refusal_reason ?? ""} GAVEL will not propose anything until someone fixes the data.`;
    return { title: "GAVEL refuses to act on this experiment.", body, actor: "blocked", actorLabel: "Blocked: fix the data" };
  }
  if (d.verdict === "insufficient_data") {
    const why = decidedCheck(e)?.detail ?? d.refusal_reason ?? "";
    return {
      title: "Too early to call. GAVEL waits for more users.",
      body: `${why} Reading results this early would be guessing. Next check in ${next}.`,
      actor: "gavel",
      actorLabel: "GAVEL is waiting",
    };
  }
  return {
    title: "No clear winner yet. GAVEL keeps watching.",
    body: `${best ? `Best is ${best.key} at ${fmtPct(best.chance)} chance to beat control. ` : ""}The policy ships at ${fmtPct(ship, 0)} or more, and rolls back when every variant is at ${fmtPct(rollback, 0)} or less. Next check in ${next}.`,
    actor: "gavel",
    actorLabel: "GAVEL is watching",
  };
}

export const CHECK_LABEL: Record<string, string> = {
  split: "Users were split as configured",
  quarantine: "Few users saw two variants",
  floors: "Enough users and conversions",
  guardrails: "Guardrail metrics are not getting worse",
  primary: "Clear winner or clear loser",
  duration: "Within the time limit",
};

export const STEP_LABEL: Record<string, (winner: string | null, losers: string[]) => string> = {
  complete: (w) => `Close the experiment and serve ${w ?? "control"} to every user`,
  pr: (_w, losers) => `Open a cleanup PR deleting ${losers.join(" and ")}`,
};
