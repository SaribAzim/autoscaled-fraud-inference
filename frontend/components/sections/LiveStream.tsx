"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Panel from "@/components/ui/Panel";
import Section from "@/components/ui/Section";
import { ALERT_ROWS, FEED_ROWS, useLiveAvailable, useLiveFeed, type Counts, type Payment } from "@/hooks/useLiveFeed";
import type { StreamData } from "@/lib/replay";
import streamJson from "@/public/replay/stream.json";

const { events, threshold } = streamJson as StreamData;
const START = Math.max(0, events.findIndex((e) => e.alert) - 4);
const money = (n: number) =>
  `$${n.toLocaleString("en-US", { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 })}`;
const sentence = (reasons: string[]) => {
  const text = reasons.join("; ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};
const at = (i: number): Payment => {
  const e = events[i % events.length];
  return { key: `replay-${i}`, card: e.card, amount: e.amount, score: e.score, alert: e.alert, fraud: e.fraud === 1, reasons: e.reasons };
};

// The replay is a function of how many payments have been shown, so it needs no other state.
function replayState(n: number) {
  const shown = Array.from({ length: n }, (_, i) => at(START + i)).reverse();
  const alerts = shown.filter((p) => p.alert);
  const counts: Counts = { scored: n, alerts: alerts.length, confirmed: alerts.filter((p) => p.fraud).length };
  return { feed: shown.slice(0, FEED_ROWS), alerts: alerts.slice(0, ALERT_ROWS), counts };
}

function Button({ children, pressed, onClick }: { children: React.ReactNode; pressed?: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={`rounded-md border px-3 py-1.5 text-sm font-medium ${pressed ? "border-accent bg-accent text-white" : "border-line bg-page hover:bg-subtle"}`}
    >
      {children}
    </button>
  );
}

export default function LiveStream() {
  const [wantLive, setWantLive] = useState(false);
  const [dropped, setDropped] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [visible, setVisible] = useState(false);
  const [n, setN] = useState(FEED_ROWS);
  const box = useRef<HTMLDivElement>(null);
  const available = useLiveAvailable();

  const onDrop = useCallback(() => {
    setWantLive(false);
    setDropped(true);
  }, []);
  const live = useLiveFeed(wantLive, onDrop);

  useEffect(() => {
    if (!box.current) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting));
    io.observe(box.current);
    return () => io.disconnect();
  }, []);
  useEffect(() => {
    if (wantLive || !playing || !visible) return;
    const timer = setInterval(() => setN((v) => (v >= events.length ? FEED_ROWS : v + 1)), 900);
    return () => clearInterval(timer);
  }, [wantLive, playing, visible]);

  const { feed, alerts, counts } = wantLive ? live : replayState(n);

  return (
    <Section
      id="transactions"
      title="Scored transactions"
      intro={
        <>
          Each payment receives a risk score between 0 and 1. Scores of {threshold.toFixed(2)} or higher raise an alert
          with the reasons behind it.
        </>
      }
    >
      <div ref={box}>
        <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-3">
          <div className="flex gap-2">
            {(available || wantLive) && (
              <>
                <Button pressed={!wantLive} onClick={() => setWantLive(false)}>Recorded</Button>
                <Button
                  pressed={wantLive}
                  onClick={() => {
                    setDropped(false);
                    setWantLive(true);
                  }}
                >
                  Live
                </Button>
              </>
            )}
            {!wantLive && <Button onClick={() => setPlaying((p) => !p)}>{playing ? "Pause" : "Resume"}</Button>}
          </div>
          <p className="text-sm text-muted" role="status">
            {wantLive
              ? "Connected to the local cluster. The table shows a sample; every alert is counted."
              : dropped
                ? "The live connection was lost, so the recording is shown instead."
                : "Recorded scores from the test period. Amounts are rounded and card names replaced."}
          </p>
          <dl className="flex gap-6 text-sm tabular-nums lg:ml-auto">
            {[
              ["Scored", counts?.scored],
              ["Alerts", counts?.alerts],
              ["Confirmed fraud", counts?.confirmed],
            ].map(([k, v]) => (
              <div key={k} className="flex gap-2">
                <dt className="text-muted">{k}</dt>
                <dd className="font-semibold">{v === undefined ? "–" : v.toLocaleString("en-US")}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="grid gap-6 lg:grid-cols-[1.15fr_1fr]">
          <Panel className="min-h-[27.5rem] overflow-x-auto">
            <table className="text-sm tabular-nums">
              <thead className="text-left text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2.5 font-medium sm:px-4">Card</th>
                  <th scope="col" className="px-3 py-2.5 text-right font-medium sm:px-4">Amount</th>
                  <th scope="col" className="px-3 py-2.5 font-medium sm:px-4">Risk score</th>
                  <th scope="col" className="px-3 py-2.5 font-medium sm:px-4">Decision</th>
                </tr>
              </thead>
              <tbody>
                {feed.map((p) => (
                  <tr key={p.key} className={`h-10 border-t border-line ${p.alert ? "bg-danger-bg" : ""}`}>
                    <td className="whitespace-nowrap px-3 font-mono text-[13px] sm:px-4">{p.card}</td>
                    <td className="px-3 text-right sm:px-4">{money(p.amount)}</td>
                    <td className="px-3 sm:px-4">
                      <span className="flex items-center gap-3">
                        <span className="w-9">{p.score.toFixed(2)}</span>
                        <span aria-hidden className="hidden h-1.5 w-24 rounded-sm bg-line sm:block">
                          <span className={`block h-full rounded-sm ${p.alert ? "bg-danger" : "bg-accent"}`} style={{ width: `${p.score * 100}%` }} />
                        </span>
                      </span>
                    </td>
                    <td className={`px-3 font-medium sm:px-4 ${p.alert ? "text-danger" : "text-muted"}`}>{p.alert ? "Alert" : "Pass"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {feed.length === 0 && <p className="border-t border-line p-4 text-sm text-muted">Connected. Start a replay with “make burst” to see payments here.</p>}
          </Panel>
          <Panel className="lg:min-h-[27.5rem]">
            <h3 className="px-4 py-2.5 text-sm font-medium text-muted">Latest alerts</h3>
            <ul>
              {alerts.map((p) => (
                <li key={p.key} className="border-t border-line px-4 py-3 text-sm">
                  <div className="flex flex-wrap justify-between gap-x-4">
                    <span className="font-medium tabular-nums">
                      {money(p.amount)} <span className="font-mono text-[13px] font-normal text-muted">{p.card}</span>
                    </span>
                    <span className={p.fraud ? "text-ok" : "text-muted"}>
                      {p.fraud === null ? "Outcome unknown" : p.fraud ? "Confirmed fraud" : "False alarm"}
                    </span>
                  </div>
                  <p className="mt-1 text-muted">{sentence(p.reasons)}</p>
                </li>
              ))}
            </ul>
            {alerts.length === 0 && <p className="border-t border-line p-4 text-sm text-muted">No alerts yet.</p>}
          </Panel>
        </div>
      </div>
    </Section>
  );
}
