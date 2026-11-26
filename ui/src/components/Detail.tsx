import { useQuery } from "@tanstack/react-query";
import { api, type Check, type Experiment, type Policy, type SetupItem, type Timeline, type Undo } from "../api";
import { armColor } from "../charts/colors";
import { ChanceChart } from "../charts/ChanceChart";
import { LiftChart } from "../charts/LiftChart";
import { fmtClock, fmtP, fmtPct, fmtSigned } from "../format";
import { CHECK_LABEL, headline } from "../story";
import { ExposureBar, SourceCaption, SplitBar, VerdictChip } from "./bits";
import { Term, type TermKey } from "./Term";

interface Props {
  e: Experiment;
  policy: Policy | undefined;
  nowMs: number;
  // When the approval card is docked for this experiment it carries the verdict, the rule and the calls, so the
  // centre shows only the evidence: the per-variant numbers and the check trace.
  cardOpen?: boolean;
}

const CHECK_TERM: Partial<Record<string, TermKey>> = { split: "srm", quarantine: "quarantine", floors: "floor", primary: "chance" };

export function Detail({ e, policy, nowMs, cardOpen = false }: Props) {
  const obs = useQuery({ queryKey: ["obs", e.id, e.latest?.observed_at], queryFn: () => api.observations(e.id) });
  const treatments = e.variants.filter((v) => !v.is_control).map((v) => v.key);
  const ship = (policy?.compiled.ship_threshold as number) ?? 0.95;
  const rollback = (policy?.compiled.rollback_threshold as number) ?? 0.05;
  const h = headline(e, nowMs, ship, rollback);
  const d = e.decision;
  const isDone = h.actor === "done";
  // After a person approved and GAVEL acted, the verdict that matters is the one acted on. The live verdict on final
  // results is usually "invalid" only because Flagsmith's final results carry no SRM value (docs/SPIKE.md, finding 3).
  const shownVerdict = isDone && e.last_proposal ? e.last_proposal.verdict : d.verdict;

  return (
    <article className="detail" aria-label={`Experiment ${e.flag}`}>
      <header className="detail-head">
        <div className="detail-title">
          <h1 className="mono">{e.flag}</h1>
          <p>
            <span className="detail-name">{e.name}.</span> <span className="muted">Hypothesis: {e.hypothesis}</span>
          </p>
          <div className="variant-pills">
            {e.variants.map((v, i) => (
              <span key={v.key} className="variant-pill">
                {i > 0 && <span className="vs-word">vs</span>}
                <span className="swatch" style={{ background: armColor(v.key, treatments) }} />
                <span className="mono">{v.key}</span>
                {v.is_control && <span className="faint small">baseline</span>}
              </span>
            ))}
          </div>
        </div>
        <div className="detail-tags">
          <span className="badge mono">{e.status}</span>
          {e.latest?.is_final && <span className="badge mono">final</span>}
        </div>
      </header>

      {cardOpen ? (
        <p className="situation-pointer" aria-live="polite">
          <span className="actor actor-you">Your decision</span> The verdict, the rule and the exact calls are on the right. Below is the evidence they rest on.
        </p>
      ) : (
        <section key={`${d.verdict}-${e.last_proposal?.status}`} className={`situation situation-${h.actor} verdict-${shownVerdict}`} aria-live="polite">
          <div className="situation-top">
            <span className={`actor actor-${h.actor}`}>{h.actorLabel}</span>
            <VerdictChip verdict={shownVerdict} />
          </div>
          <h2>{h.title}</h2>
          <p>{h.body}</p>
          {!isDone && d.verdict === "invalid" && e.latest && (d.fired_rule.id === "srm" || d.fired_rule.id === "srm_unavailable") && (
            <BothFacts e={e} ship={ship} alpha={policy?.compiled.srm_alpha as number} />
          )}
          {!isDone && d.verdict === "invalid" && (
            <p className="no-approve">No Approve button exists for a refusal. GAVEL raises no proposal until the data is fixed.</p>
          )}
          {isDone && e.latest?.is_final && e.latest.srm_p_value === null && (
            <p className="final-srm">
              Flagsmith's final results carry no <Term k="srm">SRM</Term> value: completing rewrote the flag's default weights, which its check reads. GAVEL decided
              on the running results, where SRM p was <span className="mono">{fmtP(e.last_proposal?.srm_p_value_when_decided ?? null)}</span>.
            </p>
          )}
        </section>
      )}

      {!isDone && e.setup.some((s) => s.level === "warn") && <SetupNotes items={e.setup.filter((s) => s.level === "warn")} />}

      {e.last_proposal?.status === "executed" && e.last_proposal.timeline.approved && (
        <Timings t={e.last_proposal.timeline} prOnGitHub={Boolean(e.cleanup_pr?.url)} />
      )}
      {e.last_proposal?.status === "executed" && e.last_proposal.undo.length > 0 && <UndoPanel items={e.last_proposal.undo} />}

      <div className="detail-grid">
        <section className="panel" aria-labelledby="checks-title">
          <header className="panel-head">
            <h3 id="checks-title">How GAVEL decided</h3>
            <span className="faint small">Your policy's checks, in order. The first one that decides wins.</span>
          </header>
          <Checks checks={d.checks ?? []} verdict={d.verdict} />
          {!cardOpen && (
            <div className="rule">
              <span className="faint small">Policy rule that decided</span>
              <q>{d.fired_rule.text}</q>
              <code>{d.fired_rule.compiled}</code>
            </div>
          )}
        </section>

        <section className="panel" aria-labelledby="numbers-title">
          <header className="panel-head">
            <h3 id="numbers-title">The numbers, per variant</h3>
            <span className="faint small">All from Flagsmith. GAVEL computes no statistics.</span>
          </header>
          {e.latest ? (
            <VariantTable e={e} treatments={treatments} ship={ship} />
          ) : (
            <p className="empty">Flagsmith has not computed results yet. It computes nothing until something asks it to.</p>
          )}
          {e.latest && <SourceCaption source="flagsmith:get_experiment_results" asOf={e.latest.as_of} />}
          <div className="serving">
            <div className="serving-head">
              <span>Serving now</span>
              <span className="faint small">the split Flagsmith applies to real traffic</span>
            </div>
            <SplitBar e={e} />
            <SourceCaption source={e.serving_source || "flagsmith:get_experiment"} />
          </div>
        </section>
      </div>

      {e.final_pending_until && (
        <div className="banner">
          Completed. Final results arrive at <span className="mono">{fmtClock(e.final_pending_until)}</span>, GAVEL's next allowed refresh. Showing the
          last snapshot, as_of <span className="mono">{fmtClock(e.latest?.as_of)}</span>.
        </div>
      )}

      {e.latest && (
        <section className="evidence" aria-label="Evidence over time">
          <h3 className="section-title">Evidence</h3>
          <div className="charts">
            <figure>
              <figcaption>
                <Term k="chance" />, each time GAVEL asked
              </figcaption>
              <ChanceChart observations={obs.data ?? []} treatments={treatments} shipThreshold={ship} rollbackThreshold={rollback} />
              <SourceCaption source="flagsmith:get_experiment_results" asOf={e.latest.as_of} />
            </figure>
            <figure>
              <figcaption>
                <Term k="lift" /> versus control, with its <Term k="interval" />
              </figcaption>
              <LiftChart inference={e.latest.inference} treatments={treatments} />
              <SourceCaption source="flagsmith:get_experiment_results" asOf={e.latest.as_of} />
            </figure>
          </div>
          <figure>
            <figcaption>
              Users per variant, and <Term k="quarantine">quarantined</Term> users{" "}
              <span className="faint">
                (<Term k="srm">SRM</Term> p{" "}
                <span className="mono">{e.latest.srm_p_value === null ? "not checked by Flagsmith" : fmtP(e.latest.srm_p_value)}</span>)
              </span>
            </figcaption>
            <ExposureBar e={e} arms={e.latest.arms} excludedIdentities={e.latest.excluded_identities} />
            <SourceCaption source="flagsmith:get_experiment_results (arms) · get_experiment_exposures (quarantined)" asOf={e.latest.as_of} />
          </figure>
        </section>
      )}

      {e.cleanup_pr && (
        <section className="pr-panel" aria-label="Cleanup PR">
          <div className="pr-head">
            <span className="pr-title">Cleanup PR</span>
            <span className="faint small">GAVEL deletes the losing code paths so the flag can be removed.</span>
            <span className="spacer" />
            {e.cleanup_pr.url ? (
              <a href={e.cleanup_pr.url} target="_blank" rel="noreferrer" className="mono">
                {e.cleanup_pr.url.replace("https://github.com/", "")}
              </a>
            ) : (
              <span className="mono small">
                {e.cleanup_pr.branch}{" "}
                <span className="faint">(not pushed: written as {e.cleanup_pr.patch ?? "a local patch"}, no git, until a demo repo is configured)</span>
              </span>
            )}
            <span className="faint mono small">{e.cleanup_pr.stat}</span>
          </div>
          <pre className="diff">
            {e.cleanup_pr.diff
              .split("\n")
              .filter((l) => !l.startsWith("index "))
              .map((l, i) => (
                <span key={i} className={l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : ""}>
                  {l + "\n"}
                </span>
              ))}
          </pre>
        </section>
      )}
    </article>
  );
}

