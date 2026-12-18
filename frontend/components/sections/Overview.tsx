import { REPO_URL } from "@/lib/site";
import type { AutoscaleData, ModelData } from "@/lib/replay";
import autoscaleJson from "@/public/replay/autoscale.json";
import modelJson from "@/public/replay/model.json";

const run = (autoscaleJson as AutoscaleData).summary;
const model = modelJson as unknown as ModelData;
const pct = (v: number) => `${Math.round(v * 100)}%`;

const facts = [
  // rounded: the last digits are measurement noise
  [(Math.round(run.steady_throughput / 100) * 100).toLocaleString("en-US"), "payments scored per second", "Sustained during the load test, on one laptop"],
  [`${run.steady_p95_s.toFixed(2)} s`, "95th-percentile delay", "From sending a payment to its published score"],
  [`1 to ${run.peak_pods}`, "scoring pods", "Added and removed automatically as traffic changed"],
  [pct(model.xgboost.precision), "of alerts were real fraud", `While catching ${pct(model.xgboost.recall)} of all fraud in the test month`],
];

export default function Overview() {
  return (
    <section id="overview">
      <div className="mx-auto grid max-w-6xl gap-12 px-5 py-16 sm:px-8 sm:py-24 lg:grid-cols-[1.15fr_1fr] lg:gap-16">
        <div>
          <h1 className="text-balance text-4xl font-semibold leading-[1.12] tracking-tight sm:text-5xl">
            Fraud scoring that keeps up with payment traffic
          </h1>
          <p className="mt-6 max-w-[58ch] text-lg text-muted">
            A machine learning model scores every card payment as it arrives on a Kafka stream. Kubernetes adds scoring
            capacity when traffic rises and removes it when traffic falls.
          </p>
          <p className="mt-4 max-w-[58ch] text-muted">
            Fraud checks that run in batches flag a payment after the money has moved. Scoring each payment on arrival
            closes that gap, but only if the system stays fast when volume spikes. This project builds and measures that
            system end to end, using real, anonymized e-commerce payments.
          </p>
          <div className="mt-8 flex flex-wrap gap-3 text-sm font-medium">
            <a href="#architecture" className="rounded-md bg-accent px-4 py-2.5 text-white hover:bg-[#174d9f]">See the architecture</a>
            <a href={REPO_URL} className="rounded-md border border-line px-4 py-2.5 hover:bg-subtle">View source code</a>
          </div>
        </div>
        <dl className="self-center border-t border-line">
          {facts.map(([value, name, note]) => (
            <div key={name} className="grid grid-cols-[8rem_1fr] items-baseline gap-4 border-b border-line py-4">
              <dd className="order-first text-2xl font-semibold tabular-nums">{value}</dd>
              <dt>
                <span className="font-medium">{name}</span>
                <span className="block text-sm text-muted">{note}</span>
              </dt>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
