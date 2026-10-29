"use client";

import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import SectionHeading from "@/components/ui/SectionHeading";
import ReplayBadge from "@/components/ui/ReplayBadge";
import MagneticButton from "@/components/ui/MagneticButton";
import { useReplayData } from "@/hooks/useReplay";
import type { DriftData } from "@/lib/replay";

const MAX = 1.2;

function Gauge({ value, label, threshold }: { value: number; label: string; threshold: number }) {
  const frac = Math.min(value / MAX, 1);
  const angle = -90 + frac * 180;
  const hot = value > threshold;
  const arc = (a0: number, a1: number, r: number) => {
    const p = (a: number) => [100 + r * Math.cos(((a - 180) * Math.PI) / 180), 100 + r * Math.sin(((a - 180) * Math.PI) / 180)];
    const [x0, y0] = p(a0), [x1, y1] = p(a1);
    return `M ${x0} ${y0} A ${r} ${r} 0 0 1 ${x1} ${y1}`;
  };
  const toAngle = (v: number) => (Math.min(v, MAX) / MAX) * 180;
  return (
    <div className={`glass rounded-3xl p-5 transition-colors ${hot ? "border-danger/60" : ""}`}>
      <svg viewBox="0 0 200 120" className="mx-auto w-full max-w-xs" role="img" aria-label={`${label} PSI ${value.toFixed(2)}`}>
        <path d={arc(0, toAngle(0.1), 80)} stroke="#86efac" strokeWidth="12" fill="none" opacity="0.55" />
        <path d={arc(toAngle(0.1), toAngle(threshold), 80)} stroke="#fbbf24" strokeWidth="12" fill="none" opacity="0.55" />
        <path d={arc(toAngle(threshold), 180, 80)} stroke="#fb7185" strokeWidth="12" fill="none" opacity="0.55" />
        <g style={{ transform: `rotate(${angle}deg)`, transformOrigin: "100px 100px", transition: "transform 0.9s cubic-bezier(0.34, 1.4, 0.5, 1)" }}>
          <line x1="100" y1="100" x2="100" y2="34" stroke={hot ? "#fb7185" : "#5eead4"} strokeWidth="3" strokeLinecap="round" />
        </g>
        <circle cx="100" cy="100" r="6" fill="#e8ecf6" />
      </svg>
      <p className="-mt-2 text-center font-mono text-xs uppercase tracking-wider text-muted">{label}</p>
      <p className={`text-center text-3xl font-semibold tabular-nums ${hot ? "text-danger" : "text-text"}`}>{value.toFixed(2)}</p>
    </div>
  );
}

export default function Drift() {
  const data = useReplayData<DriftData>("drift");
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const raf = useRef(0);
  const samples = data?.samples ?? [];
  const end = samples.length ? samples[samples.length - 1].t : 0;
  const SPEED = 8;
  // start a few seconds before the shift so the viewer sees the "normal" state first
  const begin = data ? Math.max(0, data.shift_detected_at - 30) : 0;

  useEffect(() => {
    if (!playing || !end) return;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      setT((p) => {
        const n = p + dt * SPEED;
        if (n >= end) {
          setPlaying(false);
          return end;
        }
        return n;
      });
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [playing, end]);

  const idx = data ? Math.min(samples.length - 1, Math.floor(t / data.interval_s)) : 0;
  const cur = samples[idx];
  const amount = cur?.psi_amount ?? 0;
  const score = cur?.psi_score ?? 0;
  const threshold = data?.threshold ?? 0.25;
  const drifting = amount > threshold;

  return (
    <section id="drift" className="relative px-6 py-28">
      <div className="mx-auto max-w-6xl">
        <SectionHeading eyebrow="Drift monitoring" title={<>Notice when the world <span className="gradient-text">changes</span>.</>}>
          Fraudsters adapt. The monitor compares live data with what the model was trained on using the Population
          Stability Index (PSI): under 0.1 is stable, over 0.25 means it is time to investigate.
        </SectionHeading>
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <ReplayBadge />
          <MagneticButton
            onClick={() => {
              setT(begin);
              setPlaying(true);
            }}
            cursor="Shift"
            className="!py-2.5"
          >
            {playing ? "Replaying…" : "Shift the data"}
          </MagneticButton>
        </div>
        <div className="grid gap-6 md:grid-cols-[1fr_1fr_1.2fr]">
          <Gauge value={amount} label="amount PSI" threshold={threshold} />
          <Gauge value={score} label="model score PSI" threshold={threshold} />
          <div className={`glass flex flex-col justify-center rounded-3xl p-6 transition-colors ${drifting ? "border-danger/60 bg-danger/10" : ""}`}>
            <p className="font-mono text-[11px] uppercase tracking-wider text-muted">Status</p>
            <motion.p key={String(drifting)} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={`mt-2 text-2xl font-semibold ${drifting ? "text-danger" : "text-ok"}`}>
              {drifting ? "Drift detected" : t > 0 || playing ? "Stable" : "Press the button"}
            </motion.p>
            <p className="mt-3 text-sm leading-relaxed text-muted">
              {drifting
                ? "Transaction amounts are now about 3× larger than anything seen in training, so the amount distribution has shifted far past the 0.25 alert line."
                : "Live amounts, velocity and locations still match the training baseline."}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
