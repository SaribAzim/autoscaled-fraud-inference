import Panel from "@/components/ui/Panel";
import Section from "@/components/ui/Section";
import type { ModelData } from "@/lib/replay";
import json from "@/public/replay/model.json";

const m = json as unknown as ModelData;
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const num = (v: number) => v.toLocaleString("en-US");
const top = m.importance[0][1];

const rows: [string, string, string, string][] = [
  ["Precision", "Share of alerts that were fraud", pct(m.xgboost.precision), pct(m.rules.precision)],
  ["Recall", "Share of fraud that was caught", pct(m.xgboost.recall), pct(m.rules.recall)],
  ["Fraud caught", "Payments", num(m.xgboost.tp), num(m.rules.tp)],
  ["Fraud missed", "Payments", num(m.xgboost.fn), num(m.rules.fn)],
  ["False alarms", "Payments", num(m.xgboost.fp), num(m.rules.fp)],
];

// "0-121" -> "first 122 days" style descriptions, taken from the training metadata
const days = (range: string) => {
  const [a, b] = range.split("-").map(Number);
  return b - a + 1;
};

export default function Results() {
  return (
    <Section
      id="model"
      title="Model performance"
      intro={`An XGBoost model trained on ${days(m.split_days.train)} days of payments, tuned on the next ${days(m.split_days.val)}, and tested on the final ${days(m.split_days.test)} days, which it never saw. The test covers ${num(m.test_rows)} payments, ${pct(m.test_fraud_rate)} of them fraud.`}
    >
      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <Panel className="overflow-x-auto">
          <table className="tabular-nums">
            <thead className="text-left text-sm text-muted">
              <tr>
                <th scope="col" className="px-5 py-3 font-medium">Test period result</th>
                <th scope="col" className="px-5 py-3 text-right font-medium">Model</th>
                <th scope="col" className="px-5 py-3 text-right font-medium">Fixed rules</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([name, note, a, b]) => (
                <tr key={name} className="border-t border-line">
                  <th scope="row" className="px-5 py-3 text-left font-medium">{name}<span className="block text-sm font-normal text-muted">{note}</span></th>
                  <td className="px-5 py-3 text-right text-lg font-semibold">{a}</td>
                  <td className="px-5 py-3 text-right text-lg text-muted">{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
        <Panel className="p-5">
          <h3 className="font-medium">Most influential inputs</h3>
          <ul className="mt-4 space-y-3 text-sm">
            {m.importance.slice(0, 6).map(([name, v]) => (
              <li key={name} className="grid grid-cols-[3.5rem_1fr_2.5rem] items-center gap-3">
                <span className="font-mono text-[13px]">{name}</span>
                <span aria-hidden className="h-3"><span className="block h-full rounded-r-[4px] bg-accent" style={{ width: `${(v / top) * 100}%` }} /></span>
                <span className="text-right tabular-nums text-muted">{Math.round(v * 100)}%</span>
              </li>
            ))}
          </ul>
          <p className="mt-5 text-sm text-muted">
            C and D fields are anonymized counters and time gaps supplied by the payment processor. Their exact
            definitions are not published.
          </p>
        </Panel>
      </div>
      <div className="mt-8 grid gap-x-10 gap-y-6 text-sm text-muted md:grid-cols-3">
        <div>
          <h3 className="font-semibold text-text">Overall ranking quality</h3>
          <p className="mt-1">
            PR-AUC is {m.xgboost.pr_auc.toFixed(3)}. Picking payments at random would score about{" "}
            {m.test_fraud_rate.toFixed(3)}. On cards absent from training it is {m.unseen_cards.pr_auc.toFixed(3)}, so the
            model is not just remembering cards.
          </p>
        </div>
        <div>
          <h3 className="font-semibold text-text">The trade-off</h3>
          <p className="mt-1">
            The alert threshold favors trustworthy alerts over catching everything. Most fraud still passes. A lower
            threshold would catch more, with more false alarms.
          </p>
        </div>
        <div>
          <h3 className="font-semibold text-text">The data</h3>
          <p className="mt-1">
            Real payments from Vesta Corporation, released for the IEEE-CIS fraud detection competition. Card numbers
            are not included, so cards are estimated from anonymized fields.
          </p>
        </div>
      </div>
    </Section>
  );
}