// Times are the decision log's own timestamps for this run. The gaps are subtraction of two recorded times, not estimates.
function Timings({ t, prOnGitHub }: { t: Timeline; prOnGitHub: boolean }) {
  const at = (s: string | null) => (s ? new Date(s).getTime() : null);
  const base = at(t.approved)!;
  const gap = (s: string | null) => (at(s) === null ? "n/a" : `+${((at(s)! - base) / 1000).toFixed(2)} s`);
  const clock = (s: string | null) => (s ? new Date(s).toLocaleTimeString([], { hour12: false }) + "." + s.slice(20, 23) : "n/a");
  return (
    <section className="timings" aria-label="Measured times for this run">
      <span className="timings-title">Measured, from the decision log</span>
      <ol>
        <li>
          <span className="mono">{clock(t.approved)}</span> a person approved
        </li>
        <li>
          <span className="mono">{gap(t.complete_verified)}</span> experiment closed in Flagsmith and the winner served to everyone, confirmed by reading it back
        </li>
        <li>
          <span className="mono">{gap(t.pr_opened)}</span> {prOnGitHub ? "cleanup PR open on GitHub" : "cleanup diff written"}
        </li>
      </ol>
    </section>
  );
}

// Platform traps found before or while data arrives (docs/SPIKE.md). The fix is shown for a person to run; GAVEL never runs it.
function SetupNotes({ items }: { items: SetupItem[] }) {
  return (
    <section className="setup-notes" aria-label="Setup check">
      <span className="setup-title">Setup check</span>
      {items.map((s) => (
        <div key={s.check} className="setup-item">
          <b>{s.title}.</b> {s.detail}
          {s.fix && (
            <div className="setup-fix">
              <span className="faint small">Fix, for a person to run (GAVEL does not run it):</span>
              <code className="undo-cli">{s.fix}</code>
            </div>
          )}
          <span className="faint small"> Finding {s.finding} in docs/SPIKE.md.</span>
        </div>
      ))}
    </section>
  );
}

