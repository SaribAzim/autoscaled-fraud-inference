"use client";

import { useEffect, useState } from "react";

/** One payment as the transactions section shows it, from a recording or from the live API. */
export type Payment = {
  key: string;
  card: string;
  amount: number;
  score: number;
  alert: boolean;
  fraud: boolean | null;
  reasons: string[];
};
export type Counts = { scored: number; alerts: number; confirmed: number };

// Set only for local use, e.g. NEXT_PUBLIC_LIVE_API=http://localhost:8080. The public build leaves
// it empty, so the hosted page never tries to reach a backend.
const API = process.env.NEXT_PUBLIC_LIVE_API ?? "";
export const FEED_ROWS = 10;
export const ALERT_ROWS = 5;

type ApiEvent = { txn_id: number; card_id: string; amount: number; score: number; alert?: boolean; label: number | null; reasons?: string[] };

const toPayment = (e: ApiEvent, alert: boolean): Payment => ({
  key: `live-${e.txn_id}`,
  card: e.card_id.slice(0, 9),
  amount: e.amount,
  score: e.score,
  alert,
  fraud: e.label === null ? null : e.label === 1,
  reasons: e.reasons ?? [],
});

/** True while the local alerts API answers. Checked again every 10 seconds. */
export function useLiveAvailable() {
  const [ok, setOk] = useState(false);
  useEffect(() => {
    if (!API) return;
    let alive = true;
    const check = () =>
      fetch(`${API}/healthz`, { signal: AbortSignal.timeout(3000) })
        .then((r) => alive && setOk(r.ok))
        .catch(() => alive && setOk(false));
    check();
    const timer = setInterval(check, 10_000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  return ok;
}

/** Streams scored payments and alerts while `on`; calls `onDrop` if the connection is lost. */
export function useLiveFeed(on: boolean, onDrop: () => void) {
  const [feed, setFeed] = useState<Payment[]>([]);
  const [alerts, setAlerts] = useState<Payment[]>([]);
  const [counts, setCounts] = useState<Counts | null>(null);

  useEffect(() => {
    if (!on) return;
    // Events are collected and drawn twice a second: a burst can raise hundreds of alerts per second.
    let newPayments: Payment[] = [], newAlerts: Payment[] = [];
    const scores = new EventSource(`${API}/stream/scores`);
    const flagged = new EventSource(`${API}/stream`);
    scores.onmessage = (m) => {
      const e = JSON.parse(m.data) as ApiEvent;
      newPayments.push(toPayment(e, Boolean(e.alert)));
    };
    flagged.onmessage = (m) => newAlerts.push(toPayment(JSON.parse(m.data), true));
    scores.onerror = flagged.onerror = onDrop;
    const merge = (fresh: Payment[], old: Payment[], n: number) => {
      const seen = new Set<string>();
      return [...fresh.reverse(), ...old].filter((p) => !seen.has(p.key) && seen.add(p.key)).slice(0, n);
    };
    const draw = setInterval(() => {
      const p = newPayments, a = newAlerts;
      newPayments = [];
      newAlerts = [];
      if (p.length) setFeed((f) => merge(p, f, FEED_ROWS));
      if (a.length) setAlerts((f) => merge(a, f, ALERT_ROWS));
    }, 500);
    const poll = () =>
      fetch(`${API}/stats`)
        .then((r) => r.json())
        .then((s) => setCounts({ scored: s.scored, alerts: s.alerts, confirmed: s.true_alerts }))
        .catch(() => {});
    poll();
    const stats = setInterval(poll, 2000);
    return () => {
      scores.close();
      flagged.close();
      clearInterval(draw);
      clearInterval(stats);
      setFeed([]);
      setAlerts([]);
      setCounts(null);
    };
  }, [on, onDrop]);

  return { feed, alerts, counts };
}
