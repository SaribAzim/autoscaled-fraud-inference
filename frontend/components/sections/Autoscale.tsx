"use client";

import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import SectionHeading from "@/components/ui/SectionHeading";
import ReplayBadge from "@/components/ui/ReplayBadge";
import MagneticButton from "@/components/ui/MagneticButton";
import { useReplayData } from "@/hooks/useReplay";
import type { AutoscaleData } from "@/lib/replay";

const W = 640, H = 150, PAD = 8;

function Chart({ values, max, color, step, label, unit, upTo, burst }: {
  values: (number | null)[]; max: number; color: string; step?: boolean; label: string; unit: string; upTo: number;
  burst: [number, number];
}) {
  const n = values.length;
  const x = (i: number) => PAD + (i / (n - 1)) * (W - 2 * PAD);
  const y = (v: number) => H - PAD - (Math.min(v, max) / max) * (H - 2 * PAD);
  const pts = values.slice(0, upTo + 1).map((v, i) => [x(i), y(v ?? 0)] as const);
  let d = "";
  pts.forEach(([px, py], i) => {
    if (i === 0) d = `M ${px} ${py}`;
    else d += step ? ` H ${px} V ${py}` : ` L ${px} ${py}`;
  });
  const area = pts.length ? `${d} L ${pts[pts.length - 1][0]} ${H - PAD} L ${pts[0][0]} ${H - PAD} Z` : "";
  return (
    <div>
      <div className="mb-1 flex justify-between font-mono text-[11px] text-muted">
        <span>{label}</span>
        <span>peak {Math.round(Math.max(0, ...values.map((v) => v ?? 0))).toLocaleString()} {unit}</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={label}>
        <rect x={x(burst[0])} y={PAD} width={Math.max(x(burst[1]) - x(burst[0]), 0)} height={H - 2 * PAD} fill="rgba(251,113,133,0.08)" />
        <line x1={PAD} x2={W - PAD} y1={H - PAD} y2={H - PAD} stroke="rgba(255,255,255,0.12)" />
        {area && <path d={area} fill={color} opacity="0.14" />}
        {d && <path d={d} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />}
        {pts.length > 0 && <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r="4" fill={color} />}
      </svg>
    </div>
  );
}

export default function Autoscale() {
  const data = useReplayData<AutoscaleData>("autoscale");
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const raf = useRef(0);
  const SPEED = 6;

  const samples = data?.samples ?? [];
  const end = samples.length ? samples[samples.length - 1].t : 0;

  useEffect(() => {
    if (!playing || !end) return;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      setT((prev) => {
        const next = prev + dt * SPEED;
        if (next >= end) {
          setPlaying(false);
          return end;
        }
        return next;
      });
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [playing, end]);

  const start = () => {
    if (t >= end) setT(0);
    setPlaying(true);
  };

  const idx = data ? Math.min(samples.length - 1, Math.floor(t / data.interval_s)) : 0;
  const cur = samples[idx];
  const pods = Math.round(cur?.pods ?? 1);
  const s = data?.summary;
  const burst: [number, number] = s && data ? [Math.floor(s.load_starts_at / data.interval_s), Math.floor((s.load_starts_at + s.burst_seconds) / data.interval_s)] : [0, 0];

  return (
    <section id="scale" className="relative px-6 py-28">
      <div className="mx-auto max-w-6xl">
        <SectionHeading eyebrow="Autoscaling" title={<>The pods <span className="gradient-text">multiply</span> when traffic does.</>}>
          KEDA reads Kafka consumer lag and the incoming message rate, and Kubernetes adds inference pods to match.
          This is a real 90-second burst of 20,000 events per second against a local cluster.
        </SectionHeading>
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <ReplayBadge label="Replay of a real run · 20,000 events/s" />
          <MagneticButton onClick={start} cursor="Go" className="!py-2.5">
            {playing ? "Running…" : t >= end && end ? "Replay the burst" : t > 0 ? "Resume" : "Send traffic burst"}
          </MagneticButton>
          {playing && (
            <MagneticButton variant="ghost" onClick={() => setPlaying(false)} cursor="Pause" className="!px-4 !py-2.5">
              Pause
            </MagneticButton>
          )}
          <input
            type="range"
            min={0}
            max={end || 1}
            step={0.5}
            value={t}
            onChange={(e) => {
              setPlaying(false);
              setT(Number(e.target.value));
            }}
            aria-label="Scrub through the recorded run"
            className="ml-auto w-full accent-[#5eead4] sm:w-64"
          />
        </div>
        <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
          <div className="glass space-y-5 rounded-3xl p-5">
            <Chart values={samples.map((x) => x.lag)} max={Math.max(1, ...samples.map((x) => x.lag ?? 0))} color="#fb7185" label="Consumer lag (messages behind)" unit="msgs" upTo={idx} burst={burst} />
            <Chart values={samples.map((x) => x.pods)} max={12} step color="#a78bfa" label="Inference pods" unit="pods" upTo={idx} burst={burst} />
            <Chart values={samples.map((x) => x.throughput)} max={Math.max(1, ...samples.map((x) => x.throughput ?? 0))} color="#5eead4" label="Throughput (events scored per second)" unit="/s" upTo={idx} burst={burst} />
          </div>
          <div className="space-y-6">
            <div className="glass rounded-3xl p-5">
              <div className="mb-3 flex items-baseline justify-between">
                <h3 className="font-mono text-xs uppercase tracking-wider text-muted">Kubernetes pods</h3>
                <p className="font-mono text-xs text-muted">t = {Math.round(t)}s</p>
              </div>
              <div className="grid grid-cols-4 gap-2.5">
                {Array.from({ length: 12 }, (_, i) => {
                  const on = i < pods;
                  return (
                    <motion.div
                      key={i}
                      animate={on ? { scale: 1, opacity: 1 } : { scale: 0.86, opacity: 0.35 }}
                      transition={{ type: "spring", stiffness: 320, damping: 18 }}
                      className={`flex aspect-square items-center justify-center rounded-xl border font-mono text-[11px] ${on ? "border-violet/70 bg-violet/20 text-violet shadow-[0_0_24px_-6px_rgba(167,139,250,0.9)]" : "border-line text-muted"}`}
                    >
                      {on ? `pod ${i + 1}` : "·"}
                    </motion.div>
                  );
                })}
              </div>
              <p className="mt-3 text-sm text-muted">12 slots = the 12 Kafka partitions. A partition is read by at most one pod.</p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {[
                ["Pods", String(pods)],
                ["Lag", Math.round(cur?.lag ?? 0).toLocaleString()],
                ["Events / s", Math.round(cur?.throughput ?? 0).toLocaleString()],
                ["p95 latency", cur?.p95 != null ? `${cur.p95.toFixed(2)} s` : "–"],
              ].map(([k, v]) => (
                <div key={k} className="glass rounded-2xl p-4">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-muted">{k}</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">{v}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
        {s && (
          <p className="mt-6 text-sm leading-relaxed text-muted">
            Measured on a laptop-hosted kind cluster: lag peaked at {s.max_lag.toLocaleString()} messages, scaled out to {s.peak_pods} pods,
            then held ~{s.steady_throughput.toLocaleString()} events/s at a median p95 latency of {s.steady_p95_s.toFixed(2)} s once caught up.
          </p>
        )}
      </div>
    </section>
  );
}
