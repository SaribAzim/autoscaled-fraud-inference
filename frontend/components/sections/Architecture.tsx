"use client";

import { useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import SectionHeading from "@/components/ui/SectionHeading";

type Kind = "service" | "topic" | "store" | "scale" | "obs";
type Node = { id: string; label: string; sub: string; x: number; y: number; w: number; h: number; kind: Kind; desc: string };

const nodes: Node[] = [
  { id: "src", label: "Replayer", sub: "transaction source", x: 10, y: 220, w: 150, h: 64, kind: "service", desc: "Plays transactions into Kafka at any rate, from a trickle to 20,000 per second. Keyed by card, so each card's events stay in order." },
  { id: "topic", label: "transactions", sub: "Kafka · 12 partitions", x: 220, y: 220, w: 160, h: 64, kind: "topic", desc: "The Kafka topic every payment goes through. 12 partitions means up to 12 pods can score in parallel." },
  { id: "infer", label: "Inference pods", sub: "×1 … ×12", x: 450, y: 196, w: 170, h: 112, kind: "service", desc: "Each pod reads a batch, builds per-card features, scores it with XGBoost and publishes the result. Pods are stateless, so Kubernetes can add and remove them freely." },
  { id: "keda", label: "KEDA", sub: "autoscaler", x: 450, y: 30, w: 170, h: 64, kind: "scale", desc: "Watches consumer lag and the incoming message rate, and tells Kubernetes how many inference pods to run." },
  { id: "redis", label: "Redis", sub: "card history", x: 450, y: 400, w: 170, h: 64, kind: "store", desc: "Holds each card's recent behavior (velocity, average amount, last location). Keeping it here is what makes the pods stateless." },
  { id: "scores", label: "scores", sub: "every result", x: 700, y: 110, w: 150, h: 60, kind: "topic", desc: "Every scored transaction, including the features used. The drift monitor reads this." },
  { id: "alerts", label: "fraud-alerts", sub: "score ≥ threshold", x: 700, y: 222, w: 150, h: 60, kind: "topic", desc: "Only transactions above the decision threshold, with plain-language reasons such as impossible travel." },
  { id: "dlq", label: "transactions.dlq", sub: "dead letters", x: 700, y: 334, w: 150, h: 60, kind: "topic", desc: "Malformed events land here with the error attached instead of crashing the pipeline." },
  { id: "drift", label: "Drift monitor", sub: "PSI vs training", x: 930, y: 110, w: 160, h: 60, kind: "service", desc: "Compares live scores and features with the training baseline and flags when the data starts to look different." },
  { id: "api", label: "Alerts API", sub: "FastAPI", x: 930, y: 222, w: 160, h: 60, kind: "service", desc: "Stores alerts and serves them to dashboards, deduplicated so Kafka's at-least-once delivery is harmless." },
  { id: "pg", label: "Postgres", sub: "alert history", x: 930, y: 334, w: 160, h: 60, kind: "store", desc: "Durable storage for every alert that was raised." },
  { id: "prom", label: "Prometheus + Grafana", sub: "metrics", x: 700, y: 430, w: 230, h: 60, kind: "obs", desc: "Scrapes lag, throughput, latency and drift from every service and draws the dashboards." },
];

type Edge = { from: string; to: string; dashed?: boolean; label?: string };
const edges: Edge[] = [
  { from: "src", to: "topic" },
  { from: "topic", to: "infer" },
  { from: "infer", to: "redis" },
  { from: "infer", to: "scores" },
  { from: "infer", to: "alerts" },
  { from: "infer", to: "dlq" },
  { from: "scores", to: "drift" },
  { from: "alerts", to: "api" },
  { from: "api", to: "pg" },
  { from: "topic", to: "keda", dashed: true, label: "lag" },
  { from: "keda", to: "infer", dashed: true, label: "scales" },
  { from: "infer", to: "prom", dashed: true, label: "metrics" },
];

const palette: Record<Kind, { fill: string; stroke: string }> = {
  service: { fill: "rgba(96,165,250,0.12)", stroke: "#60a5fa" },
  topic: { fill: "rgba(251,146,60,0.12)", stroke: "#fb923c" },
  store: { fill: "rgba(134,239,172,0.12)", stroke: "#86efac" },
  scale: { fill: "rgba(167,139,250,0.16)", stroke: "#a78bfa" },
  obs: { fill: "rgba(148,163,184,0.12)", stroke: "#94a3b8" },
};

const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
const center = (n: Node) => ({ x: n.x + n.w / 2, y: n.y + n.h / 2 });

function anchor(a: Node, b: Node) {
  const ca = center(a), cb = center(b);
  const dx = cb.x - ca.x, dy = cb.y - ca.y;
  if (Math.abs(dx) * a.h > Math.abs(dy) * a.w) return { x: ca.x + Math.sign(dx) * a.w / 2, y: ca.y + (dy / Math.abs(dx)) * (a.w / 2) * 0.35 };
  return { x: ca.x + (dx / Math.abs(dy)) * (a.h / 2) * 0.35, y: ca.y + Math.sign(dy) * a.h / 2 };
}

function pathFor(e: Edge) {
  const a = byId[e.from], b = byId[e.to];
  const p = anchor(a, b), q = anchor(b, a);
  const mx = (p.x + q.x) / 2, my = (p.y + q.y) / 2;
  const horizontal = Math.abs(q.x - p.x) > Math.abs(q.y - p.y);
  const c1 = horizontal ? { x: mx, y: p.y } : { x: p.x, y: my };
  const c2 = horizontal ? { x: mx, y: q.y } : { x: q.x, y: my };
  return { d: `M ${p.x} ${p.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${q.x} ${q.y}`, mid: { x: mx, y: my } };
}

export default function Architecture() {
  const [active, setActive] = useState<string>("infer");
  const reduce = useReducedMotion();
  const sel = byId[active];
  const linked = new Set(edges.filter((e) => e.from === active || e.to === active).flatMap((e) => [e.from, e.to]));

  return (
    <section id="how" className="relative px-6 py-28">
      <div className="mx-auto max-w-6xl">
        <SectionHeading eyebrow="How it works" title={<>One event, followed from <span className="gradient-text">arrival to alert</span>.</>}>
          Hover or tap any box. Dots show data moving; dashed lines are control and metrics.
        </SectionHeading>
        <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
          <div className="glass overflow-x-auto rounded-3xl p-3">
            <svg viewBox="0 0 1110 510" className="min-w-[720px] w-full" role="img" aria-label="Architecture diagram of the fraud inference pipeline">
              <defs>
                <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M0 0L10 5L0 10z" fill="#8a94ad" />
                </marker>
              </defs>
              {edges.map((e, i) => {
                const { d, mid } = pathFor(e);
                const hot = e.from === active || e.to === active;
                return (
                  <g key={i} opacity={hot ? 1 : 0.35} style={{ transition: "opacity .25s" }}>
                    <path id={`e${i}`} d={d} fill="none" stroke={hot ? "#5eead4" : "#8a94ad"} strokeWidth={hot ? 2 : 1.3} strokeDasharray={e.dashed ? "5 5" : undefined} markerEnd="url(#arrow)" />
                    {e.label && (
                      <text x={mid.x} y={mid.y - 7} textAnchor="middle" fontSize="13" fill="#8a94ad" fontStyle="italic">
                        {e.label}
                      </text>
                    )}
                    {!e.dashed && !reduce && (
                      <circle r="3.5" fill="#5eead4">
                        <animateMotion dur={`${2.4 + (i % 4) * 0.4}s`} repeatCount="indefinite" begin={`${(i % 5) * 0.35}s`}>
                          <mpath href={`#e${i}`} />
                        </animateMotion>
                      </circle>
                    )}
                  </g>
                );
              })}
              {nodes.map((n) => {
                const c = palette[n.kind];
                const on = n.id === active;
                const dim = !on && !linked.has(n.id);
                return (
                  <g
                    key={n.id}
                    tabIndex={0}
                    role="button"
                    aria-label={`${n.label}: ${n.sub}`}
                    data-cursor="Explore"
                    onPointerEnter={() => setActive(n.id)}
                    onFocus={() => setActive(n.id)}
                    onClick={() => setActive(n.id)}
                    style={{ cursor: "pointer", opacity: dim ? 0.55 : 1, transition: "opacity .25s", outline: "none" }}
                  >
                    <rect x={n.x} y={n.y} width={n.w} height={n.h} rx="14" fill={c.fill} stroke={on ? "#5eead4" : c.stroke} strokeWidth={on ? 2.5 : 1.4} />
                    <text x={n.x + n.w / 2} y={n.y + n.h / 2 - 3} textAnchor="middle" fontSize="18" fontWeight="600" fill="#e8ecf6">
                      {n.label}
                    </text>
                    <text x={n.x + n.w / 2} y={n.y + n.h / 2 + 15} textAnchor="middle" fontSize="13.5" fill="#8a94ad">
                      {n.sub}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
          <div className="glass relative min-h-[14rem] rounded-3xl p-6 lg:sticky lg:top-24 lg:self-start">
            <AnimatePresence mode="wait">
              <motion.div key={sel.id} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.25 }}>
                <span className="inline-block rounded-full px-2.5 py-1 font-mono text-[11px]" style={{ background: palette[sel.kind].fill, color: palette[sel.kind].stroke }}>
                  {sel.kind}
                </span>
                <h3 className="mt-3 text-xl font-semibold">{sel.label}</h3>
                <p className="mt-1 text-sm text-muted">{sel.sub}</p>
                <p className="mt-4 leading-relaxed text-text/90">{sel.desc}</p>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </div>
    </section>
  );
}
