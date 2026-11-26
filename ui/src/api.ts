// Types mirror gavel-api's responses. The console never talks to Flagsmith directly.

export type Verdict = "winning" | "losing" | "inconclusive" | "insufficient_data" | "invalid";
export type Recommendation = "ship" | "rollback" | "stop_inconclusive" | "wait" | "investigate";

export interface Evidence {
  field: string;
  value: number | number[] | string | null;
  source: string;
}

export interface Rule {
  id: string;
  text: string;
  compiled: string;
}

export type CheckId = "split" | "quarantine" | "floors" | "guardrails" | "primary" | "duration";
export type CheckStatus = "ok" | "decided" | "unknown" | "skipped" | "not_reached";

export interface Check {
  check: CheckId;
  status: CheckStatus;
  detail: string;
}

export interface Decision {
  checks: Check[];
  verdict: Verdict;
  recommendation: Recommendation;
  winner_key: string | null;
  fired_rule: Rule;
  evidence: Evidence[];
  refusal_reason: string | null;
  primary_metric_id: number | null;
}

export interface Inference {
  key: string;
  lift?: number;
  ci_low?: number;
  ci_high?: number;
  chance_to_win?: number;
  null?: boolean;
}

export interface Latest {
  observed_at: string;
  as_of: string | null;
  is_final: boolean;
  source: string;
  exposures_source: string;
  arms: { key: string; n: number; conversions: number }[];
  inference: Inference[];
  srm_p_value: number | null;
  excluded_identities: number | null;
}

export interface CleanupPr {
  branch: string;
  commit: string;
  stat: string;
  title: string;
  pushed: boolean;
  url: string | null;
  diff: string;
  patch?: string | null;
}

export interface ActionsState {
  flag: string;
  enabled: boolean;
  detail: string;
  read_at: string;
  source: string;
}

export interface StoppedBecause {
  kind: "error" | "blocked";
  at: string;
  message?: string;
  reason?: string;
  step?: string;
}

export interface Timeline {
  raised: string | null;
  approved: string | null;
  complete_verified: string | null;
  pr_opened: string | null;
}

export interface SetupItem {
  check: string;
  level: "warn" | "info";
  title: string;
  detail: string;
  fix: string | null;
  finding: string;
  fix_run_by_gavel: false;
}

export interface Undo {
  what: string;
  cli: string | null;
}

export interface Experiment {
  id: number;
  name: string;
  hypothesis: string | null;
  flag: string;
  status: "created" | "running" | "paused" | "completed";
  started_at: string | null;
  ended_at: string | null;
  variants: { key: string; is_control: boolean; rollout_pct: number | null; remainder?: boolean }[];
  serving_source: string;
  latest: Latest | null;
  decision: Decision;
  explanation: { text: string };
  setup: SetupItem[];
  open_proposal_id: number | null;
  last_proposal: {
    id: number;
    status: string;
    recommendation: string;
    winner_key: string | null;
    approver: string | null;
    verdict: Verdict;
    srm_p_value_when_decided: number | null;
    stopped_because: StoppedBecause | null;
    timeline: Timeline;
    undo: (Undo & { step: "complete" | "pr" })[];
  } | null;
  cleanup_pr: CleanupPr | null;
  next_refresh_at: string | null;
  final_pending_until: string | null;
  simulated: boolean;
}

export interface ExperimentsResponse {
  env_key: string;
  policy_hash: string;
  server_time: string;
  experiments: Experiment[];
}

export interface Observation {
  id: number;
  observed_at: string;
  as_of: string | null;
  is_final: boolean;
  chance_to_win: Record<string, number | null>;
  lift: Record<string, number | null>;
  ci_low: Record<string, number | null>;
  ci_high: Record<string, number | null>;
  srm_p_value: number | null;
  excluded_identities: number | null;
  source: string;
}

export interface PlannedCall {
  step: "complete" | "pr";
  kind: "flagsmith" | "git";
  method: string;
  path: string;
  body: unknown;
  branch?: string;
  undo?: Undo;
}

export interface Followup {
  what: string;
  by: string;
  when: string | null;
  calls: string[];
  why: string;
}

export interface LogRow {
  seq: number;
  at: string;
  env_key: string | null;
  experiment_id: number | null;
  actor: string;
  kind: string;
  proposal_id: number | null;
  payload: Record<string, unknown>;
}

export interface Proposal {
  id: number;
  experiment_id: number;
  verdict: Verdict;
  recommendation: Recommendation;
  winner_key: string | null;
  fired_rule: Rule;
  evidence: Evidence[];
  checks: Check[];
  observation_id: number;
  explanation: { text: string };
  planned_calls: PlannedCall[];
  followups: Followup[];
  stopped_because: StoppedBecause | null;
  status: string;
  created_at: string;
  policy_hash: string;
  log: LogRow[];
  pr: CleanupPr | null;
  as_of: string | null;
  github: { url: string; number: number; approvers: string[] } | null;
}

export interface Health {
  flagsmith: "ok" | "unreachable";
  mcp: "ok" | "unreachable";
  env_key: string;
  actions: ActionsState;
  replay?: { recorded_at: string; note: string };
  watcher: { last_tick_at: string | null; running: boolean; error: { code: string; message: string } | null };
}

export interface Policy {
  text: string;
  compiled: Record<string, unknown> & { rules: Record<string, string> };
  compiled_hash: string;
}

export interface SimStatus {
  label: string;
  scenarios: { flag: string; title: string; story: string; identities_sent: number }[];
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { headers: { "content-type": "application/json" }, ...init });
  } catch {
    throw new ApiError(0, "gavel_unreachable", "gavel-api is not answering on :8010");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(res.status, body?.error?.code ?? "error", body?.error?.message ?? res.statusText);
  }
  return body as T;
}

export const api = {
  health: () => request<Health>("/health"),
  experiments: () => request<ExperimentsResponse>("/experiments"),
  observations: (id: number) => request<Observation[]>(`/experiments/${id}/observations`),
  proposal: (id: number) => request<Proposal>(`/proposals/${id}`),
  approve: (id: number, approver: string) =>
    request<{ execution: string }>(`/proposals/${id}/approve`, { method: "POST", body: JSON.stringify({ approver }) }),
  reject: (id: number, approver: string) =>
    request<{ status: string }>(`/proposals/${id}/reject`, { method: "POST", body: JSON.stringify({ approver }) }),
  log: () => request<LogRow[]>("/log"),
  policy: () => request<Policy>("/policy"),
  sim: () => request<SimStatus>("/sim/status"),
  fastForward: (flag: string, n: number) =>
    request<{ exposures: Record<string, number>; took_ms: number }>(`/sim/${flag}/fast-forward`, {
      method: "POST",
      body: JSON.stringify({ n }),
    }),
};
