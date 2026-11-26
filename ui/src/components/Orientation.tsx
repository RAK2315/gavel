import { useState } from "react";
import type { Experiment } from "../api";
import { countdown } from "../format";
import { groupOf } from "../story";
import { Term } from "./Term";

const HIDE_KEY = "gavel.guide.hidden";

function readHidden(): boolean {
  try {
    return localStorage.getItem(HIDE_KEY) === "1";
  } catch {
    return false;
  }
}

// The whole idea on one line: where each experiment sits in the half of the lifecycle GAVEL owns.
export function Orientation({ experiments, nowMs }: { experiments: Experiment[]; nowMs: number }) {
  const [hidden, setHidden] = useState(readHidden);
  const toggle = () => {
    setHidden(!hidden);
    try {
      localStorage.setItem(HIDE_KEY, hidden ? "0" : "1");
    } catch {
      /* per-viewer convenience only */
    }
  };

  const count = (g: string) => experiments.filter((e) => groupOf(e) === g).length;
  const running = experiments.filter((e) => e.status === "running").length;
  const nextRefresh = experiments
    .map((e) => e.next_refresh_at)
    .filter((t): t is string => !!t)
    .sort()[0];
  const decide = count("decide");

  const stages = [
    { id: "run", title: "Flagsmith runs the test", note: `${running} experiment${running === 1 ? "" : "s"} running`, live: running > 0 },
    {
      id: "ask",
      title: "GAVEL asks for results",
      note: (
        <>
          <Term k="refresh">every 5 minutes</Term>, next in <span className="mono">{countdown(nextRefresh ?? null, nowMs)}</span>
        </>
      ),
      live: true,
    },
    { id: "check", title: "Checks your stopping policy", note: "6 checks, always in the same order", live: true },
    {
      id: "judge",
      title: "Refuses, waits or proposes",
      note: `${count("refused")} refused, ${count("waiting")} waiting, ${decide} proposed`,
      live: true,
    },
    { id: "you", title: "A person approves", note: decide ? `${decide} waiting for you` : "nothing to approve", live: decide > 0, attention: decide > 0 },
    { id: "act", title: "Ships, closes, cleans up", note: `${count("done")} done`, live: count("done") > 0 },
  ];

  if (hidden) {
    return (
      <div className="guide guide-min">
        <span className="guide-lede">
          GAVEL won't let you ship a winner Flagsmith's own data can't back. It acts only after a person approves the exact call.
        </span>
        <button className="link" onClick={toggle}>
          Show how it works
        </button>
      </div>
    );
  }

  return (
    <section className="guide" aria-label="How GAVEL works">
      <div className="guide-text">
        <p className="guide-lede">
          <strong>GAVEL won't let you ship a winner Flagsmith's own data can't back.</strong> It watches every running experiment, refuses the
          ones with a broken split or too little data, and ships a real winner only after a named person approves the exact call. No model
          decides anything.
        </p>
        <button className="link" onClick={toggle}>
          Hide
        </button>
      </div>
      <ol className="flow">
        {stages.map((s, i) => (
          <li key={s.id} className={`flow-step ${s.live ? "live" : ""} ${s.attention ? "attention" : ""} ${i >= 1 ? "gavel-owned" : ""}`}>
            <span className="flow-num mono">{i + 1}</span>
            <span className="flow-body">
              <span className="flow-title">{s.title}</span>
              <span className="flow-note">{s.note}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
