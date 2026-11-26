import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type Experiment } from "../api";
import { fmtClock, fmtPct, fmtSigned, REC_LABEL } from "../format";
import { CHECK_LABEL, STEP_LABEL } from "../story";
import { ExposureBar, SourceCaption, VerdictChip } from "./bits";
import { Term } from "./Term";

const APPROVER_KEY = "gavel.approver";

// The human gate. It shows the exact calls GAVEL will make, and nothing happens until someone named approves.
export function ApprovalCard({ e, onClose }: { e: Experiment; onClose: () => void }) {
  const id = e.open_proposal_id as number;
  const qc = useQueryClient();
  const p = useQuery({ queryKey: ["proposal", id], queryFn: () => api.proposal(id) });
  // Same query key as the top bar, so this reads the cached health, including GAVEL's actions switch.
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 4000, retry: false });
  const actions = health.data?.actions;
  const actionsOff = actions ? !actions.enabled : false;
  const [name, setName] = useState(() => {
    try {
      return localStorage.getItem(APPROVER_KEY) ?? "";
    } catch {
      return "";
    }
  });
  const card = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  const decide = useMutation({
    mutationFn: async (kind: "approve" | "reject"): Promise<unknown> =>
      kind === "approve" ? api.approve(id, name.trim()) : api.reject(id, name.trim()),
    onSuccess: () => {
      try {
        localStorage.setItem(APPROVER_KEY, name.trim());
      } catch {
        /* per-viewer convenience only */
      }
      qc.invalidateQueries();
      onClose();
    },
  });

  useEffect(() => {
    input.current?.focus();
  }, []);

  const onKey = (ev: React.KeyboardEvent) => {
    if (ev.key === "Escape") onClose();
    if (ev.key === "Tab" && card.current) {
      const els = card.current.querySelectorAll<HTMLElement>("input, button:not([disabled])");
      const first = els[0];
      const last = els[els.length - 1];
      if (ev.shiftKey && document.activeElement === first) {
        last.focus();
        ev.preventDefault();
      } else if (!ev.shiftKey && document.activeElement === last) {
        first.focus();
        ev.preventDefault();
      }
    }
  };

  // Everything on the card comes from the proposal's stored evidence: the exact numbers being approved.
  const proposal = p.data;
  const winner = proposal?.winner_key;
  const ev = (field: string) => proposal?.evidence.find((x) => x.field === field)?.value ?? null;
  const chance = winner ? (ev(`chance_to_win.${winner}`) as number | null) : null;
  const lift = winner ? (ev(`lift.${winner}`) as number[] | null) : null;
  const arms = e.variants.map((v) => ({ key: v.key, n: (ev(`n.${v.key}`) as number | null) ?? 0 }));
  const canApprove = name.trim().length > 0 && !decide.isPending && !actionsOff;
  const losers = e.variants.map((v) => v.key).filter((k) => k !== winner);
  const passed = (proposal?.checks ?? []).filter((c) => c.status === "ok");
  const rec = proposal?.recommendation;
  const lede =
    rec === "ship"
      ? `Ship ${winner} to every user, close the experiment, and delete the code for ${losers.join(" and ")}.`
      : rec === "rollback"
        ? "Send every user back to control, close the experiment, and delete the losing variants' code."
        : "Stop the experiment, keep control for every user, and delete the variants' code.";

  return (
    <aside className="dock" role="dialog" aria-labelledby="card-title" onKeyDown={onKey}>
      <div className="card" ref={card}>
        <header className="card-head">
          <div>
            <div className="card-kicker">
              <span className="actor actor-you">Your decision</span>
              <span className="faint small mono">
                proposal #{id}, {e.flag}
              </span>
            </div>
            <h2 id="card-title">
              <VerdictChip verdict={e.decision.verdict} />
              <span>
                Approve: {REC_LABEL[e.decision.recommendation]}
                {e.decision.recommendation === "ship" ? ` ${winner ?? e.decision.winner_key ?? ""}` : ""}?
              </span>
            </h2>
          </div>
          <button className="ghost" onClick={onClose} aria-label="Close">
            Close
          </button>
        </header>

        {!proposal ? (
          <div className="skeleton" style={{ height: 220 }} />
        ) : (
          <div className="card-body">
            <div className="card-col">
              <p className="card-lede">{lede}</p>
              {chance !== null && lift && winner !== "control" && (
                <div className="card-stat">
                  <div className="mono stat-line">
                    <span className="big">{fmtPct(chance)}</span> <Term k="chance">chance {winner} beats control</Term>
                  </div>
                  <div className="mono">
                    <Term k="lift" /> {fmtSigned(lift[0])} <span className="faint">(<Term k="interval">95% range</Term> {fmtSigned(lift[1])} to {fmtSigned(lift[2])})</span>
                  </div>
                </div>
              )}
              {passed.length > 0 && (
                <div className="passed">
                  <span className="passed-title">Safety checks passed first</span>
                  <ul>
                    {passed.map((c) => (
                      <li key={c.check}>{CHECK_LABEL[c.check]}</li>
                    ))}
                  </ul>
                </div>
              )}
              <ExposureBar e={e} arms={arms} excludedIdentities={ev("excluded_identities") as number | null} />
              <SourceCaption source="flagsmith:get_experiment_results, as stored with this proposal" asOf={proposal.as_of} />
              <div className="rule">
                <span className="faint">Rule that fired</span>
                <q>{proposal.fired_rule.text}</q>
                <code>{proposal.fired_rule.compiled}</code>
              </div>
            </div>
            <div className="card-col">
              {proposal.stopped_because && (
                <div className="stopped">
                  <b>The last attempt stopped</b> at {fmtClock(proposal.stopped_because.at)}:{" "}
                  {proposal.stopped_because.reason ?? proposal.stopped_because.message}. Nothing retries on its own;
                  approving again runs only the steps not yet done.
                </div>
              )}
              <div className="calls-title">
                What approving does <span className="faint small">(exactly these, in order)</span>
              </div>
              <ol className="calls">
                {proposal.planned_calls.map((c) => (
                  <li key={c.step}>
                    <div className="call-human">
                      {STEP_LABEL[c.step]?.(winner ?? null, losers) ?? c.step}
                      <span className={`call-kind kind-${c.kind}`}>{c.kind === "flagsmith" ? "Flagsmith API call" : "git, not a Flagsmith call"}</span>
                    </div>
                    {c.kind === "flagsmith" ? (
                      <>
                        <div className="mono">
                          <span className={`method m-${c.method.toLowerCase()}`}>{c.method}</span> {c.path.replace(/^\/api\/v1\/environments\/[^/]+/, ".../env")}
                        </div>
                        <div className="mono faint small">body: {JSON.stringify(c.body)}</div>
                      </>
                    ) : (
                      <div className="mono faint small">
                        branch {c.branch}: delete {(c.body as { delete: string[] }).delete.join(", ")}, keep {(c.body as { keep: string }).keep}
                      </div>
                    )}
                    {c.undo && (
                      <div className="undo-line small">
                        <span className="faint">To reverse, GAVEL does not run this:</span> {c.undo.what}
                        {c.undo.cli && <code className="undo-cli">{c.undo.cli}</code>}
                      </div>
                    )}
                  </li>
                ))}
              </ol>
              {proposal.followups.map((f) => (
                <div key={f.what} className="followup faint small">
                  Afterwards, without another approval: the {f.by} asks Flagsmith for the final results at {fmtClock(f.when)} ({f.calls.join(", ")}). {f.why}
                </div>
              ))}
            </div>
          </div>
        )}
        {/* Outside the scrolling body, so the decision is always on screen however long the evidence is. */}
        <form
          className="approve-form"
          onSubmit={(ev) => {
            ev.preventDefault();
            if (canApprove) decide.mutate("approve");
          }}
        >
          <label htmlFor="approver">Your name, recorded in the decision log</label>
          <input id="approver" ref={input} value={name} maxLength={40} onChange={(ev) => setName(ev.target.value)} autoComplete="off" placeholder="Type a name to enable Approve" />
          <div className="actions">
            <button type="submit" className="primary" disabled={!canApprove}>
              {decide.isPending ? "Approving" : "Approve"}
            </button>
            <button type="button" className="ghost" disabled={!canApprove} onClick={() => decide.mutate("reject")}>
              Reject
            </button>
          </div>
          {proposal?.github && (
            <div className="gh-approve small">
              Or approve from GitHub: comment <code>/approve</code> on{" "}
              <a href={proposal.github.url} target="_blank" rel="noreferrer" className="mono">
                issue #{proposal.github.number}
              </a>{" "}
              (allowed: {proposal.github.approvers.map((a) => "@" + a).join(", ")}). Same gate, and the log records the GitHub login.
            </div>
          )}
          {actionsOff && actions && (
            <div className="error-text">
              GAVEL's actions are off in Flagsmith ({actions.detail}). Turn {actions.flag} on in the "gavel control" environment to approve.
            </div>
          )}
          {decide.error && <div className="error-text">{(decide.error as Error).message}</div>}
        </form>
      </div>
    </aside>
  );
}