function UndoPanel({ items }: { items: (Undo & { step: string })[] }) {
  return (
    <section className="undo-panel" aria-label="How to reverse this run">
      <span className="timings-title">How to reverse this run, for a person (GAVEL does not run any of it)</span>
      <ol>
        {items.map((u) => (
          <li key={u.step}>
            {u.what}
            {u.cli && <code className="undo-cli">{u.cli}</code>}
          </li>
        ))}
      </ol>
    </section>
  );
}

function BothFacts({ e, ship, alpha }: { e: Experiment; ship: number; alpha: number }) {
  const best = (e.latest?.inference ?? []).filter((i) => !i.null).sort((a, b) => (b.chance_to_win ?? 0) - (a.chance_to_win ?? 0))[0];
  return (
    <div className="side-by-side" aria-label="Both facts Flagsmith reports">
      <div>
        <div className="faint small">
          <Term k="chance" />
          {best ? `, ${best.key}` : ""}
        </div>
        <div className="mono fact">{fmtPct(best?.chance_to_win)}</div>
        <div className="faint small">{best && (best.chance_to_win ?? 0) >= ship ? "looks like a winner" : ""}</div>
      </div>
      <div className="vs">but</div>
      <div>
        <div className="faint small">
          <Term k="srm">Traffic split check (SRM p-value)</Term>
        </div>
        <div className="mono fact fact-invalid">{e.latest?.srm_p_value == null ? "no value" : fmtP(e.latest.srm_p_value)}</div>
        <div className="faint small">{e.latest?.srm_p_value == null ? "Flagsmith did not check the split" : `broken below ${alpha}`}</div>
      </div>
    </div>
  );
}

