import { scaleLinear } from "d3-scale";
import type { Inference } from "../api";
import { fmtSigned } from "../format";
import { armColor } from "./colors";
import { useWidth } from "./useWidth";

interface Props {
  inference: Inference[];
  treatments: string[];
}

const ROW = 40;
const BASE = { top: 8, right: 196, bottom: 22 };
const CHAR = 8; // approximate advance of a 13px mono character, so long variant keys get room

// Flagsmith's relative lift with its 95% interval, one row per variant, against a zero line.
export function LiftChart({ inference, treatments }: Props) {
  const [box, W] = useWidth<HTMLDivElement>(520);
  const M = { ...BASE, left: 24 + CHAR * Math.max(4, ...treatments.map((t) => t.length)) };
  const rows = treatments.map((t) => inference.find((i) => i.key === t) ?? { key: t, null: true });
  const values = rows.flatMap((r) => (r.null ? [] : [r.ci_low as number, r.ci_high as number]));
  const extent = Math.max(0.25, ...values.map(Math.abs));
  const x = scaleLinear().domain([-extent, extent]).nice().range([M.left, W - M.right]);
  const H = M.top + rows.length * ROW + M.bottom;
  const ticks = x.ticks(W > 420 ? 5 : 3);

  return (
    <div className="chart" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Lift versus control with 95% interval">
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={x(t)} x2={x(t)} y1={M.top} y2={H - M.bottom} />
            <text className="axis" x={x(t)} y={H - 6} textAnchor="middle">
              {fmtSigned(t, 0)}
            </text>
          </g>
        ))}
        <line className="zero" x1={x(0)} x2={x(0)} y1={M.top} y2={H - M.bottom} />
        {rows.map((r, i) => {
          const cy = M.top + i * ROW + ROW / 2;
          return (
            <g key={r.key}>
              <text className="row-label" x={M.left - 10} y={cy + 4} textAnchor="end">
                {r.key}
              </text>
              {r.null ? (
                <text className="axis" x={x(0) + 8} y={cy + 4}>
                  withheld by Flagsmith (below floor)
                </text>
              ) : (
                <>
                  <line
                    x1={x(r.ci_low as number)}
                    x2={x(r.ci_high as number)}
                    y1={cy}
                    y2={cy}
                    stroke={armColor(r.key, treatments)}
                    strokeWidth={6}
                    strokeLinecap="round"
                    opacity={0.45}
                  />
                  <line x1={x(r.lift as number)} x2={x(r.lift as number)} y1={cy - 9} y2={cy + 9} stroke={armColor(r.key, treatments)} strokeWidth={3} strokeLinecap="round" />
                  <text className="value" x={W - M.right + 14} y={cy + 4}>
                    {fmtSigned(r.lift as number)}
                    <tspan className="value-faint"> [{fmtSigned(r.ci_low as number)}, {fmtSigned(r.ci_high as number)}]</tspan>
                  </text>
                </>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
