"use client";

import { motion } from "motion/react";
import SectionHeading from "@/components/ui/SectionHeading";
import SpotlightCard from "@/components/ui/SpotlightCard";
import CountUp from "@/components/ui/CountUp";
import { useReplayData } from "@/hooks/useReplay";
import type { ModelData } from "@/lib/replay";

function Bar({ label, model, rules }: { label: string; model: number; rules: number }) {
  return (
    <div>
      <div className="mb-2 flex justify-between text-sm">
        <span>{label}</span>
        <span className="font-mono text-xs text-muted">
          <span className="text-accent">{(model * 100).toFixed(1)}%</span> vs {(rules * 100).toFixed(1)}%
        </span>
      </div>
      {[
        [model, "bg-gradient-to-r from-accent to-violet"],
        [rules, "bg-white/25"],
      ].map(([v, cls], i) => (
        <div key={i} className="mb-1.5 h-2.5 overflow-hidden rounded-full bg-white/8">
          <motion.div
            className={`h-full rounded-full ${cls}`}
            initial={{ width: 0 }}
            whileInView={{ width: `${(v as number) * 100}%` }}
            viewport={{ once: true }}
            transition={{ duration: 1.1, delay: i * 0.12, ease: [0.2, 0.8, 0.2, 1] }}
          />
        </div>
      ))}
    </div>
  );
}

export default function Results() {
  const m = useReplayData<ModelData>("model");
  return (
    <section id="results" className="relative px-6 py-28">
      <div className="mx-auto max-w-6xl">
        <SectionHeading eyebrow="Model results" title={<>Better than hand-written rules, <span className="gradient-text">measured</span>.</>}>
          Trained on the first 40 days, tuned on the next 10, and scored on the final 10 days it never saw. Rules are
          the baseline: velocity, amount spike and impossible travel.
        </SectionHeading>
        {m && (
          <div className="grid gap-6 lg:grid-cols-3">
            <SpotlightCard className="p-6 lg:col-span-2">
              <div className="mb-6 flex items-center gap-5 font-mono text-xs text-muted">
                <span className="flex items-center gap-2"><i className="h-2.5 w-6 rounded-full bg-gradient-to-r from-accent to-violet" /> XGBoost model</span>
                <span className="flex items-center gap-2"><i className="h-2.5 w-6 rounded-full bg-white/25" /> Rules baseline</span>
              </div>
              <div className="space-y-6">
                <Bar label="Precision (alerts that were real fraud)" model={m.xgboost.precision} rules={m.rules.precision} />
                <Bar label="Recall (fraud that was caught)" model={m.xgboost.recall} rules={m.rules.recall} />
                <Bar label="F1 score" model={m.xgboost.f1} rules={m.rules.f1} />
              </div>
              <div className="mt-8 grid grid-cols-3 gap-3 border-t border-line pt-5 text-center">
                {[
                  ["Fraud caught", m.xgboost.tp, m.rules.tp],
                  ["Fraud missed", m.xgboost.fn, m.rules.fn],
                  ["False alarms", m.xgboost.fp, m.rules.fp],
                ].map(([k, a, b]) => (
                  <div key={k as string}>
                    <p className="font-mono text-[11px] uppercase tracking-wider text-muted">{k}</p>
                    <p className="mt-1 text-2xl font-semibold tabular-nums text-accent">{a as number}</p>
                    <p className="font-mono text-xs text-muted">rules: {b as number}</p>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-center font-mono text-[11px] text-muted">
                out of {m.test_rows.toLocaleString()} held-out transactions
              </p>
            </SpotlightCard>
            <div className="space-y-6">
              <SpotlightCard className="p-6">
                <p className="font-mono text-[11px] uppercase tracking-wider text-muted">PR-AUC</p>
                <p className="mt-1 text-5xl font-semibold gradient-text"><CountUp to={m.xgboost.pr_auc} decimals={3} /></p>
                <p className="mt-2 text-sm text-muted">The right headline metric when only {(m.test_fraud_rate * 100).toFixed(2)}% of transactions are fraud.</p>
              </SpotlightCard>
              <SpotlightCard className="p-6">
                <p className="mb-3 font-mono text-[11px] uppercase tracking-wider text-muted">What drives the model</p>
                {m.importance.slice(0, 5).map(([name, v]) => (
                  <div key={name} className="mb-2">
                    <div className="flex justify-between font-mono text-[11px]"><span>{name}</span><span className="text-muted">{(v * 100).toFixed(0)}%</span></div>
                    <motion.div className="mt-1 h-1 rounded-full bg-violet" initial={{ width: 0 }} whileInView={{ width: `${Math.min(v * 300, 100)}%` }} viewport={{ once: true }} transition={{ duration: 0.9 }} />
                  </div>
                ))}
              </SpotlightCard>
            </div>
          </div>
        )}
        <p className="mt-6 max-w-3xl text-sm leading-relaxed text-muted">
          Honest note: the dataset is synthetic, generated by this project with five fraud patterns, so these numbers
          show how the system and model behave, not how they would perform on real bank data.
        </p>
      </div>
    </section>
  );
}