function CheckIcon({ status }: { status: Check["status"] }) {
  switch (status) {
    case "ok":
      return (
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
          <path d="M3.5 8.5 L6.5 11.5 L12.5 4.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "decided":
      return (
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
          <circle cx="8" cy="8" r="6" fill="currentColor" />
          <path d="M6 8 H10 M8.5 6 L10.5 8 L8.5 10" fill="none" stroke="var(--bg)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "unknown":
      return (
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
          <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.5 2" />
        </svg>
      );
    default:
      return (
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
          <path d="M4.5 8 H11.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      );
  }
}

const STATUS_WORD: Record<Check["status"], string> = { ok: "passed", decided: "decided here", unknown: "no data yet", skipped: "not used", not_reached: "not checked" };

function Checks({ checks, verdict }: { checks: Check[]; verdict: string }) {
  return (
    <ol className="checks">
      {checks.map((c, i) => {
        const term = CHECK_TERM[c.check];
        return (
          <li key={c.check} className={`check check-${c.status} ${c.status === "decided" ? `decided-${verdict}` : ""}`} style={{ ["--i" as string]: i }}>
            <span className="check-icon">
              <CheckIcon status={c.status} />
            </span>
            <span className="check-body">
              <span className="check-title">
                <span className="check-num mono">{i + 1}</span>
                {term ? <Term k={term}>{CHECK_LABEL[c.check]}</Term> : CHECK_LABEL[c.check]}
                <span className="check-status">{STATUS_WORD[c.status]}</span>
              </span>
              {c.status !== "not_reached" && <span className="check-detail">{c.detail}</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function VariantTable({ e, treatments, ship }: { e: Experiment; treatments: string[]; ship: number }) {
  const latest = e.latest!;
  return (
    <table className="vtable">
      <thead>
        <tr>
          <th scope="col">Variant</th>
          <th scope="col" className="num">
            Users
          </th>
          <th scope="col" className="num">
            Conversions
          </th>
          <th scope="col">
            <Term k="chance" />
          </th>
          <th scope="col" className="num">
            <Term k="lift" /> <span className="faint">(<Term k="interval">95% range</Term>)</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {e.variants.map((v) => {
          const arm = latest.arms.find((a) => a.key === v.key);
          const inf = latest.inference.find((i) => i.key === v.key);
          const withheld = !v.is_control && (!inf || inf.null);
          return (
            <tr key={v.key}>
              <th scope="row">
                <span className="swatch" style={{ background: armColor(v.key, treatments) }} /> <span className="mono">{v.key}</span>
              </th>
              <td className="num mono">{arm?.n ?? "n/a"}</td>
              <td className="num mono">{arm?.conversions ?? "n/a"}</td>
              <td>
                {v.is_control ? (
                  <span className="faint small">the baseline</span>
                ) : withheld ? (
                  <span className="faint small">withheld by Flagsmith, below the floor</span>
                ) : (
                  <span className="meter-cell">
                    <span className="meter" aria-hidden>
                      <span className="meter-fill" style={{ width: `${(inf!.chance_to_win ?? 0) * 100}%`, background: armColor(v.key, treatments) }} />
                      <span className="meter-mark" style={{ left: `${ship * 100}%` }} />
                    </span>
                    <span className="mono meter-value">{fmtPct(inf!.chance_to_win)}</span>
                  </span>
                )}
              </td>
              <td className="num mono">
                {v.is_control || withheld ? (
                  <span className="faint">n/a</span>
                ) : (
                  <>
                    {fmtSigned(inf!.lift as number)}
                    <span className="faint range">
                      ({fmtSigned(inf!.ci_low as number)} to {fmtSigned(inf!.ci_high as number)})
                    </span>
                  </>
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
