"use client";

import SectionHeading from "@/components/ui/SectionHeading";
import TiltCard from "@/components/ui/TiltCard";
import Reveal from "@/components/ui/Reveal";

const stack = [
  ["Apache Kafka", "Carries every transaction, score and alert as an ordered stream, partitioned by card.", "#fb923c"],
  ["Strimzi", "Runs Kafka on Kubernetes as declarative resources: the cluster and its topics are YAML.", "#fb923c"],
  ["Kubernetes", "Schedules, heals and scales every component. Local cluster via kind.", "#60a5fa"],
  ["KEDA", "Scales inference pods on Kafka lag and incoming message rate.", "#a78bfa"],
  ["XGBoost", "Gradient-boosted model trained with a time-based split on imbalanced data.", "#5eead4"],
  ["Redis", "Per-card behavioral state, so inference pods stay stateless.", "#fb7185"],
  ["PostgreSQL", "Durable alert history, deduplicated for at-least-once delivery.", "#86efac"],
  ["FastAPI", "Alerts API with a server-sent-events stream.", "#5eead4"],
  ["Prometheus + Grafana", "Lag, throughput, latency, replicas and drift on one dashboard.", "#fbbf24"],
  ["MLflow", "Experiment tracking for training runs and metrics.", "#60a5fa"],
] as const;

export default function Stack() {
  return (
    <section id="stack" className="relative px-6 py-28">
      <div className="mx-auto max-w-6xl">
        <SectionHeading eyebrow="The stack" title={<>Everything is <span className="gradient-text">free and open source</span>.</>} />
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {stack.map(([name, role, color], i) => (
            <Reveal key={name} delay={(i % 3) * 0.08}>
              <TiltCard className="h-full p-6">
                <div className="mb-4 h-1.5 w-10 rounded-full" style={{ background: color }} />
                <h3 className="text-lg font-semibold">{name}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{role}</p>
              </TiltCard>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
