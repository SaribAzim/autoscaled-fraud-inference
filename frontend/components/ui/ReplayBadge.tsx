export default function ReplayBadge({ label = "Replay of a recorded run" }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-violet/40 bg-violet/10 px-3 py-1 font-mono text-[11px] text-violet">
      <span className="h-1.5 w-1.5 rounded-full bg-violet" />
      {label}
    </span>
  );
}
