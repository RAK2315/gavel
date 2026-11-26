import { scaleLinear, scaleTime } from "d3-scale";
import { line } from "d3-shape";
import { useState } from "react";
import type { Observation } from "../api";
import { fmtPct, fmtTime } from "../format";
import { armColor } from "./colors";
import { useWidth } from "./useWidth";

interface Props {
  observations: Observation[];
  treatments: string[];
  shipThreshold: number;
  rollbackThreshold: number;
}

const H = 230;
const M = { top: 12, right: 112, bottom: 22, left: 92 };

// Chance to beat control at each stored observation. Plotted only from Flagsmith's responses; nothing interpolated.
export function ChanceChart({ observations, treatments, shipThreshold, rollbackThreshold }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const [box, W] = useWidth<HTMLDivElement>(520);
  const pts = observations.filter((o) => o.as_of);
  if (pts.length === 0) {
    return (
      <div className="chart-empty" ref={box}>
        No observations yet. The first point appears after Flagsmith computes results.
      </div>
    );
  }
  const times = pts.map((o) => new Date(o.observed_at).getTime());
  const t0 = Math.min(...times);
  const t1 = Math.max(...times);
  const pad = t1 === t0 ? 60_000 : (t1 - t0) * 0.06;
  const x = scaleTime().domain([t0 - pad, t1 + pad]).range([M.left, W - M.right]);
  const y = scaleLinear().domain([0, 1]).range([H - M.bottom, M.top]);

  const series = treatments.map((t) => {
    const values = pts.map((o, i) => ({ t: times[i], v: o.chance_to_win[t] ?? null }));
    const path = line<{ t: number; v: number | null }>()
      .defined((d) => d.v !== null)
      .x((d) => x(d.t))
      .y((d) => y(d.v as number))(values);
    return { key: t, values, path };
  });

  const nearest = (clientX: number, rect: DOMRect) => {
    const px = ((clientX - rect.left) / rect.width) * W;
    let best = 0;
    times.forEach((t, i) => {
      if (Math.abs(x(t) - px) < Math.abs(x(times[best]) - px)) best = i;
    });
    return best;
  };

  return (
    <div className="chart" ref={box}>
      <svg
        width={W}
        height={H}
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Chance to beat control over time, per variant"
        onMouseMove={(e) => setHover(nearest(e.clientX, e.currentTarget.getBoundingClientRect()))}
        onMouseLeave={() => setHover(null)}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line className="grid" x1={M.left} x2={W - M.right} y1={y(v)} y2={y(v)} />
            {Math.abs(v - shipThreshold) > 0.08 && Math.abs(v - rollbackThreshold) > 0.08 && (
              <text className="axis" x={M.left - 8} y={y(v) + 3} textAnchor="end">
                {v * 100}%
              </text>
            )}
          </g>
        ))}
        <line className="threshold" x1={M.left} x2={W - M.right} y1={y(shipThreshold)} y2={y(shipThreshold)} />
        <text className="threshold-label ship" x={M.left - 8} y={y(shipThreshold) + 3} textAnchor="end">
          ship {fmtPct(shipThreshold, 0)}
        </text>
        <line className="threshold faint" x1={M.left} x2={W - M.right} y1={y(rollbackThreshold)} y2={y(rollbackThreshold)} />
        <text className="threshold-label" x={M.left - 8} y={y(rollbackThreshold) + 3} textAnchor="end">
          roll back {fmtPct(rollbackThreshold, 0)}
        </text>

        {hover !== null && <line className="crosshair" x1={x(times[hover])} x2={x(times[hover])} y1={M.top} y2={H - M.bottom} />}

        {series.map((s) => (
          <g key={s.key}>
            {s.path && <path d={s.path} fill="none" stroke={armColor(s.key, treatments)} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
            {s.values.map((d, i) =>
              d.v === null ? (
                <circle key={i} cx={x(d.t)} cy={y(0)} r={4} className="withheld" />
              ) : (
                <circle key={i} cx={x(d.t)} cy={y(d.v)} r={4} fill={armColor(s.key, treatments)} className="dot" />
              ),
            )}
          </g>
        ))}

        {series.map((s) => {
          const last = [...s.values].reverse().find((d) => d.v !== null);
          // Nudge the label below a threshold line it would otherwise sit on.
          const near = [shipThreshold, rollbackThreshold].some((t) => Math.abs(y(t) - y(last?.v ?? 0)) < 10);
          return last ? (
            <text key={s.key} className="end-label" x={x(last.t) + 8} y={y(last.v as number) + (near ? 16 : 4)}>
              {s.key} {fmtPct(last.v)}
            </text>
          ) : null;
        })}

        {pts.length > 1 && (
          <>
            <text className="axis" x={M.left} y={H - 6}>
              {fmtTime(pts[0].observed_at)}
            </text>
            <text className="axis" x={W - M.right} y={H - 6} textAnchor="end">
              {fmtTime(pts[pts.length - 1].observed_at)}
            </text>
          </>
        )}
      </svg>
      {hover !== null && (
        <div className="tooltip" style={{ left: `${(x(times[hover]) / W) * 100}%` }}>
          <div className="mono faint">observed {fmtTime(pts[hover].observed_at)}</div>
          {treatments.map((t) => (
            <div key={t} className="tooltip-row">
              <span className="swatch" style={{ background: armColor(t, treatments) }} />
              <span>{t}</span>
              <span className="mono">{pts[hover].chance_to_win[t] == null ? "withheld" : fmtPct(pts[hover].chance_to_win[t])}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
