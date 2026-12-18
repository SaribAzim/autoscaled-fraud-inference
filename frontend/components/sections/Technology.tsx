import Section from "@/components/ui/Section";

const stack = [
  ["Streaming", "Apache Kafka, Strimzi", "Carries payments, scores and alerts; keeps each card's payments in order"],
  ["Orchestration", "Kubernetes, KEDA", "Runs every component and scales the scoring pods"],
  ["Model", "XGBoost, scikit-learn, MLflow", "Training, evaluation and experiment tracking"],
  ["State", "Redis", "Recent history per card, shared by all scoring pods"],
  ["Storage and API", "PostgreSQL, FastAPI", "Stores alerts without duplicates and serves them"],
  ["Monitoring", "Prometheus, Grafana", "Backlog, throughput, delay, pod count and drift"],
  ["Interface", "Next.js, TypeScript, Tailwind CSS", "This page, published as static files"],
] as const;

export default function Technology() {
  return (
    <Section id="technology" title="Technology" intro="Every component is free to use. One command builds the whole system on a local cluster.">
      <div className="overflow-x-auto">
        <table className="min-w-[36rem] text-left text-sm">
          <tbody>
            {stack.map(([area, tools, role]) => (
              <tr key={area} className="border-t border-line last:border-b">
                <th scope="row" className="w-40 py-3 pr-6 font-normal text-muted">{area}</th>
                <td className="py-3 pr-6 font-medium">{tools}</td>
                <td className="py-3 text-muted">{role}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
