"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import SectionHeading from "@/components/ui/SectionHeading";
import ReplayBadge from "@/components/ui/ReplayBadge";
import MagneticButton from "@/components/ui/MagneticButton";
import { useReplayData } from "@/hooks/useReplay";
import type { StreamData, StreamEvent } from "@/lib/replay";

const money = (n: number) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function TxnRow({ e }: { e: StreamEvent }) {
  return (
    <motion.li
      layout
      initial={{ opacity: 0, x: -40, scale: 0.96 }}
      animate={{ opacity: 1, x: 0, scale: 1 }}
      exit={{ opacity: 0, x: 40 }}
      transition={{ type: "spring", stiffness: 380, damping: 32 }}
      className={`glass flex items-center gap-4 rounded-xl px-4 py-3 ${e.alert ? "border-danger/60 bg-danger/10" : ""}`}
    >
      <div className="min-w-0 flex-1">
        <p className="truncate font-mono text-xs text-muted">
          {e.card} · {e.category.replace("_", " ")}
        </p>
        <p className="font-semibold tabular-nums">{money(e.amount)}</p>
      </div>
      <div className="w-24">
        <div className="mb-1 flex justify-between font-mono text-[10px] text-muted">
          <span>risk</span>
          <span className={e.alert ? "text-danger" : ""}>{e.score.toFixed(2)}</span>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-white/10">
          <motion.div
            className={`h-full rounded-full ${e.alert ? "bg-danger" : "bg-accent"}`}
            initial={{ width: 0 }}
            animate={{ width: `${Math.max(e.score, 0.03) * 100}%` }}
            transition={{ duration: 0.5 }}
          />
        </div>
      </div>
    </motion.li>
  );
}

function AlertCard({ e }: { e: StreamEvent }) {
  const [flipped, setFlipped] = useState(false);
  return (
    <motion.li layout initial={{ opacity: 0, y: -30, rotate: -2 }} animate={{ opacity: 1, y: 0, rotate: 0 }} exit={{ opacity: 0, scale: 0.9 }} transition={{ type: "spring", stiffness: 300, damping: 26 }}>
      <button
        type="button"
        onClick={() => setFlipped((f) => !f)}
        aria-pressed={flipped}
        aria-label={`Alert on card ${e.card}, ${money(e.amount)}. Click to flip.`}
        data-cursor="Flip"
        className="flip-scene block h-28 w-full text-left"
      >
        <div className="flip-card relative h-full w-full" data-flipped={flipped}>
          <div className="flip-face absolute inset-0 flex items-center justify-between rounded-xl border border-danger/50 bg-gradient-to-br from-danger/20 to-danger/5 p-4">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-wider text-danger">Fraud alert</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{money(e.amount)}</p>
              <p className="font-mono text-xs text-muted">{e.card} · {e.category.replace("_", " ")}</p>
            </div>
            <div className="text-right">
              <p className="font-mono text-[11px] text-muted">score</p>
              <p className="text-3xl font-semibold tabular-nums text-danger">{e.score.toFixed(2)}</p>
            </div>
          </div>
          <div className="flip-face flip-back absolute inset-0 overflow-hidden rounded-xl border border-line bg-[#0e1424] p-4">
            <p className="font-mono text-[11px] uppercase tracking-wider text-accent">Why it was flagged</p>
            <ul className="mt-1.5 space-y-0.5 text-sm text-text/90">
              {e.reasons.slice(0, 3).map((r) => (
                <li key={r} className="truncate">• {r}</li>
              ))}
            </ul>
            <p className={`mt-1.5 font-mono text-[11px] ${e.fraud ? "text-ok" : "text-muted"}`}>
              ground truth: {e.fraud ? "real fraud ✓" : "false alarm"}
            </p>
          </div>
        </div>
      </button>
    </motion.li>
  );
}

export default function LiveStream() {
  const data = useReplayData<StreamData>("stream");
  const [feed, setFeed] = useState<StreamEvent[]>([]);
  const [alerts, setAlerts] = useState<StreamEvent[]>([]);
  const [stats, setStats] = useState({ scored: 0, alerts: 0, hits: 0 });
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  const idx = useRef(0);
  const section = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = section.current;
    if (!el) return;
    const io = new IntersectionObserver(([en]) => setVisible(en.isIntersecting), { threshold: 0.15 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!data) return;
    const first = data.events.findIndex((e) => e.alert);
    idx.current = Math.max(0, first - 4); // start just before the first alert so the demo is lively
  }, [data]);

  useEffect(() => {
    if (!data || !playing || !visible) return;
    const timer = setInterval(() => {
      const e = data.events[idx.current % data.events.length];
      idx.current += 1;
      setFeed((f) => [e, ...f].slice(0, 6));
      setStats((s) => ({ scored: s.scored + 1, alerts: s.alerts + (e.alert ? 1 : 0), hits: s.hits + (e.alert && e.fraud ? 1 : 0) }));
      if (e.alert) setAlerts((a) => [e, ...a].slice(0, 4));
    }, 520 / speed);
    return () => clearInterval(timer);
  }, [data, playing, visible, speed]);

  const precision = stats.alerts ? Math.round((stats.hits / stats.alerts) * 100) : null;

  return (
    <section id="live" ref={section} className="relative px-6 py-28">
      <div className="mx-auto max-w-6xl">
        <SectionHeading eyebrow="Live stream" title={<>Every payment gets a <span className="gradient-text">risk score</span>.</>}>
          Real scores from the trained model, replayed from the held-out test period. Suspicious payments jump to the
          right and flip over to show why.
        </SectionHeading>
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <ReplayBadge />
          <MagneticButton variant="ghost" onClick={() => setPlaying((p) => !p)} cursor={playing ? "Pause" : "Play"} className="!px-4 !py-2">
            {playing ? "Pause" : "Play"}
          </MagneticButton>
          {[1, 2, 4].map((s) => (
            <button
              key={s}
              onClick={() => setSpeed(s)}
              className={`rounded-full border px-3 py-1.5 font-mono text-xs transition-colors ${speed === s ? "border-accent text-accent" : "border-line text-muted hover:text-text"}`}
            >
              {s}×
            </button>
          ))}
          <div className="ml-auto flex gap-6 font-mono text-xs text-muted">
            <span>scored <b className="text-text tabular-nums">{stats.scored}</b></span>
            <span>alerts <b className="text-danger tabular-nums">{stats.alerts}</b></span>
            <span>precision <b className="text-ok tabular-nums">{precision === null ? "–" : `${precision}%`}</b></span>
          </div>
        </div>
        <div className="grid gap-6 md:grid-cols-2">
          <div>
            <h3 className="mb-3 font-mono text-xs uppercase tracking-wider text-muted">Incoming transactions</h3>
            <ul className="space-y-2.5">
              <AnimatePresence initial={false}>{feed.map((e) => <TxnRow key={e.id} e={e} />)}</AnimatePresence>
            </ul>
          </div>
          <div>
            <h3 className="mb-3 font-mono text-xs uppercase tracking-wider text-danger">Alerts · click a card to flip it</h3>
            <ul className="space-y-3">
              <AnimatePresence initial={false}>{alerts.map((e) => <AlertCard key={e.id} e={e} />)}</AnimatePresence>
            </ul>
            {alerts.length === 0 && <p className="text-sm text-muted">Waiting for the first suspicious payment…</p>}
          </div>
        </div>
      </div>
    </section>
  );
}
