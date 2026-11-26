import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { ApprovalCard } from "./components/ApprovalCard";
import { DecisionLog, ErrorPanel, PolicyDrawer, SimPanel, TopBar } from "./components/Chrome";
import { Detail } from "./components/Detail";
import { ExperimentList } from "./components/ExperimentList";
import { Orientation } from "./components/Orientation";

function useNow(serverTime: string | undefined) {
  // Countdowns use the server's clock, so a skewed laptop clock cannot show a refresh as due early.
  const [offset, setOffset] = useState(0);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (serverTime) setOffset(new Date(serverTime).getTime() - Date.now());
  }, [serverTime]);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, []);
  return now + offset;
}

export function App() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 4000, retry: false });
  const exps = useQuery({ queryKey: ["experiments"], queryFn: api.experiments, refetchInterval: 2000, retry: false });
  const policy = useQuery({ queryKey: ["policy", exps.data?.policy_hash], queryFn: api.policy });
  const [selected, setSelected] = useState<number | null>(null);
  const [cardFor, setCardFor] = useState<number | null>(null);
  const [dismissed, setDismissed] = useState<Set<number>>(new Set());
  const [showPolicy, setShowPolicy] = useState(false);
  const nowMs = useNow(exps.data?.server_time);

  const list = exps.data?.experiments ?? [];
  const current = list.find((e) => e.id === selected) ?? list[0];
  // Remember flag names so the decision log stays readable while Flagsmith is down.
  const lastFlags = useRef<Record<number, string>>({});
  const flags = useMemo(() => {
    if (list.length) lastFlags.current = Object.fromEntries(list.map((e) => [e.id, e.flag]));
    return lastFlags.current;
  }, [list]);

  // A card whose proposal was superseded or decided goes away, so the next proposal can raise its own.
  useEffect(() => {
    if (cardFor !== null && list.length && !list.some((e) => e.open_proposal_id === cardFor)) setCardFor(null);
  }, [list, cardFor]);

  // A new open proposal raises the card by itself: that is the moment the console exists for.
  useEffect(() => {
    const pending = list.find((e) => e.open_proposal_id && !dismissed.has(e.open_proposal_id));
    if (pending && cardFor === null) {
      setSelected(pending.id);
      setCardFor(pending.open_proposal_id);
    }
  }, [list, dismissed, cardFor]);

  const cardExp = cardFor === null ? undefined : list.find((e) => e.open_proposal_id === cardFor);
  const closeCard = () => {
    if (cardFor) setDismissed(new Set(dismissed).add(cardFor));
    setCardFor(null);
  };

  const err = exps.error as ApiError | null;
  return (
    <div className="shell">
      <TopBar health={health.data} onPolicy={() => setShowPolicy(true)} />
      {list.length > 0 && !err ? <Orientation experiments={list} nowMs={nowMs} /> : <div />}
      {err ? (
        <ErrorPanel
          title={
            err.code === "gavel_unreachable"
              ? "gavel-api is not answering"
              : health.data?.flagsmith === "unreachable"
                ? "Flagsmith is unreachable"
                : "The Flagsmith MCP server is unreachable"
          }
          message={err.message}
          lastTick={health.data?.watcher.last_tick_at}
        />
      ) : exps.isLoading ? (
        <main className="main">
          <div className="list">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="skeleton row-skeleton" />
            ))}
          </div>
          <div className="detail">
            <div className="skeleton" style={{ height: 320 }} />
          </div>
        </main>
      ) : list.length === 0 ? (
        <ErrorPanel title="No experiments yet" message="Run make reset to seed the demo environment, then this console fills in within one watch tick." />
      ) : (
        <main className={`main ${cardExp ? "with-card" : ""}`}>
          <div className="left">
            <ExperimentList experiments={list} selected={current?.id ?? null} onSelect={setSelected} nowMs={nowMs} />
            <SimPanel />
          </div>
          <div className="right">
            {current?.open_proposal_id && cardFor !== current.open_proposal_id && (
              <button className="reopen" onClick={() => setCardFor(current.open_proposal_id)}>
                <span className="pending-dot" aria-hidden /> Review proposal #{current.open_proposal_id}
              </button>
            )}
            {current && <Detail e={current} policy={policy.data} nowMs={nowMs} cardOpen={!!cardExp && cardExp.id === current.id} />}
          </div>
          {/* Docked beside the detail, not over it, so the charts and the split bar stay in view while deciding. */}
          {cardExp && <ApprovalCard key={cardFor} e={cardExp} onClose={closeCard} />}
        </main>
      )}
      <DecisionLog flags={flags} />
      {showPolicy && <PolicyDrawer policy={policy.data} onClose={() => setShowPolicy(false)} />}
    </div>
  );
}
