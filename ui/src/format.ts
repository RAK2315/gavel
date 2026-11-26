// Display formatting only. Values are Flagsmith's; this changes how they print, never what they are.

export function fmtPct(v: number | null | undefined, digits = 1): string {
  return v == null ? "n/a" : `${(v * 100).toFixed(digits)}%`;
}

export function fmtSigned(v: number, digits = 1): string {
  const s = (v * 100).toFixed(digits);
  return `${v > 0 ? "+" : ""}${s}%`;
}

export function fmtP(v: number | null): string {
  if (v == null) return "null";
  return v < 0.0001 ? v.toExponential(1) : v.toFixed(4);
}

export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "n/a";
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
}

export function fmtClock(iso: string | null | undefined): string {
  if (!iso) return "n/a";
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function countdown(targetIso: string | null, nowMs: number): string {
  if (!targetIso) return "n/a";
  const ms = new Date(targetIso).getTime() - nowMs;
  if (ms <= 0) return "now";
  const s = Math.ceil(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export const VERDICT_LABEL: Record<string, string> = {
  winning: "winning",
  losing: "losing",
  inconclusive: "inconclusive",
  insufficient_data: "insufficient data",
  invalid: "invalid",
};

export const REC_LABEL: Record<string, string> = {
  ship: "ship",
  rollback: "roll back",
  stop_inconclusive: "stop, keep control",
  wait: "wait",
  investigate: "investigate",
};
