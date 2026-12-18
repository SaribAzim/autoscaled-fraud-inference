"use client";

import { useState } from "react";
import DataTable from "@/components/ui/DataTable";
import LineChart from "@/components/ui/LineChart";
import Panel from "@/components/ui/Panel";
import Section from "@/components/ui/Section";
import type { DriftData } from "@/lib/replay";
import json from "@/public/replay/drift.json";

const { samples, shift_detected_at: detected, threshold } = json as DriftData;
const before = samples.filter((x) => x.t < detected - 10).map((x) => x.psi_amount ?? 0);
const peak = Math.max(...samples.map((x) => x.psi_amount ?? 0));
const scorePeak = Math.max(...samples.map((x) => x.psi_score ?? 0));

export default function Drift() {
  const [hover, setHover] = useState<number | null>(null);
  return (
    <Section
      id="drift"
      shaded
      title="Drift monitoring"
      intro="A model loses accuracy when live payments stop resembling the data it learned from. The monitor compares the two every ten seconds using the population stability index (PSI), where 0 means no difference."
    >
      <div className="grid gap-6 lg:grid-cols-[1.7fr_1fr]">
        <Panel className="p-5">
          <LineChart
            label="Difference from the reference data (PSI)"
            times={samples.map((x) => x.t)}
            height={260}
            format={(v) => v.toFixed(2)}
            limit={{ value: threshold, label: `Alert above ${threshold}` }}
            hover={hover}
            onHover={setHover}
            series={[
              { name: "Payment amount", color: "var(--accent)", values: samples.map((x) => x.psi_amount) },
              { name: "Model score", color: "var(--series2)", values: samples.map((x) => x.psi_score) },
            ]}
          />
        </Panel>
        <div className="space-y-3 text-sm text-muted">
          <h3 className="text-base font-semibold text-text">What the test shows</h3>
          <p>
            Normal payments stay below {(Math.ceil(Math.max(...before) * 100) / 100).toFixed(2)}. Then every amount is
            tripled and 40% of payments switch to another product type.
          </p>
          <p>
            The alert is raised {Math.round(detected)} seconds into the recording, and the amount index reaches{" "}
            {peak.toFixed(2)}.
          </p>
          <p>
            The distribution of model scores barely moves ({scorePeak.toFixed(2)} at most). Watching scores alone would
            have missed this change, which is why the input data is monitored too.
          </p>
        </div>
      </div>
      <DataTable
        head={["Time (s)", "Payment amount PSI", "Model score PSI"]}
        rows={samples.map((x) => [Math.round(x.t), x.psi_amount?.toFixed(3) ?? "–", x.psi_score?.toFixed(3) ?? "–"])}
      />
    </Section>
  );
}
