// Types and loaders for the recorded runs in /public/replay (built by scripts/build_replay.py).

export type StreamEvent = {
  id: number;
  ts: number;
  card: string;
  amount: number;
  category: string;
  score: number;
  alert: boolean;
  fraud: number;
  reasons: string[];
};
export type StreamData = { threshold: number; events: StreamEvent[] };

export type Sample = {
  t: number;
  lag: number | null;
  pods: number | null;
  throughput: number | null;
  p50: number | null;
  p95: number | null;
  alerts_per_s: number | null;
  dlq_per_s: number | null;
  psi_score: number | null;
  psi_amount: number | null;
};
export type AutoscaleData = {
  interval_s: number;
  samples: Sample[];
  summary: {
    burst_rate_per_s: number;
    burst_seconds: number;
    load_starts_at: number;
    peak_pods: number;
    peak_pods_at: number;
    max_lag: number;
    max_lag_at: number;
    lag_recovered_at: number;
    steady_throughput: number;
    steady_p95_s: number;
    scale_in_complete_at: number | null;
  };
};
export type DriftData = {
  interval_s: number;
  samples: Sample[];
  shift_detected_at: number;
  threshold: number;
};
type Metrics = {
  precision: number;
  recall: number;
  f1: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
};
export type ModelData = {
  threshold: number;
  test_rows: number;
  test_fraud_rate: number;
  xgboost: Metrics & { pr_auc: number; roc_auc: number };
  rules: Metrics;
  importance: [string, number][];
};

const base = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

export async function loadReplay<T>(name: string): Promise<T> {
  const res = await fetch(`${base}/replay/${name}.json`);
  if (!res.ok) throw new Error(`failed to load ${name}`);
  return res.json() as Promise<T>;
}
