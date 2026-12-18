"use client";

import { useEffect, useRef, useState } from "react";

export type Series = { name: string; color: string; values: (number | null)[] };
type Props = {
  label: string;
  times: number[];
  series: Series[];
  format: (v: number) => string;
  max?: number;
  step?: boolean;
  height?: number;
  /** Shaded time range, e.g. while traffic was being sent. */
  band?: { from: number; to: number; label?: string };
  /** Horizontal limit, e.g. an alert threshold. */
  limit?: { value: number; label: string };
  /** Shared reading position, so stacked charts show the same moment. */
  hover: number | null;
  onHover: (index: number | null) => void;
};

const M = { top: 22, right: 12, bottom: 22, left: 58 };

function niceMax(v: number) {
  const p = 10 ** Math.floor(Math.log10(v || 1));
  return ([1, 1.5, 2, 2.5, 3, 4, 5, 8, 10].find((m) => m * p >= v) ?? 10) * p;
}

export default function LineChart({ label, times, series, format, max, step, height = 170, band, limit, hover, onHover }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  useEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, e.contentRect.width)));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);

  const end = times[times.length - 1];
  const top = max ?? niceMax(Math.max(limit?.value ?? 0, ...series.flatMap((s) => s.values.map((v) => v ?? 0))));
  const x = (t: number) => M.left + (t / end) * (width - M.left - M.right);
  const y = (v: number) => height - M.bottom - (Math.min(v, top) / top) * (height - M.top - M.bottom);
  const path = (values: (number | null)[]) => {
    let d = "", pen = false;
    values.forEach((v, i) => {
      if (v === null) {
        pen = false;
        return;
      }
      const px = x(times[i]).toFixed(1), py = y(v).toFixed(1);
      d += !pen ? `M${px} ${py}` : step ? `H${px}V${py}` : `L${px} ${py}`;
      pen = true;
    });
    return d;
  };
  const pick = (clientX: number) => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    const t = ((clientX - r.left - M.left) / (width - M.left - M.right)) * end;
    let best = 0;
    times.forEach((v, i) => {
      if (Math.abs(v - t) < Math.abs(times[best] - t)) best = i;
    });
    onHover(best);
  };
  const ticks = Array.from({ length: Math.floor(end / 30) + 1 }, (_, i) => i * 30).filter((t) => width > 520 || t % 60 === 0);

  return (
    <figure>
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
        <span className="font-medium">{label}</span>
        <span className="flex gap-4 tabular-nums text-muted">
          {series.map((s) => {
            const v = hover === null ? null : s.values[hover];
            return (
              <span key={s.name} className="inline-flex items-center gap-1.5">
                {series.length > 1 && <i aria-hidden className="h-0.5 w-4" style={{ background: s.color }} />}
                {series.length > 1 && s.name}
                {hover !== null && <b className="font-medium text-text">{v === null ? "no data" : format(v)}</b>}
              </span>
            );
          })}
          {hover !== null && <span>at {Math.round(times[hover])} s</span>}
        </span>
      </figcaption>
      <div
        ref={box}
        tabIndex={0}
        role="img"
        aria-label={`${label}. Use the left and right arrow keys to read values.`}
        className="touch-pan-y"
        onPointerMove={(e) => pick(e.clientX)}
        onPointerLeave={() => onHover(null)}
        onBlur={() => onHover(null)}
        onKeyDown={(e) => {
          if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
          e.preventDefault();
          const next = (hover ?? -1) + (e.key === "ArrowRight" ? 1 : -1);
          onHover(Math.min(times.length - 1, Math.max(0, next)));
        }}
      >
        <svg width={width} height={height} className="block max-w-full" aria-hidden fontSize="12">
          {band && (
            <>
              <rect x={x(band.from)} y={M.top} width={x(band.to) - x(band.from)} height={height - M.top - M.bottom} fill="#eef2f7" />
              {band.label && <text x={x(band.from) + 6} y={M.top - 7} fill="var(--muted)">{band.label}</text>}
            </>
          )}
          {[0, top / 2, top].map((v) => (
            <g key={v}>
              <line x1={M.left} x2={width - M.right} y1={y(v)} y2={y(v)} stroke="var(--line)" />
              <text x={M.left - 8} y={y(v) + 4} textAnchor="end" fill="var(--muted)">{format(v)}</text>
            </g>
          ))}
          {ticks.map((t) => (
            <text key={t} x={x(t)} y={height - 5} textAnchor="middle" fill="var(--muted)">{t} s</text>
          ))}
          {limit && (
            <>
              <line x1={M.left} x2={width - M.right} y1={y(limit.value)} y2={y(limit.value)} stroke="var(--danger)" strokeDasharray="5 4" />
              <text x={M.left + 6} y={y(limit.value) - 6} fill="var(--danger)">{limit.label}</text>
            </>
          )}
          {series.map((s) => (
            <path key={s.name} d={path(s.values)} fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" />
          ))}
          {hover !== null && (
            <>
              <line x1={x(times[hover])} x2={x(times[hover])} y1={M.top} y2={height - M.bottom} stroke="var(--muted)" />
              {series.map((s) => {
                const v = s.values[hover];
                return v === null ? null : <circle key={s.name} cx={x(times[hover])} cy={y(v)} r="4.5" fill={s.color} stroke="#fff" strokeWidth="2" />;
              })}
            </>
          )}
        </svg>
      </div>
    </figure>
  );
}
