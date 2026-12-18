"use client";

import { useState } from "react";
import Panel from "@/components/ui/Panel";
import Section from "@/components/ui/Section";

type Kind = "service" | "topic" | "store" | "scale" | "obs";
type Node = { id: string; label: string; sub: string; x: number; y: number; w: number; h: number; kind: Kind; desc: string };

const nodes: Node[] = [
  { id: "src", label: "Replayer", sub: "transaction source", x: 10, y: 220, w: 150, h: 64, kind: "service", desc: "Sends recorded payments into Kafka at a chosen rate, from a trickle to 20,000 per second. It stands in for a payment gateway." },
  { id: "topic", label: "transactions", sub: "Kafka · 12 partitions", x: 220, y: 220, w: 160, h: 64, kind: "topic", desc: "Every payment enters here. Payments are partitioned by card, so each card stays in order. The 12 partitions allow up to 12 pods to score in parallel." },
  { id: "infer", label: "Scoring pods", sub: "1 to 12", x: 450, y: 196, w: 170, h: 112, kind: "service", desc: "Each pod reads a batch, builds features, scores it with XGBoost and publishes the results. Pods hold no state of their own, so they can be added or removed at any time." },
  { id: "keda", label: "KEDA", sub: "autoscaler", x: 450, y: 30, w: 170, h: 64, kind: "scale", desc: "Watches the backlog and the incoming message rate, and tells Kubernetes how many scoring pods to run." },
  { id: "redis", label: "Redis", sub: "card history", x: 450, y: 400, w: 170, h: 64, kind: "store", desc: "Holds each card's recent activity: payment counts, totals and typical amount. Keeping it outside the pods is what lets them scale freely." },
  { id: "scores", label: "scores", sub: "every result", x: 700, y: 110, w: 150, h: 60, kind: "topic", desc: "Every scored payment, with the inputs the drift monitor needs." },
  { id: "alerts", label: "fraud-alerts", sub: "score ≥ threshold", x: 700, y: 222, w: 150, h: 60, kind: "topic", desc: "Payments at or above the alert threshold, each with its reasons and the factors that raised the score most." },
  { id: "dlq", label: "transactions.dlq", sub: "dead letters", x: 700, y: 334, w: 150, h: 60, kind: "topic", desc: "Malformed payments are set aside here with the error attached, so they never stop the pipeline." },
  { id: "drift", label: "Drift monitor", sub: "live vs reference data", x: 930, y: 110, w: 160, h: 60, kind: "service", desc: "Compares live scores and inputs with the reference data and reports when they diverge." },
  { id: "api", label: "Alerts API", sub: "FastAPI", x: 930, y: 222, w: 160, h: 60, kind: "service", desc: "Stores alerts and serves them to other systems. Duplicates are removed by transaction ID." },
  { id: "pg", label: "Postgres", sub: "alert history", x: 930, y: 334, w: 160, h: 60, kind: "store", desc: "Permanent record of every alert." },
  { id: "prom", label: "Prometheus + Grafana", sub: "metrics", x: 700, y: 430, w: 230, h: 60, kind: "obs", desc: "Collects backlog, throughput, delay and drift from every service and charts them." },
];

// `path` and `at` (label position) are set where a routed line reads better than a direct one.
type Edge = { from: string; to: string; dashed?: boolean; label?: string; path?: string; at?: [number, number] };
const edges: Edge[] = [
  { from: "src", to: "topic" },
  { from: "topic", to: "infer" },
  { from: "infer", to: "redis" },
  { from: "infer", to: "scores", path: "M620 225C660 225 660 140 700 140" },
  { from: "infer", to: "alerts" },
  { from: "infer", to: "dlq", path: "M620 279C660 279 660 364 700 364" },
  { from: "scores", to: "drift" },
  { from: "alerts", to: "api" },
  { from: "api", to: "pg" },
  { from: "topic", to: "keda", dashed: true, label: "backlog and rate", path: "M300 220V62H450", at: [310, 140] },
  { from: "keda", to: "infer", dashed: true, label: "scales", at: [545, 148] },
  { from: "infer", to: "prom", dashed: true, label: "metrics", path: "M600 308V354H640V460H700", at: [648, 422] },
];

const kindName: Record<Kind, string> = {
  service: "Service",
  topic: "Kafka topic",
  store: "Data store",
  scale: "Autoscaler",
  obs: "Monitoring",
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
  return `M ${p.x} ${p.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${q.x} ${q.y}`;
}

export default function Architecture() {
  const [active, setActive] = useState<string>("infer");
  const sel = byId[active];

  return (
    <Section
      id="architecture"
      shaded
      title="Architecture"
      intro="The path of a payment from arrival to alert. Select a component to see what it does. Solid lines carry payments and results; dashed lines carry scaling signals and metrics."
    >
      <Panel>
        <div className="overflow-x-auto p-4">
          <svg viewBox="0 0 1110 510" className="w-full min-w-[760px]" role="group" aria-label="Architecture diagram">
            <defs>
              {["idle", "on"].map((id) => (
                <marker key={id} id={`arrow-${id}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                  <path d="M0 0L10 5L0 10z" fill={id === "on" ? "var(--accent)" : "#8792a1"} />
                </marker>
              ))}
            </defs>
            {edges.map((e) => {
              const d = e.path ?? pathFor(e);
              const on = e.from === active || e.to === active;
              return (
                <g key={`${e.from}-${e.to}`}>
                  <path d={d} fill="none" stroke={on ? "var(--accent)" : "#8792a1"} strokeWidth={on ? 2 : 1.3} strokeDasharray={e.dashed ? "5 5" : undefined} markerEnd={`url(#arrow-${on ? "on" : "idle"})`} />
                  {e.label && e.at && (
                    <text x={e.at[0]} y={e.at[1]} fontSize="14" fill="var(--muted)">
                      {e.label}
                    </text>
                  )}
                </g>
              );
            })}
            {nodes.map((n) => {
              const on = n.id === active;
              return (
                <g
                  key={n.id}
                  tabIndex={0}
                  role="button"
                  aria-pressed={on}
                  aria-label={`${n.label}, ${n.sub}`}
                  className="cursor-pointer"
                  onClick={() => setActive(n.id)}
                  onFocus={() => setActive(n.id)}
                >
                  <rect x={n.x} y={n.y} width={n.w} height={n.h} rx="6" fill={on ? "#eaf1fc" : n.kind === "topic" ? "var(--subtle)" : "#fff"} stroke={on ? "var(--accent)" : "#aab4c0"} strokeWidth={on ? 2 : 1.3} />
                  <text x={n.x + n.w / 2} y={n.y + n.h / 2 - 3} textAnchor="middle" fontSize="17" fontWeight="600" fill="var(--text)">{n.label}</text>
                  <text x={n.x + n.w / 2} y={n.y + n.h / 2 + 16} textAnchor="middle" fontSize="14" fill="var(--muted)">{n.sub}</text>
                </g>
              );
            })}
          </svg>
        </div>
        <div aria-live="polite" className="grid gap-x-8 gap-y-1 border-t border-line p-5 sm:min-h-[6.5rem] sm:grid-cols-[13rem_1fr]">
          <div>
            <h3 className="font-semibold">{sel.label}</h3>
            <p className="text-sm text-muted">{kindName[sel.kind]}</p>
          </div>
          <p className="max-w-[70ch]">{sel.desc}</p>
        </div>
      </Panel>
    </Section>
  );
}
