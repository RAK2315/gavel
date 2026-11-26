// Arm colors follow the entity in a fixed order (control, then treatments as Flagsmith lists them), never the rank.
const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)"];

export function armColor(key: string, treatments: string[]): string {
  if (key === "control") return "var(--arm-control)";
  const i = treatments.indexOf(key);
  return SERIES[i >= 0 ? i % SERIES.length : 0];
}
