"use client";

import { useState } from "react";
import DataTable from "@/components/ui/DataTable";
import LineChart from "@/components/ui/LineChart";
import Panel from "@/components/ui/Panel";
import Section from "@/components/ui/Section";
import type { AutoscaleData } from "@/lib/replay";
import json from "@/public/replay/autoscale.json";

const { samples, summary: s } = json as AutoscaleData;
const times = samples.map((x) => x.t);
const whole = (v: number) => Math.round(v).toLocaleString("en-US");
const band = { from: s.load_starts_at, to: s.load_starts_at + s.burst_seconds };
const blue = "var(--accent)";

const timeline = [
  ["Load begins", s.load_starts_at, "One pod is running"],
  ["Backlog peaks", s.max_lag_at, `${whole(s.max_lag)} payments waiting`],
  ["All pods running", s.peak_pods_at, `${s.peak_pods} pods, one per Kafka partition`],
  ["Backlog cleared", s.lag_recovered_at, "Fewer than 5,000 payments waiting"],
  ["Scaled back in", s.scale_in_complete_at, "One pod remains"],
] as const;

export default function Autoscale() {
  const [hover, setHover] = useState<number | null>(null);
  const shared = { times, band, hover, onHover: setHover };
  return (
    <Section
      id="autoscaling"
      shaded
      title="Autoscaling under load"
      intro={`A ${s.burst_seconds}-second load test at ${whole(s.burst_rate_per_s)} payments per second, starting from a single pod. KEDA reads the Kafka backlog and the incoming message rate and sets the number of pods.`}
    >
      <div className="grid gap-6 lg:grid-cols-[1.7fr_1fr]">
        <Panel className="space-y-8 p-5">
          <LineChart {...shared} band={{ ...band, label: "Load applied (shaded)" }} label="Payments waiting to be scored" format={whole} series={[{ name: "Waiting", color: blue, values: samples.map((x) => x.lag) }]} />
          <LineChart {...shared} label="Scoring pods" step max={12} format={whole} series={[{ name: "Pods", color: blue, values: samples.map((x) => x.pods) }]} />
          <LineChart {...shared} label="Payments scored per second" format={whole} series={[{ name: "Scored", color: blue, values: samples.map((x) => x.throughput) }]} />
          <LineChart {...shared} label="95th-percentile delay" format={(v) => `${v.toFixed(v > 0 && v < 10 ? 2 : 0)} s`} series={[{ name: "Delay", color: blue, values: samples.map((x) => x.p95) }]} />
        </Panel>
        <div>
          <h3 className="font-semibold">What happened</h3>
          <ol className="mt-3 border-t border-line">
            {timeline.map(([name, t, note]) => (
              <li key={name} className="grid grid-cols-[4rem_1fr] gap-3 border-b border-line py-3 text-sm">
                <span className="tabular-nums text-muted">{t === null ? "–" : `${Math.round(t)} s`}</span>
                <span><span className="font-medium">{name}</span><span className="block text-muted">{note}</span></span>
              </li>
            ))}
          </ol>
          <p className="mt-5 text-sm text-muted">
            New pods take time to start, so payments queue during the first minute and the delay climbs to nearly 30
            seconds. Once the backlog clears, the system holds about {whole(Math.round(s.steady_throughput / 100) * 100)} payments per second with a
            95th-percentile delay of {s.steady_p95_s.toFixed(2)} seconds.
          </p>
          <p className="mt-3 text-sm text-muted">Measured on a local 12-core laptop cluster with one Kafka broker.</p>
        </div>
      </div>
      <DataTable
        head={["Time (s)", "Waiting", "Pods", "Scored per second", "p95 delay (s)"]}
        rows={samples.map((x) => [Math.round(x.t), whole(x.lag ?? 0), x.pods ?? "–", whole(x.throughput ?? 0), x.p95?.toFixed(2) ?? "–"])}
      />
    </Section>
  );
}
